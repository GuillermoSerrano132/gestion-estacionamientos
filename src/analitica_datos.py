"""Consultas analíticas de solo lectura para el dashboard académico."""
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
import sqlite3


def _tables(conn):
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _lectura(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)


def _horas_union(intervals, start, end):
    """Une intervalos por estacionamiento y día, recortados al período."""
    por_estacionamiento = {}
    for station, inicio, termino in intervals:
        lo = max(datetime.fromisoformat(inicio), start)
        hi = min(datetime.fromisoformat(termino), end)
        if hi > lo:
            por_estacionamiento.setdefault(station, []).append((lo, hi))
    por_dia = {}
    for station, values in por_estacionamiento.items():
        cursor = start
        while cursor < end:
            day_end = min(cursor.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1), end)
            parts = sorted((max(lo, cursor), min(hi, day_end)) for lo, hi in values if lo < day_end and hi > cursor)
            merged = []
            for lo, hi in parts:
                if merged and lo <= merged[-1][1]:
                    merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
                else:
                    merged.append((lo, hi))
            hours = sum((hi-lo).total_seconds() for lo, hi in merged) / 3600
            por_dia[cursor.date().isoformat()] = por_dia.get(cursor.date().isoformat(), 0) + hours
            cursor = day_end
    return por_dia


def _filtro_ambito(alias, rol, propietario_id, estacionamiento_id):
    """Restringe una consulta al propietario autenticado y al estacionamiento elegido.

    `alias` es el alias SQL de `estacionamientos`, o una tupla de alias alternativos
    unidos por OR (por ejemplo, el estacionamiento directo o el de una reserva).
    """
    aliases = (alias,) if isinstance(alias, str) else tuple(alias)
    filtros = []
    if rol == "propietario":
        filtros.append(("propietario_id", propietario_id))
    if estacionamiento_id:
        filtros.append(("identificador", estacionamiento_id))
    sql = "".join(" AND (" + " OR ".join(f"{a}.{columna}=?" for a in aliases) + ")"
                  for columna, _ in filtros)
    return sql, [valor for _, valor in filtros for _ in aliases]


