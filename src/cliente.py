"""Operaciones corporativas del cliente; no asignan plazas ni mueven dinero."""

from datetime import datetime
import hashlib
import json
import re
import sqlite3

from src.database import DEFAULT_DB, conexion

TARIFA_BLOQUE_CLP = 1000
DURACION_BLOQUE_SEGUNDOS = 30 * 60
DISTRIBUCION_PORCENTUAL = {
    "propietario": 65,
    "administracion": 15,
    "plataforma": 20,
}


class ErrorCliente(ValueError):
    """Operación del cliente inválida; la transacción se revierte."""


def _fecha_local(valor, campo):
    if valor is None:
        valor = datetime.now().replace(microsecond=0)
    if isinstance(valor, datetime):
        fecha = valor
    elif isinstance(valor, str):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", valor):
            raise ErrorCliente(f"{campo}: usa formato ISO local YYYY-MM-DDTHH:MM:SS.")
        try:
            fecha = datetime.fromisoformat(valor)
        except ValueError as exc:
            raise ErrorCliente(f"{campo}: fecha y hora inválidas.") from exc
    else:
        raise ErrorCliente(f"{campo}: indica una fecha y hora local.")
    if fecha.tzinfo is not None or fecha.microsecond:
        raise ErrorCliente(f"{campo}: utiliza hora local sin zona ni fracciones de segundo.")
    return fecha


def _iso(valor, campo="Fecha"):
    return _fecha_local(valor, campo).isoformat(timespec="seconds")


def _ahora(valor):
    if valor is None:
        return datetime.now().replace(microsecond=0).isoformat(timespec="seconds")
    if isinstance(valor, datetime) and valor.tzinfo is None:
        return valor.replace(microsecond=0).isoformat(timespec="seconds")
    return _iso(valor, "Ahora")


def _actor(conn, actor_user_id):
    row = conn.execute(
        "SELECT id FROM usuarios WHERE id = ? AND rol = 'cliente'",
        (actor_user_id,),
    ).fetchone()
    if row is None:
        raise ErrorCliente("Se requiere una cuenta cliente.")


def normalizar_patente(valor):
    """Quita espacios y pasa a mayúsculas; un valor no textual se trata como ""."""
    patente = re.sub(r"\s+", "", valor if isinstance(valor, str) else "").upper()
    valida = bool(re.fullmatch(r"[A-Z0-9-]{1,12}", patente)
                  and any(caracter.isalnum() for caracter in patente))
    return patente, valida


def vehiculo_con_reserva_solapada(conn, vehiculo_id, inicio, termino, *,
                                  excluir_b2b_id=None, excluir_b2c_id=None):
    """Indica si el vehículo tiene, en ese período, una solicitud B2B o B2C
    pendiente o confirmada con reserva vigente (opcionalmente excluyendo una)."""
    return conn.execute(
        """SELECT 1 FROM solicitudes_reserva s
           LEFT JOIN reservas r ON r.solicitud_id=s.id
           WHERE s.vehiculo_id=? AND s.id<>COALESCE(?, -1)
             AND s.inicio<? AND s.termino>?
             AND (s.estado='pending_assignment'
                  OR (s.estado='confirmed' AND r.estado='vigente'))
           UNION ALL
           SELECT 1 FROM solicitudes_particulares s
           LEFT JOIN reservas r ON r.solicitud_particular_id=s.id
           WHERE s.vehiculo_id=? AND s.id<>COALESCE(?, -1)
             AND s.inicio<? AND s.termino>?
             AND (s.estado='pending_assignment'
                  OR (s.estado='confirmed' AND r.estado='vigente'))
           LIMIT 1""",
        (vehiculo_id, excluir_b2b_id, termino, inicio,
         vehiculo_id, excluir_b2c_id, termino, inicio),
    ).fetchone() is not None


def _validar_sin_reserva_vehiculo_solapada(conn, vehiculo_id, inicio, termino):
    """Evita que un vehículo quede solicitado o reservado en dos lugares a la vez."""
    if vehiculo_con_reserva_solapada(conn, vehiculo_id, inicio, termino):
        raise ErrorCliente(
            "El vehículo ya tiene una solicitud pendiente o una reserva vigente "
            "que se cruza con ese período."
        )


def _payload_hash(payload):
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _idempotencia(conn, actor_user_id, operation, key, payload):
    if not isinstance(key, str) or not 1 <= len(key) <= 128:
        raise ErrorCliente("La operación requiere una clave de idempotencia válida.")
    digest = _payload_hash(payload)
    row = conn.execute("SELECT * FROM idempotencia_operacion WHERE clave = ?", (key,)).fetchone()
    if row is None:
        return None, digest
    if (row["actor_usuario_id"] != actor_user_id
            or row["operation_name"] != operation
            or row["payload_hash"] != digest):
        raise ErrorCliente("La clave de idempotencia ya se utilizó con otra operación.")
    return json.loads(row["result_data"]), digest


