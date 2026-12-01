"""Operaciones del cliente (B2B y fachada re-exportada de activos y B2C)."""

import json

from src.cliente_activos import (
    actualizar_conductor,
    actualizar_vehiculo,
    listar_conductores,
    listar_vehiculos,
    registrar_conductor,
    registrar_vehiculo,
)
from src.cliente_base import (
    DISTRIBUCION_PORCENTUAL,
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
    normalizar_patente,
    vehiculo_con_reserva_solapada,
)
from src.cliente_particular import (
    cancelar_reserva_particular,
    cancelar_solicitud_particular,
    listar_solicitudes_particulares,
    solicitar_reserva_particular,
)
from src.database import DEFAULT_DB, conexion


def _convenio_vigente(conn, convenio_id, instante):
    return conn.execute(
        """SELECT c.* FROM convenios c JOIN empresas e ON e.id = c.empresa_id
           WHERE c.id = ? AND c.estado = 'vigente' AND e.estado = 'activa'
             AND c.vigente_desde <= ? AND ? < c.vigente_hasta""",
        (convenio_id, instante, instante),
    ).fetchone()


def listar_convenios_disponibles(actor_user_id, *, path=DEFAULT_DB, ahora=None):
    now = _ahora(ahora)
    with conexion(path) as conn:
        _actor(conn, actor_user_id)
        return [dict(row) for row in conn.execute(
            """SELECT c.id, c.empresa_id, e.nombre AS empresa, c.nombre,
                      c.vigente_desde, c.vigente_hasta, c.cupo_maximo, c.condiciones
               FROM convenios c JOIN empresas e ON e.id = c.empresa_id
               WHERE c.estado = 'vigente' AND e.estado = 'activa'
                 AND c.vigente_desde <= ? AND ? < c.vigente_hasta
               ORDER BY e.nombre, c.nombre, c.id""",
            (now, now),
        )]


def solicitar_autorizacion_empresa(actor_user_id, convenio_id, conductor_id, vehiculo_id,
                                   *, path=DEFAULT_DB, ahora=None, idempotency_key):
    now = _ahora(ahora)
    payload = {"convenio_id": convenio_id, "conductor_id": conductor_id,
               "vehiculo_id": vehiculo_id}
    with conexion(path, escritura=True) as conn:
        _actor(conn, actor_user_id)
        previous, digest = _idempotencia(
            conn, actor_user_id, "solicitar_autorizacion_empresa", idempotency_key, payload,
        )
        if previous is not None:
            return previous
        if _convenio_vigente(conn, convenio_id, now) is None:
            raise ErrorCliente("El convenio no está vigente para recibir solicitudes.")
        if conn.execute(
            """SELECT 1 FROM conductores WHERE id = ? AND cliente_usuario_id = ?
               AND estado = 'activo'""", (conductor_id, actor_user_id),
        ).fetchone() is None:
            raise ErrorCliente("El conductor no pertenece a esta cuenta o está inactivo.")
        if conn.execute(
            """SELECT 1 FROM vehiculos WHERE id = ? AND cliente_usuario_id = ?
               AND estado = 'activo'""", (vehiculo_id, actor_user_id),
        ).fetchone() is None:
            raise ErrorCliente("El vehículo no pertenece a esta cuenta o está inactivo.")
        cursor = conn.execute(
            """INSERT INTO autorizaciones_empresa
               (convenio_id, conductor_id, vehiculo_id, estado, registrado_por,
                valido_desde, valido_hasta, creado_en, actualizado_en)
               VALUES (?, ?, ?, 'pending', ?, ?, NULL, ?, ?)""",
            (convenio_id, conductor_id, vehiculo_id, actor_user_id, now, now, now),
        )
        result = dict(conn.execute(
            "SELECT * FROM autorizaciones_empresa WHERE id = ?", (cursor.lastrowid,),
        ).fetchone())
        _evento(conn, "autorizacion_empresa", result["id"], "autorizacion_solicitada",
                actor_user_id, now, {"convenio_id": convenio_id,
                                     "conductor_id": conductor_id,
                                     "vehiculo_id": vehiculo_id},
                estado_nuevo="pending")
        _guardar_idempotencia(
            conn, actor_user_id, "solicitar_autorizacion_empresa", idempotency_key,
            digest, result, now,
        )
        return result