def consultar_dashboard(path, desde, hasta, *, rol="administrador", propietario_id=None,
                        estacionamiento_id=None, modalidad="Todas"):
    """Devuelve KPI y series; las fechas incluyen el día completo de hasta.

    No atribuye disponibilidad legacy ni estados de solicitud como uso efectivo.
    """
    start_dt = datetime.combine(date.fromisoformat(str(desde)), datetime.min.time())
    end_dt = datetime.combine(date.fromisoformat(str(hasta)), datetime.min.time()) + timedelta(days=1)
    start, end = start_dt.isoformat(), end_dt.isoformat()
    if end_dt <= start_dt:
        raise ValueError("El rango de fechas no es válido.")
    conn = _lectura(path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute('BEGIN')  # Todos los KPI y series leen la misma instantánea.
        tables = _tables(conn)
        if rol == "propietario":
            if propietario_id is None:
                raise PermissionError("Se requiere el perfil propietario autenticado.")
        elif rol != "administrador":
            raise PermissionError("El dashboard requiere rol de administración o propietario.")
        scope, params = _filtro_ambito("e", rol, propietario_id, estacionamiento_id)
        offered = used = None
        offered_by_day = used_by_day = {}
        if "historial" in tables:
            changes = conn.execute("""SELECT h.id,h.fecha,h.accion,h.estacionamiento_id,h.inicio,h.termino
                FROM historial h JOIN estacionamientos e ON e.identificador=h.estacionamiento_id
                WHERE h.accion IN ('liberar','bloquear') AND h.fecha < ?
                  AND h.inicio < ? AND h.termino > ?""" + scope,
                [end, end, start, *params]).fetchall()
            latest_slots = {}
            for row in changes:
                slot = datetime.fromisoformat(row['inicio'])
                finish = datetime.fromisoformat(row['termino'])
                while slot < finish:
                    key = (row['estacionamiento_id'], slot.isoformat())
                    previous = latest_slots.get(key)
                    if previous is None or (row['fecha'], row['id']) > (previous['fecha'], previous['id']):
                        latest_slots[key] = row
                    slot += timedelta(minutes=30)
            offered_intervals = [
                (station, slot, (datetime.fromisoformat(slot) + timedelta(minutes=30)).isoformat())
                for (station, slot), event in latest_slots.items()
                if event['accion'] == 'liberar'
            ]
            offered_by_day = _horas_union(offered_intervals, start_dt, end_dt)
            offered = sum(offered_by_day.values())
        offer_complete = True
        if "disponibilidad" in tables:
            missing_history = conn.execute("""SELECT 1
                FROM disponibilidad d JOIN estacionamientos e ON e.identificador=d.estacionamiento_id
                WHERE d.inicio>=? AND d.inicio<?""" + scope + """
                  AND NOT EXISTS (SELECT 1 FROM historial h
                    WHERE h.estacionamiento_id=d.estacionamiento_id
                      AND h.accion IN ('liberar','bloquear') AND h.fecha<?
                      AND h.inicio<=d.inicio AND h.termino>d.inicio)
                LIMIT 1""", [start, end, *params, end]).fetchone()
            offer_complete = missing_history is None
            if not offer_complete:
                offered = None
        states = {}
        modality_sql = ""
        if modalidad in ("B2C", "B2B"):
            table = "solicitudes_particulares" if modalidad == "B2C" else "solicitudes_reserva"
            if table not in tables:
                modality_sql = " AND 1=0"
            else:
                join = "r.solicitud_particular_id=s.id" if modalidad == "B2C" else "r.solicitud_id=s.id"
                modality_sql = f" AND EXISTS(SELECT 1 FROM {table} s WHERE {join})"
        res = conn.execute(
            """SELECT r.id,r.estado,r.inicio,r.termino,r.monto,r.solicitud_id,r.solicitud_particular_id,
                      e.propietario_id,e.identificador
               FROM reservas r JOIN estacionamientos e ON e.identificador=r.estacionamiento_id
               WHERE r.inicio < ? AND r.termino > ?""" + scope + modality_sql,
            [end, start, *params]).fetchall()
        if "asignaciones_reserva" in tables:
            assignment_filter = scope
            if modalidad == "B2C":
                assignment_filter += " AND r.solicitud_particular_id IS NOT NULL"
            elif modalidad == "B2B":
                assignment_filter += " AND r.solicitud_id IS NOT NULL"
            assigned = conn.execute("""SELECT a.estacionamiento_id,a.inicio,
                CASE WHEN a.fin_reasignacion IS NOT NULL AND a.fin_reasignacion<a.termino
                     THEN a.fin_reasignacion ELSE a.termino END AS termino
                FROM asignaciones_reserva a JOIN reservas r ON r.id=a.reserva_id
                JOIN estacionamientos e ON e.identificador=a.estacionamiento_id
                WHERE r.estado IN ('vigente','finalizada') AND a.inicio < ?
                  AND (CASE WHEN a.fin_reasignacion IS NOT NULL AND a.fin_reasignacion<a.termino
                            THEN a.fin_reasignacion ELSE a.termino END) > ?""" + assignment_filter,
                [end, start, *params]).fetchall()
            used_by_day = _horas_union(
                [(row['estacionamiento_id'], row['inicio'], row['termino']) for row in assigned],
                start_dt, end_dt)
            used = sum(used_by_day.values())
        else:
            used = None
        for r in res:
            states[r['estado']] = states.get(r['estado'], 0) + 1
        created = cancelled = 0
        for table in ("solicitudes_reserva", "solicitudes_particulares"):
            if table not in tables or (modalidad == "B2B" and table.endswith("particulares")) or (modalidad == "B2C" and table == "solicitudes_reserva"):
                continue
            join_expr = "s.id=r.solicitud_id" if table == "solicitudes_reserva" else "s.id=r.solicitud_particular_id"
            rows = conn.execute(f"""SELECT s.estado,s.creada_en FROM {table} s
                LEFT JOIN reservas r ON {join_expr}
                LEFT JOIN estacionamientos e ON e.identificador=r.estacionamiento_id
                WHERE s.creada_en >= ? AND s.creada_en < ? {scope}""", [start, end, *params]).fetchall()
            created += len(rows)
            cancelled += sum(row['estado'] == 'cancelled' for row in rows)
        # Attribute monetary/finished-duration KPIs to reservations starting in the range.
        in_period = [r for r in res if start <= r['inicio'] < end]
        # Only linked requests have an explicitly estimated amount; legacy reservations are unclassified.
        amount = sum(int(r['monto']) for r in in_period if r['estado'] != 'cancelada'
                     and (r['solicitud_id'] is not None or r['solicitud_particular_id'] is not None))
        income_by_day = {}
        for row in in_period:
            if row['estado'] != 'cancelada' and (row['solicitud_id'] is not None or row['solicitud_particular_id'] is not None):
                day = row['inicio'][:10]
                income_by_day[day] = income_by_day.get(day, 0) + int(row['monto'])
        finals = [r for r in in_period if r['estado'] == 'finalizada']
        durations = [(datetime.fromisoformat(r['termino'])-datetime.fromisoformat(r['inicio'])).total_seconds()/3600 for r in finals]
        event_count = 0
        if "eventos_operacion" in tables:
            event_scope, event_params = _filtro_ambito(("es", "er"), rol, propietario_id, estacionamiento_id)
            event_count = conn.execute("""SELECT count(DISTINCT eo.id)
              FROM eventos_operacion eo
              LEFT JOIN estacionamientos es ON eo.entity_type='estacionamiento' AND es.identificador=eo.entity_id
              LEFT JOIN reservas r ON eo.entity_type='reserva' AND CAST(r.id AS TEXT)=eo.entity_id
              LEFT JOIN estacionamientos er ON er.identificador=r.estacionamiento_id
              WHERE eo.registrado_en>=? AND eo.registrado_en<?
              AND (eo.evento LIKE '%recuperacion_propietario%' OR eo.evento LIKE '%contingencia%')
              AND (es.identificador IS NOT NULL OR er.identificador IS NOT NULL)""" + event_scope,
              [start, end, *event_params]).fetchone()[0]
        return {
            "utilizacion_pct": None if offered in (None, 0) or used is None else used/offered*100,
            "utilizacion_limitacion": ("Mide horas asignadas, no presencia física. "
                + ("La disponibilidad incluye bloques sin historial completo; KPI no disponible."
                   if not offer_complete else "Sin capacidad ofrecida registrada en el período.")),
            "capacidad_cobertura_completa": offer_complete,
            "ingresos_estimados": amount, "ingresos_unidad": "CLP estimados; no son pagos reales",
            "duracion_promedio_horas": sum(durations)/len(durations) if durations else None,
            "tasa_cancelacion_pct": cancelled/created*100 if created else None,
            "contingencias": event_count, "capacidad_ofrecida_horas": offered,
            "capacidad_reservada_horas": used,
            "reservas_por_estado": states,
            "ingresos_por_dia": income_by_day,
            "capacidad_por_dia": {day: {"Ofrecida (h)": offered_by_day.get(day, 0) if offer_complete else None,
                                         "Reservada (h)": used_by_day.get(day, 0)}
                                  for day in sorted(set(offered_by_day) | set(used_by_day))},
            "rango": {"desde": str(desde), "hasta": str(hasta)},
        }
    finally:
        conn.close()


def _es_sintetica(path):
    with closing(_lectura(path)) as conn:
        return 'eventos_operacion' in _tables(conn) and conn.execute('''
            SELECT 1 FROM eventos_operacion WHERE entity_type='dataset' AND entity_id='entrega3'
              AND evento='historial_sintetico_generado' LIMIT 1
        ''').fetchone() is not None


DEFINICIONES_KPI = """
| Indicador | Fórmula | Unidad | Fuente SQLite |
|---|---|---|---|
| Utilización de capacidad reservada | Horas asignadas a reservas vigentes o finalizadas ÷ horas de capacidad ofrecida × 100. La oferta se reconstruye con los eventos de liberar y bloquear del historial y no se filtra por modalidad. | % | `asignaciones_reserva`, `reservas`, `historial`, `estacionamientos` |
| Ingresos estimados | Suma del monto de las reservas no canceladas, vinculadas a una solicitud particular o de convenio, que comienzan en el período. Es una estimación, no un pago. | CLP | `reservas`, `solicitudes_particulares`, `solicitudes_reserva` |
| Duración promedio programada | Promedio de término − inicio de las reservas finalizadas que comienzan en el período. No mide presencia física. | h | `reservas` |
| Tasa de cancelación por cohorte | Solicitudes canceladas ÷ solicitudes creadas en el período × 100. Con un propietario o un estacionamiento, solo cuentan las solicitudes con reserva en ese ámbito. | % | `solicitudes_particulares`, `solicitudes_reserva` |
| Contingencias | Eventos de recuperación del propietario (reasignación o cancelación) registrados en el período en los estacionamientos visibles. | eventos | `eventos_operacion`, `reservas`, `estacionamientos` |
"""


def _estacionamientos_visibles(path, rol, propietario_id):
    """Identificadores que la identidad puede elegir en el filtro de estacionamiento."""
    with closing(_lectura(path)) as conn:
        if rol == 'propietario':
            rows = conn.execute('SELECT identificador FROM estacionamientos WHERE propietario_id=? '
                                'ORDER BY identificador', (propietario_id,)).fetchall()
        else:
            rows = conn.execute('SELECT identificador FROM estacionamientos ORDER BY identificador').fetchall()
    return [row[0] for row in rows]

