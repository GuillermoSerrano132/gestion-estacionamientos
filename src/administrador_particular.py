"""Asignación y control de acceso para reservas particulares B2C."""

from src.cliente import normalizar_patente
from src.database import DEFAULT_DB, conexion
from src.equidad import ordenar_candidatos
from src.administrador_reservas import (
    _admin,
    _booking_blocks,
    _datetime,
    _event,
    _idempotency,
    _iso,
    _save_idempotency,
    _validar_vehiculo_sin_otra_reserva,
    ErrorAdministrador,
)


def listar_solicitudes_particulares_admin(actor_user_id, *, path=DEFAULT_DB):
    with conexion(path) as conn:
        _admin(conn, actor_user_id)
        return [dict(row) for row in conn.execute(
            """SELECT s.*,u.nombre AS cliente_nombre,v.patente,
                      r.id AS reserva_id,r.estado AS reserva_estado,
                      r.estacionamiento_id
               FROM solicitudes_particulares s
               JOIN usuarios u ON u.id=s.cliente_usuario_id
               JOIN vehiculos v ON v.id=s.vehiculo_id
               LEFT JOIN reservas r ON r.solicitud_particular_id=s.id
               ORDER BY s.creada_en,s.id""",
        )]


def asignar_reserva_particular(actor_user_id, solicitud_particular_id, *,
                               path=DEFAULT_DB, ahora=None, idempotency_key):
    """Asigna una solicitud B2C con el ranking y la disponibilidad compartidos."""
    now = _iso(ahora, "Ahora")
    operation = "asignar_reserva_particular"
    payload = {"solicitud_particular_id": solicitud_particular_id}
    with conexion(path, escritura=True) as conn:
        _admin(conn, actor_user_id)
        key, digest, previous = _idempotency(
            conn, actor_user_id, operation, idempotency_key, payload,
        )
        if previous is not None:
            return previous
        request = conn.execute(
            """SELECT s.*,u.nombre AS cliente_nombre,v.estado AS vehiculo_estado
               FROM solicitudes_particulares s
               JOIN usuarios u ON u.id=s.cliente_usuario_id AND u.rol='cliente'
               JOIN vehiculos v ON v.id=s.vehiculo_id AND v.cliente_usuario_id=s.cliente_usuario_id
               WHERE s.id=?""",
            (solicitud_particular_id,),
        ).fetchone()
        if request is None or request["estado"] != "pending_assignment":
            raise ErrorAdministrador("La solicitud particular no existe o no está pendiente.")
        _validar_vehiculo_sin_otra_reserva(
            conn, request["vehiculo_id"], request["inicio"], request["termino"],
            solicitud_b2c_id=solicitud_particular_id,
        )
        if request["vehiculo_estado"] != "activo":
            raise ErrorAdministrador("El vehículo debe estar activo para asignar la reserva.")
        start = _datetime(request["inicio"], "Inicio de reserva")
        end = _datetime(request["termino"], "Término de reserva")
        current = _datetime(now, "Ahora")
        if (start <= current or end <= start or start.minute not in (0, 30)
                or end.minute not in (0, 30) or start.second or end.second
                or (end - start).total_seconds() % 1800):
            raise ErrorAdministrador("El período particular debe ser futuro y usar bloques completos de 30 minutos.")
        start_value = start.isoformat(timespec="seconds")
        end_value = end.isoformat(timespec="seconds")
        blocks = _booking_blocks(start, end)
        candidates = []
        for row in conn.execute(
            """SELECT e.identificador AS estacionamiento_id,e.propietario_id
               FROM estacionamientos e
               WHERE NOT EXISTS (
                   SELECT 1 FROM reservas r WHERE r.estacionamiento_id=e.identificador
                     AND r.estado='vigente' AND r.inicio<? AND r.termino>?
               )""",
            (end_value, start_value),
        ):
            available = {
                item["inicio"] for item in conn.execute(
                    """SELECT inicio FROM disponibilidad
                       WHERE estacionamiento_id=? AND disponible=1 AND inicio>=? AND inicio<?""",
                    (row["estacionamiento_id"], start_value, end_value),
                )
            }
            if all(block in available for block in blocks):
                candidates.append(dict(row))
        ranked = ordenar_candidatos(conn, candidates, now)
        if not ranked:
            result = {"id": solicitud_particular_id, "status": "no_space",
                      "resultado": "no_space", "motivo": "sin_estacionamiento_elegible"}
            _event(conn, "solicitud_particular", solicitud_particular_id,
                   "asignacion_particular_sin_espacio", actor_user_id, now, result,
                   old_state="pending_assignment", new_state="pending_assignment")
            _save_idempotency(conn, actor_user_id, operation, key, digest, result, now)
            return result

        station_id = ranked[0]["estacionamiento_id"]
        reservation_id = conn.execute(
            """INSERT INTO reservas
               (cliente,estacionamiento_id,inicio,termino,estado,monto,solicitud_particular_id)
               VALUES(?,?,?,?, 'vigente',?,?)""",
            (request["cliente_nombre"], station_id, start_value, end_value,
             request["monto"], solicitud_particular_id),
        ).lastrowid
        conn.execute(
            "UPDATE solicitudes_particulares SET estado='confirmed',actualizada_en=? WHERE id=?",
            (now, solicitud_particular_id),
        )
        conn.execute(
            """INSERT INTO asignaciones_reserva
               (reserva_id,estacionamiento_id,inicio,termino,asignado_en,actor_usuario_id,motivo)
               VALUES(?,?,?,?,?,?,?)""",
            (reservation_id, station_id, start_value, end_value, now, actor_user_id,
             "Asignación particular"),
        )
        result = {"id": reservation_id, "solicitud_particular_id": solicitud_particular_id,
                  "modalidad": "particular", "estacionamiento_id": station_id,
                  "resultado": "assigned", "status": "assigned",
                  "monto_es_cobro": False}
        _event(conn, "reserva", reservation_id, "asignada_particular", actor_user_id,
               now, result, old_state="pending_assignment", new_state="confirmed")
        _save_idempotency(conn, actor_user_id, operation, key, digest, result, now)
        return result