def _guardar_idempotencia(conn, actor_user_id, operation, key, digest, result, now):
    conn.execute(
        """INSERT INTO idempotencia_operacion
           (clave, actor_usuario_id, operation_name, payload_hash, result_reference, result_data, creado_en)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (key, actor_user_id, operation, digest, str(result["id"]),
         json.dumps(result, ensure_ascii=False, sort_keys=True), now),
    )


def _evento(conn, entity_type, entity_id, event, actor_user_id, now, payload,
            estado_anterior=None, estado_nuevo=None):
    conn.execute(
        """INSERT INTO eventos_operacion
           (entity_type, entity_id, evento, actor_usuario_id, estado_anterior,
            estado_nuevo, registrado_en, payload)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (entity_type, str(entity_id), event, actor_user_id, estado_anterior,
         estado_nuevo, now, json.dumps(payload, ensure_ascii=False, sort_keys=True)),
    )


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


def registrar_conductor(actor_user_id, nombre, *, path=DEFAULT_DB, ahora=None,
                        idempotency_key):
    now = _ahora(ahora)
    nombre = nombre.strip() if isinstance(nombre, str) else ""
    if not 1 <= len(nombre) <= 100:
        raise ErrorCliente("El nombre del conductor debe tener entre 1 y 100 caracteres.")
    payload = {"nombre": nombre}
    with conexion(path, escritura=True) as conn:
        _actor(conn, actor_user_id)
        previous, digest = _idempotencia(
            conn, actor_user_id, "registrar_conductor", idempotency_key, payload,
        )
        if previous is not None:
            return previous
        cursor = conn.execute(
            """INSERT INTO conductores
               (cliente_usuario_id, nombre, estado, creado_en) VALUES (?, ?, 'activo', ?)""",
            (actor_user_id, nombre, now),
        )
        result = dict(conn.execute(
            "SELECT * FROM conductores WHERE id = ?", (cursor.lastrowid,),
        ).fetchone())
        _evento(conn, "conductor", result["id"], "conductor_creado", actor_user_id, now,
                {"cliente_usuario_id": actor_user_id})
        _guardar_idempotencia(
            conn, actor_user_id, "registrar_conductor", idempotency_key, digest, result, now,
        )
        return result


def listar_conductores(actor_user_id, *, path=DEFAULT_DB):
    with conexion(path) as conn:
        _actor(conn, actor_user_id)
        return [dict(row) for row in conn.execute(
            "SELECT * FROM conductores WHERE cliente_usuario_id = ? ORDER BY id",
            (actor_user_id,),
        )]


def actualizar_conductor(actor_user_id, conductor_id, *, nombre=None, estado=None,
                         path=DEFAULT_DB, ahora=None, idempotency_key):
    now = _ahora(ahora)
    new_name = nombre.strip() if isinstance(nombre, str) else nombre
    if nombre is not None and (not isinstance(new_name, str) or not 1 <= len(new_name) <= 100):
        raise ErrorCliente("El nombre del conductor debe tener entre 1 y 100 caracteres.")
    if estado is not None and estado not in ("activo", "inactivo"):
        raise ErrorCliente("El estado del conductor debe ser activo o inactivo.")
    if nombre is None and estado is None:
        raise ErrorCliente("Indica un campo del conductor para actualizar.")
    payload = {"conductor_id": conductor_id, "nombre": new_name, "estado": estado}
    with conexion(path, escritura=True) as conn:
        _actor(conn, actor_user_id)
        previous, digest = _idempotencia(
            conn, actor_user_id, "actualizar_conductor", idempotency_key, payload,
        )
        if previous is not None:
            return previous
        row = conn.execute(
            "SELECT * FROM conductores WHERE id=? AND cliente_usuario_id=?",
            (conductor_id, actor_user_id),
        ).fetchone()
        if row is None:
            raise ErrorCliente("El conductor no existe o no pertenece a esta cuenta.")
        name = new_name if nombre is not None else row["nombre"]
        status = estado if estado is not None else row["estado"]
        changed = name != row["nombre"] or status != row["estado"]
        if changed:
            conn.execute(
                "UPDATE conductores SET nombre=?,estado=? WHERE id=? AND cliente_usuario_id=?",
                (name, status, conductor_id, actor_user_id),
            )
            _evento(
                conn, "conductor", conductor_id, "conductor_actualizado", actor_user_id,
                now, {"nombre_actualizado": name != row["nombre"]},
                estado_anterior=row["estado"], estado_nuevo=status,
            )
        result = dict(conn.execute(
            "SELECT * FROM conductores WHERE id=?", (conductor_id,),
        ).fetchone())
        _guardar_idempotencia(
            conn, actor_user_id, "actualizar_conductor", idempotency_key, digest, result, now,
        )
        return result