def listar_autorizaciones(actor_user_id, *, path=DEFAULT_DB):
    with conexion(path) as conn:
        _actor(conn, actor_user_id)
        return [dict(row) for row in conn.execute(
            """SELECT a.*, c.nombre AS convenio, e.nombre AS empresa,
                      d.nombre AS conductor, v.patente AS patente
               FROM autorizaciones_empresa a JOIN convenios c ON c.id = a.convenio_id
               JOIN empresas e ON e.id = c.empresa_id
               JOIN conductores d ON d.id = a.conductor_id
               JOIN vehiculos v ON v.id = a.vehiculo_id
               WHERE d.cliente_usuario_id = ? AND v.cliente_usuario_id = ?
               ORDER BY a.id DESC""",
            (actor_user_id, actor_user_id),
        )]


def solicitar_reserva(actor_user_id, convenio_id, conductor_id, vehiculo_id,
                      inicio, termino, *, path=DEFAULT_DB, ahora=None,
                      idempotency_key):
    now = _ahora(ahora)
    start = _iso(inicio, "Inicio")
    end = _iso(termino, "Término")
    start_dt = _fecha_local(start, "Inicio")
    end_dt = _fecha_local(end, "Término")
    current_dt = _fecha_local(now, "Ahora")
    payload = {"convenio_id": convenio_id, "conductor_id": conductor_id,
               "vehiculo_id": vehiculo_id, "inicio": start, "termino": end}
    with conexion(path, escritura=True) as conn:
        _actor(conn, actor_user_id)
        previous, digest = _idempotencia(
            conn, actor_user_id, "solicitar_reserva", idempotency_key, payload,
        )
        if previous is not None:
            return previous
        if start_dt <= current_dt or end_dt <= start_dt:
            raise ErrorCliente("El período debe ser futuro y el término posterior al inicio.")
        if start_dt.minute not in (0, 30) or end_dt.minute not in (0, 30):
            raise ErrorCliente("Inicio y término deben alinearse a bloques de 30 minutos.")
        if start_dt.second or end_dt.second or start_dt.microsecond or end_dt.microsecond:
            raise ErrorCliente("Inicio y término no pueden tener segundos ni fracciones.")
        if int((end_dt - start_dt).total_seconds()) % DURACION_BLOQUE_SEGUNDOS:
            raise ErrorCliente("El período debe componerse de bloques completos de 30 minutos.")
        convenio = _convenio_vigente(conn, convenio_id, start)
        if convenio is None or end > convenio["vigente_hasta"]:
            raise ErrorCliente("El convenio debe estar vigente durante todo el período solicitado.")
        if conn.execute(
            """SELECT 1 FROM conductores WHERE id = ? AND cliente_usuario_id = ?
               AND estado = 'activo'""", (conductor_id, actor_user_id),
        ).fetchone() is None:
            raise ErrorCliente("El conductor no pertenece a esta cuenta o está inactivo.")
        if conn.execute(
            """SELECT 1 FROM vehiculos WHERE id = ? AND cliente_usuario_id = ?
               AND estado = 'activo'""", (vehiculo_id, actor_user_id),
        ).fetchone() is None:
            raise ErrorCliente("El vehículo no pertenece a esta cuenta o está inactivo.")
        _validar_sin_reserva_vehiculo_solapada(conn, vehiculo_id, start, end)
        authorization = conn.execute(
            """SELECT a.id FROM autorizaciones_empresa a
               JOIN usuarios u ON u.id = a.registrado_por AND u.rol = 'administrador'
               WHERE a.convenio_id = ? AND a.conductor_id = ? AND a.vehiculo_id = ?
                 AND a.estado = 'active' AND a.referencia_externa IS NOT NULL
                 AND a.valido_desde <= ? AND (a.valido_hasta IS NULL OR a.valido_hasta >= ?)""",
            (convenio_id, conductor_id, vehiculo_id, start, end),
        ).fetchone()
        if authorization is None:
            raise ErrorCliente("Se requiere autorización externa activa para ese conductor y vehículo.")
        block_count = int((end_dt - start_dt).total_seconds() // DURACION_BLOQUE_SEGUNDOS)
        quote = block_count * TARIFA_BLOQUE_CLP
        tariff = {
            "estado": "provisional_pendiente_verificacion",
            "cotizacion_provisional": True,
            "monto_bloque": TARIFA_BLOQUE_CLP,
            "monto_estimado": quote,
            "monto_es_cobro": False,
            "distribucion_porcentual": DISTRIBUCION_PORCENTUAL,
            "distribucion_confirmada": False,
            "responsable_comercial": "empresa",
            "pagos_reales": False,
        }
        cursor = conn.execute(
            """INSERT INTO solicitudes_reserva
               (cliente_usuario_id, convenio_id, conductor_id, vehiculo_id, autorizacion_id,
                inicio, termino, estado, monto, tarifa_bloque, creada_en, actualizada_en)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'pending_assignment', ?, ?, ?, ?)""",
            (actor_user_id, convenio_id, conductor_id, vehiculo_id, authorization["id"],
             start, end, quote, json.dumps(tariff, ensure_ascii=False, sort_keys=True), now, now),
        )
        result = dict(conn.execute(
            "SELECT * FROM solicitudes_reserva WHERE id = ?", (cursor.lastrowid,),
        ).fetchone())
        result["tarifa_bloque"] = tariff
        result["monto_tipo"] = "estimacion_provisional_no_cobrable"
        result["monto_es_cobro"] = False
        _evento(conn, "solicitud_reserva", result["id"], "solicitud_creada",
                actor_user_id, now, result, estado_nuevo="pending_assignment")
        _guardar_idempotencia(
            conn, actor_user_id, "solicitar_reserva", idempotency_key, digest, result, now,
        )
        return result


def listar_solicitudes(actor_user_id, *, path=DEFAULT_DB):
    with conexion(path) as conn:
        _actor(conn, actor_user_id)
        rows = conn.execute(
            """SELECT s.*, e.nombre AS empresa, c.nombre AS convenio,
                      d.nombre AS conductor, v.patente, r.id AS reserva_id,
                      r.estacionamiento_id, r.estado AS reserva_estado
               FROM solicitudes_reserva s JOIN convenios c ON c.id = s.convenio_id
               JOIN empresas e ON e.id = c.empresa_id
               JOIN conductores d ON d.id = s.conductor_id
               JOIN vehiculos v ON v.id = s.vehiculo_id
               LEFT JOIN reservas r ON r.solicitud_id = s.id
               WHERE s.cliente_usuario_id = ? ORDER BY s.creada_en DESC, s.id DESC""",
            (actor_user_id,),
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["tarifa_bloque"] = json.loads(item["tarifa_bloque"])
            item["monto_tipo"] = "estimacion_provisional_no_cobrable"
            item["monto_es_cobro"] = False
            result.append(item)
        return result


def cancelar_solicitud(actor_user_id, solicitud_id, motivo, *, path=DEFAULT_DB,
                       ahora=None, idempotency_key):
    now = _ahora(ahora)
    reason = motivo.strip() if isinstance(motivo, str) else ""
    if not 1 <= len(reason) <= 500:
        raise ErrorCliente("Indica un motivo de cancelación de hasta 500 caracteres.")
    payload = {"solicitud_id": solicitud_id, "motivo": reason}
    with conexion(path, escritura=True) as conn:
        _actor(conn, actor_user_id)
        previous, digest = _idempotencia(
            conn, actor_user_id, "cancelar_solicitud", idempotency_key, payload,
        )
        if previous is not None:
            return previous
        request = conn.execute(
            "SELECT * FROM solicitudes_reserva WHERE id = ? AND cliente_usuario_id = ?",
            (solicitud_id, actor_user_id),
        ).fetchone()
        if request is None:
            raise ErrorCliente("La solicitud no existe o no pertenece a esta cuenta.")
        if request["estado"] != "pending_assignment":
            raise ErrorCliente("Solo se pueden cancelar solicitudes pendientes de asignación.")
        conn.execute(
            "UPDATE solicitudes_reserva SET estado='cancelled', actualizada_en=? WHERE id=?",
            (now, solicitud_id),
        )
        result = {"id": solicitud_id, "estado": "cancelled",
                  "monto_cobrado": 0, "monto_devuelto": 0}
        _evento(conn, "solicitud_reserva", solicitud_id, "solicitud_cancelada",
                actor_user_id, now, {**result, "motivo": reason},
                estado_anterior="pending_assignment", estado_nuevo="cancelled")
        _guardar_idempotencia(
            conn, actor_user_id, "cancelar_solicitud", idempotency_key, digest, result, now,
        )
        return result


def _cerrar_reserva(conn, actor_user_id, reserva_id, reason, now, event_name,
                    idempotency_key):
    payload = {"reserva_id": reserva_id, "motivo": reason, "evento": event_name}
    operation = event_name
    previous, digest = _idempotencia(conn, actor_user_id, operation, idempotency_key, payload)
    if previous is not None:
        return previous
    booking = conn.execute(
        """SELECT r.*, s.cliente_usuario_id, s.id AS solicitud_id,
                  s.tarifa_bloque, e.propietario_id
           FROM reservas r JOIN solicitudes_reserva s ON s.id = r.solicitud_id
           JOIN estacionamientos e ON e.identificador = r.estacionamiento_id
           WHERE r.id = ? AND s.cliente_usuario_id = ?""",
        (reserva_id, actor_user_id),
    ).fetchone()
    if booking is None:
        raise ErrorCliente("La reserva no existe o no pertenece a esta cuenta.")
    if booking["estado"] != "vigente":
        raise ErrorCliente("La reserva ya no está vigente.")
    start = _fecha_local(booking["inicio"], "Inicio de reserva")
    end = _fecha_local(booking["termino"], "Término de reserva")
    current = _fecha_local(now, "Ahora")
    if current >= end:
        raise ErrorCliente("La reserva ya terminó; no puede liberarse anticipadamente.")
    if event_name == "reserva_liberada" and current < start:
        raise ErrorCliente("La liberación anticipada requiere una reserva ya iniciada.")
    assignment = conn.execute(
        """SELECT id FROM asignaciones_reserva
           WHERE reserva_id = ? AND fin_reasignacion IS NULL""", (reserva_id,),
    ).fetchone()
    if assignment is None:
        raise ErrorCliente("La reserva no tiene una asignación activa trazable.")

    amount = int(booking["monto"])
    conn.execute("UPDATE reservas SET estado='cancelada' WHERE id=?", (reserva_id,))
    conn.execute(
        "UPDATE solicitudes_reserva SET estado='cancelled', actualizada_en=? WHERE id=?",
        (now, booking["solicitud_id"]),
    )
    conn.execute(
        """UPDATE asignaciones_reserva SET fin_reasignacion = ?,
           motivo = COALESCE(motivo, '') || ? WHERE id = ?""",
        (now, f" | {reason}", assignment["id"]),
    )
    details = {
        "motivo": reason,
        "monto_original": amount,
        "liquidacion": "pendiente_verificacion",
        "pagos_reales": False,
    }
    conn.execute(
        """INSERT INTO historial
           (fecha,propietario_id,accion,estacionamiento_id,reserva_id,inicio,termino,detalle)
           VALUES(?,?,?,?,?,?,?,?)""",
        (now, booking["propietario_id"], event_name, booking["estacionamiento_id"],
         reserva_id, booking["inicio"], booking["termino"], reason),
    )
    result = {
        "id": reserva_id,
        "estado": "cancelada",
        "monto_cobrado": None,
        "monto_devuelto": None,
        "liquidacion": "pendiente_verificacion",
    }
    _evento(conn, "reserva", reserva_id, event_name, actor_user_id, now, details,
            estado_anterior="vigente", estado_nuevo="cancelada")
    _guardar_idempotencia(conn, actor_user_id, operation, idempotency_key,
                          digest, result, now)
    return result


def cancelar_reserva(actor_user_id, reserva_id, motivo, *, path=DEFAULT_DB,
                     ahora=None, idempotency_key):
    now = _ahora(ahora)
    reason = motivo.strip() if isinstance(motivo, str) else ""
    if not 1 <= len(reason) <= 500:
        raise ErrorCliente("Indica un motivo de cancelación de hasta 500 caracteres.")
    with conexion(path, escritura=True) as conn:
        _actor(conn, actor_user_id)
        return _cerrar_reserva(conn, actor_user_id, reserva_id, reason, now,
                               "reserva_cancelada", idempotency_key)


def liberar_reserva(actor_user_id, reserva_id, motivo, *, path=DEFAULT_DB,
                    ahora=None, idempotency_key):
    now = _ahora(ahora)
    reason = motivo.strip() if isinstance(motivo, str) else ""
    if not 1 <= len(reason) <= 500:
        raise ErrorCliente("Indica un motivo de liberación de hasta 500 caracteres.")
    with conexion(path, escritura=True) as conn:
        _actor(conn, actor_user_id)
        return _cerrar_reserva(conn, actor_user_id, reserva_id, reason, now,
                               "reserva_liberada", idempotency_key)
