"""Ranking determinista de candidatos por utilización histórica del propietario."""

from datetime import datetime, timedelta
from fractions import Fraction


_OBSERVATION_VERSION = 1
_WINDOW = timedelta(days=30)


def _datetime(value):
    if isinstance(value, datetime):
        if value.tzinfo is not None or value.microsecond:
            raise ValueError("Se requiere fecha local sin zona y precisión de segundos")
        return value
    if not isinstance(value, str):
        raise ValueError("Fecha inválida")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%S")
    except ValueError as exc:
        raise ValueError("Se requiere ISO YYYY-MM-DDTHH:MM:SS") from exc
    if parsed.strftime("%Y-%m-%dT%H:%M:%S") != value:
        raise ValueError("Se requiere ISO YYYY-MM-DDTHH:MM:SS")
    return parsed


def _union(intervals):
    merged = []
    for start, end in sorted(intervals):
        if start >= end:
            continue
        if not merged or start > merged[-1][1]:
            merged.append([start, end])
        elif end > merged[-1][1]:
            merged[-1][1] = end
    return merged


def _seconds(start, end):
    return max(0, int((end - start).total_seconds()))


def _intersection_seconds(start, end, intervals):
    return sum(
        _seconds(max(start, offered_start), min(end, offered_end))
        for offered_start, offered_end in intervals
        if max(start, offered_start) < min(end, offered_end)
    )


def _offered_intervals(conn, station_ids, observed_from, now):
    if not station_ids:
        return []
    placeholders = ",".join("?" for _ in station_ids)
    events = conn.execute(
        f"""SELECT id, estacionamiento_id, inicio, termino, ofrecido, registrado_en
            FROM eventos_oferta
            WHERE estacionamiento_id IN ({placeholders}) AND registrado_en <= ?
            ORDER BY registrado_en, id""",
        (*station_ids, now.isoformat(timespec="seconds")),
    ).fetchall()
    grouped = {}
    for event in events:
        key = (event["estacionamiento_id"], event["inicio"], event["termino"])
        grouped.setdefault(key, []).append(event)

    intervals = []
    for (_, start_value, end_value), history in grouped.items():
        physical_start = _datetime(start_value)
        physical_end = _datetime(end_value)
        if physical_start >= now or physical_end <= observed_from:
            continue
        state = False
        cursor = observed_from
        for event in history:
            changed_at = _datetime(event["registrado_en"])
            if changed_at <= observed_from:
                state = bool(event["ofrecido"])
                continue
            if state:
                start = max(physical_start, cursor, observed_from)
                end = min(physical_end, changed_at, now)
                if start < end:
                    intervals.append((start, end))
            state = bool(event["ofrecido"])
            cursor = changed_at
        if state:
            start = max(physical_start, cursor, observed_from)
            end = min(physical_end, now)
            if start < end:
                intervals.append((start, end))
    return intervals


def _assignment_segments(conn, station_ids, observed_from, now):
    if not station_ids:
        return []
    placeholders = ",".join("?" for _ in station_ids)
    rows = conn.execute(
        f"""SELECT a.reserva_id, a.inicio AS asignacion_inicio,
                   a.termino AS asignacion_termino, a.asignado_en,
                   a.fin_reasignacion, r.inicio AS reserva_inicio,
                   r.termino AS reserva_termino, r.estado
            FROM asignaciones_reserva a
            JOIN reservas r ON r.id = a.reserva_id
            WHERE a.estacionamiento_id IN ({placeholders})
              AND (r.solicitud_id IS NOT NULL OR r.solicitud_particular_id IS NOT NULL)
              AND r.estado != 'cancelada'
              AND a.asignado_en <= ?""",
        (*station_ids, now.isoformat(timespec="seconds")),
    ).fetchall()
    segments = []
    for row in rows:
        assigned_at = _datetime(row["asignado_en"])
        segment_start = max(
            _datetime(row["asignacion_inicio"]),
            _datetime(row["reserva_inicio"]),
            assigned_at,
            observed_from,
        )
        segment_end = min(
            _datetime(row["asignacion_termino"]),
            _datetime(row["reserva_termino"]),
            _datetime(row["fin_reasignacion"])
            if row["fin_reasignacion"] else _datetime(row["reserva_termino"]),
            now,
        )
        segments.append((row["reserva_id"], assigned_at, segment_start, segment_end))
    return segments


def ordenar_candidatos(conn, candidatos, ahora):
    """Ordena candidatos ya elegibles, agrupando la equidad por propietario.

    ``candidatos`` contiene filas/mapas con ``estacionamiento_id`` y
    ``propietario_id``. Devuelve los mismos objetos, sin mutarlos, ordenados
    por la métrica owner-wide y finalmente por identificador de espacio.
    """
    now = _datetime(ahora)
    cutoff = now - _WINDOW
    candidates = list(candidatos)
    owner_ids = {candidate["propietario_id"] for candidate in candidates}
    if not owner_ids:
        return candidates

    migration = conn.execute(
        "SELECT applied_at FROM schema_migrations WHERE version = ?",
        (_OBSERVATION_VERSION,),
    ).fetchone()
    if migration is None:
        raise ValueError("Falta la marca de observación de la migración corporativa")
    observed_at = _datetime(migration["applied_at"])
    observed_from = max(cutoff, observed_at)

    owner_stations = {owner_id: [] for owner_id in owner_ids}
    for row in conn.execute("SELECT identificador, propietario_id FROM estacionamientos"):
        if row["propietario_id"] in owner_stations:
            owner_stations[row["propietario_id"]].append(row["identificador"])

    metrics = {}
    for owner_id, station_ids in owner_stations.items():
        offers = _union(_offered_intervals(conn, station_ids, observed_from, now))
        assignments = _assignment_segments(conn, station_ids, observed_from, now)
        denominator = sum(_seconds(start, end) for start, end in offers)
        numerator = 0
        fallback_minutes = 0
        last_assignment = None
        for _, assigned_at, start, end in assignments:
            fallback_minutes += _seconds(start, end)
            numerator += _intersection_seconds(start, end, offers)
            if last_assignment is None or assigned_at > last_assignment:
                last_assignment = assigned_at

        sufficient = observed_at <= cutoff and denominator > 0
        ratio = Fraction(numerator, denominator) if sufficient else None
        metrics[owner_id] = {
            "sufficient": sufficient,
            "denominator": denominator,
            "numerator": numerator,
            "fallback_minutes": fallback_minutes,
            "last_assignment": last_assignment,
            "ratio": ratio,
        }

    def candidate_key(candidate):
        metric = metrics[candidate["propietario_id"]]
        last = metric["last_assignment"] or datetime.min
        if metric["sufficient"]:
            owner_rank = (
                1,
                metric["ratio"],
                metric["numerator"],
                last,
                candidate["propietario_id"],
            )
        else:
            owner_rank = (
                0,
                metric["fallback_minutes"],
                last,
                candidate["propietario_id"],
            )
        station_id = str(candidate["estacionamiento_id"])
        return owner_rank + (station_id.casefold(), station_id)

    return sorted(candidates, key=candidate_key)
