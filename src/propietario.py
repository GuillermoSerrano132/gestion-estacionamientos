"""Registro y disponibilidad del propietario, independientes de Streamlit."""

from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
import re

from src.database import DEFAULT_DB, conexion

BLOQUE = timedelta(minutes=30)
TIPOS = ("Estándar", "Accesible")


class ValidacionError(ValueError):
    """Operación rechazada sin modificar datos."""


def _ahora(valor):
    valor = valor if valor is not None else datetime.now()
    if not isinstance(valor, datetime) or valor.tzinfo is not None:
        raise ValidacionError("Utiliza fecha y hora local sin zona horaria.")
    return valor.replace(microsecond=0)


def _iso(valor):
    return valor.isoformat(timespec="seconds")


def _bloques(inicio, termino):
    while inicio < termino:
        yield _iso(inicio)
        inicio += BLOQUE


def _registrar_historial(conn, ahora, propietario_id, accion, identificador,
                         detalle, inicio=None, termino=None, reserva_id=None, destino=None):
    conn.execute(
        """INSERT INTO historial(fecha, propietario_id, accion, estacionamiento_id,
               destino_id, reserva_id, inicio, termino, detalle)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (_iso(ahora), propietario_id, accion, identificador, destino, reserva_id,
         _iso(inicio) if inicio else None, _iso(termino) if termino else None, detalle),
    )


def registrar_estacionamiento(propietario_id, identificador, ubicacion,
                              tipo="Estándar", *, path=DEFAULT_DB, ahora=None):
    ahora = _ahora(ahora)
    identificador = (identificador or "").strip().upper()
    ubicacion = (ubicacion or "").strip()
    if not identificador or not ubicacion:
        raise ValidacionError("El identificador y la ubicación son obligatorios.")
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{0,19}", identificador):
        raise ValidacionError("El identificador debe tener 1 a 20 letras, números, guiones o guiones bajos.")
    if len(ubicacion) > 200:
        raise ValidacionError("La ubicación admite hasta 200 caracteres.")
    if tipo not in TIPOS:
        raise ValidacionError("Selecciona un tipo de estacionamiento válido.")
    with conexion(path, escritura=True) as conn:
        if not conn.execute("SELECT 1 FROM propietarios WHERE id = ?", (propietario_id,)).fetchone():
            raise ValidacionError("El propietario no existe.")
        if conn.execute("SELECT 1 FROM estacionamientos WHERE identificador = ?", (identificador,)).fetchone():
            raise ValidacionError("Ya existe un estacionamiento con ese identificador.")
        conn.execute(
            """INSERT INTO estacionamientos
               (identificador, propietario_id, ubicacion, tipo, creado_en) VALUES (?, ?, ?, ?, ?)""",
            (identificador, propietario_id, ubicacion, tipo, _iso(ahora)),
        )
        _registrar_historial(conn, ahora, propietario_id, "registrar", identificador,
                             "Registro sin horarios habilitados.")
    return identificador


def _validar_periodo(inicio, termino, ahora):
    for fecha in (inicio, termino):
        if not isinstance(fecha, datetime) or fecha.tzinfo is not None:
            raise ValidacionError("Indica fechas y horas locales válidas.")
        if fecha.minute not in (0, 30) or fecha.second or fecha.microsecond:
            raise ValidacionError("Los períodos deben comenzar y terminar en bloques de 30 minutos.")
    if termino <= inicio:
        raise ValidacionError("El término debe ser posterior al inicio.")
    if inicio < ahora:
        raise ValidacionError("No puedes modificar períodos que ya comenzaron.")


def _destino_disponible(conn, origen, reserva, ahora):
    inicio = datetime.fromisoformat(reserva["inicio"])
    termino = datetime.fromisoformat(reserva["termino"])
    # Una reserva en curso necesita cobertura del bloque actual y todos los restantes.
    actual = ahora.replace(minute=(ahora.minute // 30) * 30, second=0, microsecond=0)
    bloques = list(_bloques(max(inicio, actual), termino))
    for candidato in conn.execute(
        """SELECT identificador FROM estacionamientos
           WHERE identificador != ? AND tipo = ? ORDER BY identificador""",
        (origen["identificador"], origen["tipo"]),
    ):
        destino = candidato["identificador"]
        habilitados = {row["inicio"] for row in conn.execute(
            """SELECT inicio FROM disponibilidad WHERE estacionamiento_id = ?
               AND disponible = 1 AND inicio >= ? AND inicio < ?""",
            (destino, bloques[0], _iso(termino)),
        )}
        if any(bloque not in habilitados for bloque in bloques):
            continue
        conflicto = conn.execute(
            """SELECT 1 FROM reservas WHERE estacionamiento_id = ? AND estado = 'vigente'
               AND inicio < ? AND termino > ? AND id != ? LIMIT 1""",
            (destino, _iso(termino), bloques[0], reserva["id"]),
        ).fetchone()
        if not conflicto:
            return destino
    return None


def _devolucion(reserva, ahora):
    inicio = datetime.fromisoformat(reserva["inicio"])
    termino = datetime.fromisoformat(reserva["termino"])
    total = Decimal(str((termino - inicio).total_seconds()))
    restante = Decimal(str((termino - max(ahora, inicio)).total_seconds()))
    return int((Decimal(reserva["monto"]) * restante / total).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP,
    ))


def cambiar_disponibilidad(propietario_id, identificador, inicio, termino,
                           accion, *, path=DEFAULT_DB, ahora=None):
    """Aplica [inicio, término) y toda su contingencia en una única transacción.

    Liberar habilita bloques para clientes; bloquear los reserva para el dueño.
    La reubicación exige el mismo tipo y cobertura de todo el período restante.
    Los reembolsos son registros contables del prototipo, redondeados a pesos.
    """
    ahora = _ahora(ahora)
    _validar_periodo(inicio, termino, ahora)
    if accion not in ("liberar", "bloquear"):
        raise ValidacionError("Selecciona liberar o bloquear.")
    identificador = (identificador or "").strip().upper()
    resultado = {"reubicadas": [], "canceladas": [], "reembolso_total": 0}
    with conexion(path, escritura=True) as conn:
        origen = conn.execute(
            "SELECT * FROM estacionamientos WHERE identificador = ? AND propietario_id = ?",
            (identificador, propietario_id),
        ).fetchone()
        if not origen:
            raise ValidacionError("El estacionamiento no pertenece al propietario seleccionado.")
        if accion == "bloquear":
            afectadas = conn.execute(
                """SELECT * FROM reservas WHERE estacionamiento_id = ? AND estado = 'vigente'
                   AND inicio < ? AND termino > ? AND termino > ? ORDER BY inicio, id""",
                (identificador, _iso(termino), _iso(inicio), _iso(ahora)),
            ).fetchall()
            for reserva in afectadas:
                destino = _destino_disponible(conn, origen, reserva, ahora)
                if destino:
                    conn.execute("UPDATE reservas SET estacionamiento_id = ? WHERE id = ?",
                                 (destino, reserva["id"]))
                    _registrar_historial(conn, ahora, propietario_id, "reubicar_reserva", identificador,
                                         "Reubicación por bloqueo del propietario.", inicio, termino,
                                         reserva["id"], destino)
                    resultado["reubicadas"].append({"reserva_id": reserva["id"], "destino": destino})
                else:
                    monto = _devolucion(reserva, ahora)
                    conn.execute("UPDATE reservas SET estado = 'cancelada' WHERE id = ?", (reserva["id"],))
                    conn.execute(
                        "INSERT INTO reembolsos(reserva_id, fecha, monto, motivo) VALUES (?, ?, ?, ?)",
                        (reserva["id"], _iso(ahora), monto, "Bloqueo del propietario sin alternativa compatible."),
                    )
                    _registrar_historial(conn, ahora, propietario_id, "cancelar_reserva", identificador,
                                         "Sin alternativa; devolución registrada, sin pago real.",
                                         inicio, termino, reserva["id"])
                    resultado["canceladas"].append({"reserva_id": reserva["id"], "reembolso": monto})
                    resultado["reembolso_total"] += monto
        conn.executemany(
            """INSERT INTO disponibilidad(estacionamiento_id, inicio, disponible) VALUES (?, ?, ?)
               ON CONFLICT(estacionamiento_id, inicio) DO UPDATE SET disponible = excluded.disponible""",
            ((identificador, bloque, int(accion == "liberar")) for bloque in _bloques(inicio, termino)),
        )
        _registrar_historial(conn, ahora, propietario_id, accion, identificador,
                             "Período disponible para clientes." if accion == "liberar"
                             else "Período reservado para el propietario.", inicio, termino)
    return resultado
