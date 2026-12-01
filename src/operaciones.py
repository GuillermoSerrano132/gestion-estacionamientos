"""Utilidades compartidas de idempotencia, auditoría y autorización para servicios."""

import hashlib
import json


def hash_payload(payload):
    """Devuelve el hash SHA-256 canónico de un diccionario de operación."""
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def verificar_rol(conn, actor_user_id, rol, error_cls, mensaje):
    """Comprueba que el usuario exista y tenga el rol requerido en SQLite."""
    row = conn.execute("SELECT rol FROM usuarios WHERE id = ?", (actor_user_id,)).fetchone()
    if row is None or row["rol"] != rol:
        raise error_cls(mensaje)


def consultar_idempotencia(conn, actor_user_id, operation, key, payload, error_cls, *,
                           require_non_blank=True, payload_hash=None,
                           msg_invalida="La operación requiere una clave de idempotencia válida.",
                           msg_conflicto="Conflicto de clave de idempotencia."):
    """Valida la clave y devuelve ``(resultado_previo_o_None, payload_hash)``."""
    invalida = not isinstance(key, str) or not 1 <= len(key) <= 128 or (require_non_blank and not key.strip())
    if invalida:
        raise error_cls(msg_invalida)
    digest = payload_hash if payload_hash is not None else hash_payload(payload)
    row = conn.execute(
        "SELECT * FROM idempotencia_operacion WHERE clave = ?", (key,),
    ).fetchone()
    if row is None:
        return None, digest
    if (row["actor_usuario_id"] != actor_user_id
            or row["operation_name"] != operation
            or row["payload_hash"] != digest):
        raise error_cls(msg_conflicto)
    return json.loads(row["result_data"]), digest


def guardar_idempotencia(conn, actor_user_id, operation, key, digest, result, now, *, referencia=None):
    """Persiste el resultado de una operación idempotente dentro de la transacción activa."""
    ref = str(referencia if referencia is not None else result.get("id", ""))
    conn.execute(
        """INSERT INTO idempotencia_operacion
           (clave, actor_usuario_id, operation_name, payload_hash, result_reference, result_data, creado_en)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (key, actor_user_id, operation, digest, ref,
         json.dumps(result, ensure_ascii=False, sort_keys=True), now),
    )


def registrar_evento(conn, entity_type, entity_id, event, actor_user_id, now, payload, *,
                     estado_anterior=None, estado_nuevo=None, compacto=False):
    """Inserta un registro de auditoría en ``eventos_operacion``."""
    separators = (",", ":") if compacto else None
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=separators)
    conn.execute(
        """INSERT INTO eventos_operacion
           (entity_type, entity_id, evento, actor_usuario_id, estado_anterior,
            estado_nuevo, registrado_en, payload)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (entity_type, str(entity_id), event, actor_user_id,
         estado_anterior, estado_nuevo, now, serialized),
    )
