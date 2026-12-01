"""Gestión de conductores y vehículos pertenecientes a una cuenta cliente."""

import sqlite3

from src.cliente_base import (
    ErrorCliente,
    _actor,
    _ahora,
    _evento,
    _guardar_idempotencia,
    _idempotencia,
    normalizar_patente,
)
from src.database import DEFAULT_DB, conexion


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
