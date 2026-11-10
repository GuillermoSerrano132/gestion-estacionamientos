"""Participación corporativa voluntaria del propietario."""

from datetime import datetime, timedelta
import hashlib
import json

from src.database import DEFAULT_DB, conexion

BLOQUE_MINUTOS = 30


class ErrorParticipacion(ValueError):
    """Operación de participación inválida; no deja cambios parciales."""


def _ahora(valor):
    if valor is None:
        fecha = datetime.now().replace(microsecond=0)
    elif isinstance(valor, datetime):
        if valor.tzinfo is not None:
            raise ErrorParticipacion("Utiliza fecha y hora local sin zona horaria.")
        fecha = valor.replace(microsecond=0)
    elif isinstance(valor, str):
        try:
            fecha = datetime.fromisoformat(valor)
        except ValueError as exc:
            raise ErrorParticipacion("Indica una fecha y hora local válida.") from exc
        if fecha.tzinfo is not None:
            raise ErrorParticipacion("Utiliza fecha y hora local sin zona horaria.")
        fecha = fecha.replace(microsecond=0)
    else:
        raise ErrorParticipacion("Indica una fecha y hora local válida.")
    return fecha


def _iso(fecha):
    return fecha.isoformat(timespec="seconds")


def _digest(payload):
    data = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _leer_reintento(conn, actor_user_id, key, payload_hash):
    if not isinstance(key, str) or not key.strip() or len(key) > 128:
        raise ErrorParticipacion("La operación requiere una clave de idempotencia válida.")
    row = conn.execute(
        "SELECT * FROM idempotencia_operacion WHERE clave = ?", (key,),
    ).fetchone()
    if row is None:
        return None
    if (row["actor_usuario_id"] != actor_user_id
            or row["operation_name"] != "configurar_participacion_corporativa"
            or row["payload_hash"] != payload_hash):
        raise ErrorParticipacion("La clave de idempotencia ya se usó con otra operación.")
    return json.loads(row["result_data"])


def _guardar_reintento(conn, actor_user_id, key, payload_hash, result, now):
    conn.execute(
        """INSERT INTO idempotencia_operacion
           (clave, actor_usuario_id, operation_name, payload_hash, result_reference, result_data, creado_en)
           VALUES (?, ?, 'configurar_participacion_corporativa', ?, ?, ?, ?)""",
        (key, actor_user_id, payload_hash, str(result["id"]),
         json.dumps(result, ensure_ascii=False, sort_keys=True), now),
    )


