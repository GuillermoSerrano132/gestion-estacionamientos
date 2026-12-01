"""Constantes, excepciones y utilidades compartidas para operaciones de cliente."""

from datetime import datetime
import re

from src.operaciones import (
    consultar_idempotencia,
    guardar_idempotencia,
    registrar_evento,
    verificar_rol,
)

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
    verificar_rol(conn, actor_user_id, "cliente", ErrorCliente, "Se requiere una cuenta cliente.")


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


def _idempotencia(conn, actor_user_id, operation, key, payload):
    return consultar_idempotencia(
        conn, actor_user_id, operation, key, payload, ErrorCliente,
        require_non_blank=False,
        msg_invalida="La operación requiere una clave de idempotencia válida.",
        msg_conflicto="La clave de idempotencia ya se utilizó con otra operación.",
    )


def _guardar_idempotencia(conn, actor_user_id, operation, key, digest, result, now):
    guardar_idempotencia(conn, actor_user_id, operation, key, digest, result, now)


def _evento(conn, entity_type, entity_id, event, actor_user_id, now, payload,
            estado_anterior=None, estado_nuevo=None):
    registrar_evento(conn, entity_type, entity_id, event, actor_user_id, now, payload,
                     estado_anterior=estado_anterior, estado_nuevo=estado_nuevo)