def registrar_vehiculo(actor_user_id, patente, *, path=DEFAULT_DB, ahora=None,
                        idempotency_key):
    now = _ahora(ahora)
    plate, valid_plate = normalizar_patente(patente)
    if not valid_plate:
        raise ErrorCliente("La patente debe contener letras o números y solo usar guiones como separador.")
    payload = {"patente": plate}
    with conexion(path, escritura=True) as conn:
        _actor(conn, actor_user_id)
        previous, digest = _idempotencia(
            conn, actor_user_id, "registrar_vehiculo", idempotency_key, payload,
        )
        if previous is not None:
            return previous
        try:
            cursor = conn.execute(
                """INSERT INTO vehiculos
                   (cliente_usuario_id, patente, estado, creado_en) VALUES (?, ?, 'activo', ?)""",
                (actor_user_id, plate, now),
            )
        except sqlite3.IntegrityError as exc:
            raise ErrorCliente("Ya existe un vehículo con esa patente para esta cuenta.") from exc
        result = dict(conn.execute(
            "SELECT * FROM vehiculos WHERE id = ?", (cursor.lastrowid,),
        ).fetchone())
        _evento(conn, "vehiculo", result["id"], "vehiculo_creado", actor_user_id, now,
                {"cliente_usuario_id": actor_user_id})
        _guardar_idempotencia(
            conn, actor_user_id, "registrar_vehiculo", idempotency_key, digest, result, now,
        )
        return result


def listar_vehiculos(actor_user_id, *, path=DEFAULT_DB):
    with conexion(path) as conn:
        _actor(conn, actor_user_id)
        return [dict(row) for row in conn.execute(
            "SELECT * FROM vehiculos WHERE cliente_usuario_id = ? ORDER BY id",
            (actor_user_id,),
        )]


def actualizar_vehiculo(actor_user_id, vehiculo_id, *, patente=None, estado=None,
                        path=DEFAULT_DB, ahora=None, idempotency_key):
    now = _ahora(ahora)
    plate = None
    if patente is not None:
        plate, valid_plate = normalizar_patente(patente)
        if not valid_plate:
            raise ErrorCliente("La patente debe contener letras o números y solo usar guiones como separador.")
    if estado is not None and estado not in ("activo", "inactivo"):
        raise ErrorCliente("El estado del vehículo debe ser activo o inactivo.")
    if patente is None and estado is None:
        raise ErrorCliente("Indica un campo del vehículo para actualizar.")
    payload = {"vehiculo_id": vehiculo_id, "patente": plate, "estado": estado}
    with conexion(path, escritura=True) as conn:
        _actor(conn, actor_user_id)
        previous, digest = _idempotencia(
            conn, actor_user_id, "actualizar_vehiculo", idempotency_key, payload,
        )
        if previous is not None:
            return previous
        row = conn.execute(
            "SELECT * FROM vehiculos WHERE id=? AND cliente_usuario_id=?",
            (vehiculo_id, actor_user_id),
        ).fetchone()
        if row is None:
            raise ErrorCliente("El vehículo no existe o no pertenece a esta cuenta.")
        new_plate = plate if patente is not None else row["patente"]
        new_status = estado if estado is not None else row["estado"]
        changed = new_plate != row["patente"] or new_status != row["estado"]
        if new_plate != row["patente"]:
            authorized = conn.execute(
                """SELECT 1 FROM autorizaciones_empresa WHERE vehiculo_id=?
                   AND (estado='pending' OR (estado='active'
                        AND (valido_hasta IS NULL OR valido_hasta>?))) LIMIT 1""",
                (vehiculo_id, now),
            ).fetchone()
            reserved = conn.execute(
                """SELECT 1 FROM solicitudes_reserva s JOIN reservas r ON r.solicitud_id=s.id
                   WHERE s.vehiculo_id=? AND r.estado='vigente' AND r.termino>? LIMIT 1""",
                (vehiculo_id, now),
            ).fetchone()
            if authorized or reserved:
                raise ErrorCliente("No se puede cambiar la patente mientras tenga autorización vigente o reserva activa.")
        if changed:
            try:
                conn.execute(
                    "UPDATE vehiculos SET patente=?,estado=? WHERE id=? AND cliente_usuario_id=?",
                    (new_plate, new_status, vehiculo_id, actor_user_id),
                )
            except sqlite3.IntegrityError as exc:
                raise ErrorCliente("Ya existe un vehículo con esa patente para esta cuenta.") from exc
            _evento(
                conn, "vehiculo", vehiculo_id, "vehiculo_actualizado", actor_user_id,
                now, {"patente_actualizada": new_plate != row["patente"]},
                estado_anterior=row["estado"], estado_nuevo=new_status,
            )
        result = dict(conn.execute(
            "SELECT * FROM vehiculos WHERE id=?", (vehiculo_id,),
        ).fetchone())
        _guardar_idempotencia(
            conn, actor_user_id, "actualizar_vehiculo", idempotency_key, digest, result, now,
        )
        return result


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