def _registrar_ofertas(conn, estacionamiento_id, actor_user_id, ofrecido, now, operation_key):
    bloques = conn.execute(
        """SELECT inicio FROM disponibilidad
           WHERE estacionamiento_id = ? AND disponible = 1 AND inicio >= ?
           ORDER BY inicio""",
        (estacionamiento_id, now),
    ).fetchall()
    eventos = []
    for bloque in bloques:
        inicio = datetime.fromisoformat(bloque["inicio"])
        termino = inicio + timedelta(minutes=BLOQUE_MINUTOS)
        eventos.append((
            estacionamiento_id, _iso(inicio), _iso(termino), int(ofrecido), now,
            actor_user_id, operation_key,
        ))
    conn.executemany(
        """INSERT INTO eventos_oferta
           (estacionamiento_id, inicio, termino, ofrecido, registrado_en,
            actor_usuario_id, origen_operacion)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        eventos,
    )


def configurar_participacion_corporativa(actor_user_id, estacionamiento_id, estado,
                                           condiciones="", *, path=DEFAULT_DB,
                                           ahora=None, idempotency_key):
    """Activa o desactiva la adhesión sin modificar horarios ni reservas existentes."""
    now = _iso(_ahora(ahora))
    space_id = estacionamiento_id.strip().upper() if isinstance(estacionamiento_id, str) else ""
    terms = condiciones.strip() if isinstance(condiciones, str) else None
    if not space_id:
        raise ErrorParticipacion("Indica un estacionamiento válido.")
    if estado not in ("activa", "inactiva"):
        raise ErrorParticipacion("El estado debe ser activa o inactiva.")
    if terms is None or len(terms) > 500:
        raise ErrorParticipacion("Las condiciones admiten hasta 500 caracteres.")

    payload = {
        "estacionamiento_id": space_id,
        "estado": estado,
        "condiciones": terms,
    }
    payload_hash = _digest(payload)
    with conexion(path, escritura=True) as conn:
        actor = conn.execute(
            """SELECT u.id, u.rol, p.id AS propietario_id FROM usuarios u
               LEFT JOIN propietarios p ON p.usuario_id = u.id WHERE u.id = ?""",
            (actor_user_id,),
        ).fetchone()
        if actor is None or actor["rol"] != "propietario" or actor["propietario_id"] is None:
            raise ErrorParticipacion("Se requiere una cuenta de propietario vinculada.")
        space = conn.execute(
            "SELECT identificador FROM estacionamientos WHERE identificador = ? AND propietario_id = ?",
            (space_id, actor["propietario_id"]),
        ).fetchone()
        if space is None:
            raise ErrorParticipacion("El estacionamiento no pertenece a esta cuenta.")
        replay = _leer_reintento(conn, actor_user_id, idempotency_key, payload_hash)
        if replay is not None:
            return replay

        previous = conn.execute(
            "SELECT * FROM participacion_corporativa WHERE estacionamiento_id = ?",
            (space_id,),
        ).fetchone()
        before_state = previous["estado"] if previous else None
        before_terms = previous["condiciones"] if previous else None
        changed = before_state != estado or before_terms != terms
        if previous is None:
            cursor = conn.execute(
                """INSERT INTO participacion_corporativa
                   (estacionamiento_id, estado, condiciones, creado_en, actualizado_en, actor_usuario_id)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (space_id, estado, terms, now, now, actor_user_id),
            )
            participation_id = cursor.lastrowid
            actualizado_en = now
        else:
            participation_id = previous["id"]
            actualizado_en = previous["actualizado_en"]
            if changed:
                conn.execute(
                    """UPDATE participacion_corporativa
                       SET estado = ?, condiciones = ?, actualizado_en = ?, actor_usuario_id = ?
                       WHERE id = ?""",
                    (estado, terms, now, actor_user_id, participation_id),
                )
                actualizado_en = now

        if before_state != estado:
            _registrar_ofertas(
                conn, space_id, actor_user_id, estado == "activa", now, idempotency_key,
            )
        if changed:
            conn.execute(
                """INSERT INTO eventos_operacion
                   (entity_type, entity_id, evento, actor_usuario_id, estado_anterior,
                    estado_nuevo, registrado_en, payload)
                   VALUES ('participacion_corporativa', ?, 'participacion_actualizada', ?, ?, ?, ?, ?)""",
                (space_id, actor_user_id, before_state, estado, now,
                 json.dumps(payload, ensure_ascii=False, sort_keys=True)),
            )

        result = {
            "id": participation_id,
            "estacionamiento_id": space_id,
            "estado": estado,
            "condiciones": terms,
            "actualizado_en": actualizado_en,
        }
        _guardar_reintento(conn, actor_user_id, idempotency_key, payload_hash, result, now)
        return result


def listar_participacion_corporativa(actor_user_id, *, path=DEFAULT_DB):
    """Lista sólo los espacios vinculados al propietario autenticado."""
    with conexion(path) as conn:
        actor = conn.execute(
            """SELECT u.rol, p.id AS propietario_id FROM usuarios u
               LEFT JOIN propietarios p ON p.usuario_id = u.id WHERE u.id = ?""",
            (actor_user_id,),
        ).fetchone()
        if actor is None or actor["rol"] != "propietario" or actor["propietario_id"] is None:
            raise ErrorParticipacion("Se requiere una cuenta de propietario vinculada.")
        return [dict(row) for row in conn.execute(
            """SELECT e.identificador AS estacionamiento_id,
                      COALESCE(p.estado, 'inactiva') AS estado,
                      COALESCE(p.condiciones, '') AS condiciones,
                      p.actualizado_en
               FROM estacionamientos e LEFT JOIN participacion_corporativa p
                 ON p.estacionamiento_id = e.identificador
               WHERE e.propietario_id = ? ORDER BY e.identificador""",
            (actor["propietario_id"],),
        )]
