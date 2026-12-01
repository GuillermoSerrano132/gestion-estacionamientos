"""Solicitudes y reservas particulares (B2C) del cliente."""

import json

from src.cliente_base import (
    DURACION_BLOQUE_SEGUNDOS,
    ErrorCliente,
    TARIFA_BLOQUE_CLP,
    _actor,
    _ahora,
    _evento,
    _fecha_local,
    _guardar_idempotencia,
    _idempotencia,
    _iso,
    _validar_sin_reserva_vehiculo_solapada,
)
from src.database import DEFAULT_DB, conexion


def solicitar_reserva_particular(actor_user_id, vehiculo_id, inicio, termino,
                                 *, path=DEFAULT_DB, ahora=None, idempotency_key):
    """Solicita una reserva B2C sin empresa, convenio ni autorización corporativa."""
    now = _ahora(ahora)
    start = _iso(inicio, "Inicio")
    end = _iso(termino, "Término")
    start_dt = _fecha_local(start, "Inicio")
    end_dt = _fecha_local(end, "Término")
    current_dt = _fecha_local(now, "Ahora")
    payload = {"vehiculo_id": vehiculo_id, "inicio": start, "termino": end}
    with conexion(path, escritura=True) as conn:
        _actor(conn, actor_user_id)
        previous, digest = _idempotencia(
            conn, actor_user_id, "solicitar_reserva_particular", idempotency_key, payload,
        )
        if previous is not None:
            return previous
        if start_dt <= current_dt or end_dt <= start_dt:
            raise ErrorCliente("El período debe ser futuro y el término posterior al inicio.")
        if start_dt.minute not in (0, 30) or end_dt.minute not in (0, 30):
            raise ErrorCliente("Inicio y término deben alinearse a bloques de 30 minutos.")
        if start_dt.second or end_dt.second or int((end_dt - start_dt).total_seconds()) % DURACION_BLOQUE_SEGUNDOS:
            raise ErrorCliente("El período debe componerse de bloques completos de 30 minutos.")
        vehicle = conn.execute(
            """SELECT id,patente FROM vehiculos
               WHERE id=? AND cliente_usuario_id=? AND estado='activo'""",
            (vehiculo_id, actor_user_id),
        ).fetchone()
        if vehicle is None:
            raise ErrorCliente("Selecciona un vehículo activo perteneciente a tu cuenta.")
        _validar_sin_reserva_vehiculo_solapada(conn, vehiculo_id, start, end)
        blocks = int((end_dt - start_dt).total_seconds() // DURACION_BLOQUE_SEGUNDOS)
        estimate = blocks * TARIFA_BLOQUE_CLP
        tariff = {
            "estado": "provisional_pendiente_verificacion",
            "cotizacion_provisional": True,
            "monto_bloque": TARIFA_BLOQUE_CLP,
            "monto_estimado": estimate,
            "monto_es_cobro": False,
            "distribucion_confirmada": False,
            "pagos_reales": False,
            "modalidad": "particular",
        }
        cursor = conn.execute(
            """INSERT INTO solicitudes_particulares
               (cliente_usuario_id,vehiculo_id,inicio,termino,estado,monto,
                tarifa_bloque,creada_en,actualizada_en)
               VALUES(?,?,?,?, 'pending_assignment',?,?,?,?)""",
            (actor_user_id, vehiculo_id, start, end, estimate,
             json.dumps(tariff, ensure_ascii=False, sort_keys=True), now, now),
        )
        result = {
            "id": cursor.lastrowid, "modalidad": "particular",
            "cliente_usuario_id": actor_user_id, "vehiculo_id": vehiculo_id,
            "patente": vehicle["patente"], "inicio": start, "termino": end,
            "estado": "pending_assignment", "monto": estimate,
            "monto_es_cobro": False, "tarifa_bloque": tariff,
        }
        _evento(conn, "solicitud_particular", result["id"], "solicitud_particular_creada",
                actor_user_id, now, result, estado_nuevo="pending_assignment")
        _guardar_idempotencia(conn, actor_user_id, "solicitar_reserva_particular",
                              idempotency_key, digest, result, now)
        return result


def listar_solicitudes_particulares(actor_user_id, *, path=DEFAULT_DB):
    with conexion(path) as conn:
        _actor(conn, actor_user_id)
        rows = conn.execute(
            """SELECT s.*,v.patente,r.id AS reserva_id,r.estado AS reserva_estado,
                      r.estacionamiento_id
               FROM solicitudes_particulares s
               JOIN vehiculos v ON v.id=s.vehiculo_id
               LEFT JOIN reservas r ON r.solicitud_particular_id=s.id
               WHERE s.cliente_usuario_id=? ORDER BY s.creada_en DESC,s.id DESC""",
            (actor_user_id,),
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["modalidad"] = "particular"
            item["tarifa_bloque"] = json.loads(item["tarifa_bloque"])
            item["monto_es_cobro"] = False
            result.append(item)
        return result


def cancelar_solicitud_particular(actor_user_id, solicitud_id, motivo, *,
                                  path=DEFAULT_DB, ahora=None, idempotency_key):
    now = _ahora(ahora)
    reason = motivo.strip() if isinstance(motivo, str) else ""
    if not 1 <= len(reason) <= 500:
        raise ErrorCliente("Indica un motivo de cancelación de hasta 500 caracteres.")
    payload = {"solicitud_id": solicitud_id, "motivo": reason}
    with conexion(path, escritura=True) as conn:
        _actor(conn, actor_user_id)
        previous, digest = _idempotencia(
            conn, actor_user_id, "cancelar_solicitud_particular", idempotency_key, payload,
        )
        if previous is not None:
            return previous
        request = conn.execute(
            """SELECT * FROM solicitudes_particulares
               WHERE id=? AND cliente_usuario_id=?""",
            (solicitud_id, actor_user_id),
        ).fetchone()
        if request is None:
            raise ErrorCliente("La solicitud no existe o no pertenece a esta cuenta.")
        if request["estado"] != "pending_assignment":
            raise ErrorCliente("Solo se pueden cancelar solicitudes pendientes de asignación.")
        conn.execute(
            "UPDATE solicitudes_particulares SET estado='cancelled',actualizada_en=? WHERE id=?",
            (now, solicitud_id),
        )
        result = {"id": solicitud_id, "estado": "cancelled",
                  "monto_cobrado": 0, "monto_devuelto": 0,
                  "liquidacion": "sin_cobro_solicitud_no_confirmada"}
        _evento(conn, "solicitud_particular", solicitud_id,
                "solicitud_particular_cancelada", actor_user_id, now,
                {**result, "motivo": reason}, estado_anterior="pending_assignment",
                estado_nuevo="cancelled")
        _guardar_idempotencia(conn, actor_user_id, "cancelar_solicitud_particular",
                              idempotency_key, digest, result, now)
        return result


def cancelar_reserva_particular(actor_user_id, reserva_id, motivo, *,
                                path=DEFAULT_DB, ahora=None, idempotency_key):
    """Cierra una reserva B2C sin asumir cobros ni devoluciones no aprobados."""
    now = _ahora(ahora)
    reason = motivo.strip() if isinstance(motivo, str) else ""
    if not 1 <= len(reason) <= 500:
        raise ErrorCliente("Indica un motivo de cancelación de hasta 500 caracteres.")
    payload = {"reserva_id": reserva_id, "motivo": reason}
    with conexion(path, escritura=True) as conn:
        _actor(conn, actor_user_id)
        previous, digest = _idempotencia(
            conn, actor_user_id, "cancelar_reserva_particular", idempotency_key, payload,
        )
        if previous is not None:
            return previous
        booking = conn.execute(
            """SELECT r.*,s.id AS solicitud_id,s.cliente_usuario_id,e.propietario_id
               FROM reservas r JOIN solicitudes_particulares s
                 ON s.id=r.solicitud_particular_id
               JOIN estacionamientos e ON e.identificador=r.estacionamiento_id
               WHERE r.id=? AND s.cliente_usuario_id=?""",
            (reserva_id, actor_user_id),
        ).fetchone()
        if booking is None:
            raise ErrorCliente("La reserva no existe o no pertenece a esta cuenta.")
        if booking["estado"] != "vigente":
            raise ErrorCliente("La reserva ya no está vigente.")
        end = _fecha_local(booking["termino"], "Término de reserva")
        if _fecha_local(now, "Ahora") >= end:
            raise ErrorCliente("La reserva ya terminó y no se puede cancelar.")
        assignment = conn.execute(
            "SELECT id FROM asignaciones_reserva WHERE reserva_id=? AND fin_reasignacion IS NULL",
            (reserva_id,),
        ).fetchone()
        if assignment is None:
            raise ErrorCliente("La reserva no tiene una asignación vigente trazable.")
        conn.execute("UPDATE reservas SET estado='cancelada' WHERE id=?", (reserva_id,))
        conn.execute(
            "UPDATE solicitudes_particulares SET estado='cancelled',actualizada_en=? WHERE id=?",
            (now, booking["solicitud_id"]),
        )
        conn.execute(
            "UPDATE asignaciones_reserva SET fin_reasignacion=?,motivo=COALESCE(motivo,'') || ? WHERE id=?",
            (now, f" | Cancelación de cliente: {reason}", assignment["id"]),
        )
        conn.execute(
            """INSERT INTO historial
               (fecha,propietario_id,accion,estacionamiento_id,reserva_id,inicio,termino,detalle)
               VALUES(?,?,'reserva_particular_cancelada',?,?,?,?,?)""",
            (now, booking["propietario_id"], booking["estacionamiento_id"], reserva_id,
             booking["inicio"], booking["termino"], reason),
        )
        result = {"id": reserva_id, "estado": "cancelada",
                  "liquidacion": "pendiente_verificacion",
                  "monto_cobrado": None, "monto_devuelto": None}
        _evento(conn, "reserva", reserva_id, "reserva_particular_cancelada",
                actor_user_id, now,
                {**result, "motivo": reason, "pagos_reales": False},
                estado_anterior="vigente", estado_nuevo="cancelada")
        _guardar_idempotencia(conn, actor_user_id, "cancelar_reserva_particular",
                              idempotency_key, digest, result, now)
        return result