def validar_acceso_particular(actor_user_id, reserva_id, patente_presentada, *,
                              path=DEFAULT_DB, ahora=None, idempotency_key):
    """Registra la decisión administrativa manual de acceso B2C por patente."""
    now = _iso(ahora, "Ahora")
    raw_plate = patente_presentada if isinstance(patente_presentada, str) else ""
    plate, valid_plate = normalizar_patente(raw_plate)
    payload = {"reserva_id": reserva_id, "patente_presentada": raw_plate}
    operation = "validar_acceso_particular"
    with conexion(path, escritura=True) as conn:
        _admin(conn, actor_user_id)
        key, digest, previous = _idempotency(conn, actor_user_id, operation, idempotency_key, payload)
        if previous is not None:
            return previous
        booking = conn.execute(
            """SELECT r.*,s.vehiculo_id,v.patente,v.estado AS vehiculo_estado
               FROM reservas r JOIN solicitudes_particulares s ON s.id=r.solicitud_particular_id
               JOIN vehiculos v ON v.id=s.vehiculo_id WHERE r.id=?""",
            (reserva_id,),
        ).fetchone()
        if booking is None:
            raise ErrorAdministrador("La reserva particular no existe.")
        current = _datetime(now, "Ahora")
        start = _datetime(booking["inicio"], "Inicio de reserva")
        end = _datetime(booking["termino"], "Término de reserva")
        assignment = conn.execute(
            """SELECT 1 FROM asignaciones_reserva WHERE reserva_id=?
               AND fin_reasignacion IS NULL AND inicio<=? AND termino>? LIMIT 1""",
            (reserva_id, now, now),
        ).fetchone()
        allowed = (booking["estado"] == "vigente" and start <= current < end
                   and assignment is not None and booking["vehiculo_estado"] == "activo"
                   and valid_plate and plate == normalizar_patente(booking["patente"])[0])
        reason = "validacion_correcta" if allowed else "reserva_vehiculo_o_patente_no_validos"
        result = {"id": reserva_id, "modalidad": "particular",
                  "resultado": "allowed" if allowed else "denied", "motivo": reason}
        conn.execute(
            """INSERT INTO validaciones_acceso_particular
               (reserva_id,vehiculo_id,patente_presentada,resultado,actor_usuario_id,registrado_en,motivo)
               VALUES(?,?,?,?,?,?,?)""",
            (reserva_id, booking["vehiculo_id"], plate or raw_plate.strip(),
             result["resultado"], actor_user_id, now, reason),
        )
        _event(conn, "reserva", reserva_id, f"acceso_particular_{result['resultado']}",
               actor_user_id, now, result)
        _save_idempotency(conn, actor_user_id, operation, key, digest, result, now)
        return result
