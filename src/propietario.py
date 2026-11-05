"""Registro y disponibilidad del propietario, independientes de Streamlit."""

from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import re
import uuid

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
    if reserva["solicitud_id"] is not None:
        candidatos = conn.execute(
            """SELECT e.identificador FROM estacionamientos e
               JOIN participacion_corporativa p ON p.estacionamiento_id = e.identificador
               WHERE e.identificador != ? AND e.tipo = ? AND p.estado = 'activa'
               ORDER BY e.identificador""",
            (origen["identificador"], origen["tipo"]),
        )
    else:
        candidatos = conn.execute(
            """SELECT identificador FROM estacionamientos
               WHERE identificador != ? AND tipo = ? ORDER BY identificador""",
            (origen["identificador"], origen["tipo"]),
        )
    for candidato in candidatos:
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


def _hash_payload(payload):
    serializado = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serializado.encode("utf-8")).hexdigest()


def _resultado_idempotente(conn, clave, actor_usuario_id, nombre_operacion, payload_hash):
    fila = conn.execute(
        "SELECT * FROM idempotencia_operacion WHERE clave = ?", (clave,),
    ).fetchone()
    if fila is None:
        return None
    if (fila["actor_usuario_id"] != actor_usuario_id
            or fila["operation_name"] != nombre_operacion
            or fila["payload_hash"] != payload_hash):
        raise ValidacionError("La clave de idempotencia ya se utilizó con otra operación.")
    return json.loads(fila["result_data"])


def _guardar_idempotencia(conn, clave, actor_usuario_id, nombre_operacion,
                          payload_hash, referencia, resultado, ahora):
    conn.execute(
        """INSERT INTO idempotencia_operacion
           (clave, actor_usuario_id, operation_name, payload_hash, result_reference, result_data, creado_en)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (clave, actor_usuario_id, nombre_operacion, payload_hash, referencia,
         json.dumps(resultado, ensure_ascii=False, sort_keys=True), _iso(ahora)),
    )


def _devolucion(reserva, ahora):
    inicio = datetime.fromisoformat(reserva["inicio"])
    termino = datetime.fromisoformat(reserva["termino"])
    total = Decimal(str((termino - inicio).total_seconds()))
    restante = Decimal(str((termino - max(ahora, inicio)).total_seconds()))
    return int((Decimal(reserva["monto"]) * restante / total).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP,
    ))


def _registrar_evento_reserva(conn, reserva_id, evento, actor_usuario_id,
                             estado_anterior, estado_nuevo, ahora, payload):
    conn.execute(
        """INSERT INTO eventos_operacion
           (entity_type, entity_id, evento, actor_usuario_id, estado_anterior, estado_nuevo, registrado_en, payload)
           VALUES ('reserva', ?, ?, ?, ?, ?, ?, ?)""",
        (str(reserva_id), evento, actor_usuario_id, estado_anterior, estado_nuevo,
         _iso(ahora), json.dumps(payload, ensure_ascii=False, sort_keys=True)),
    )


def _cancelar_reserva_corporativa(conn, reserva, ahora, actor_usuario_id, propietario_id):
    inicio = datetime.fromisoformat(reserva["inicio"])
    termino = datetime.fromisoformat(reserva["termino"])
    efectivo = conn.execute(
        """SELECT MIN(registrado_en) AS inicio_uso FROM validaciones_acceso
           WHERE reserva_id = ? AND resultado = 'allowed'""",
        (reserva["id"],),
    ).fetchone()["inicio_uso"]
    inicio_uso = datetime.fromisoformat(efectivo) if efectivo else None
    fin_uso = min(ahora, termino)
    segundos = max(0, int((fin_uso - max(inicio, inicio_uso)).total_seconds())) if inicio_uso else 0
    bloques_usados = (segundos + 1799) // 1800
    monto_cobrado = min(int(reserva["monto"]), bloques_usados * 1000)
    monto_devuelto = max(0, int(reserva["monto"]) - monto_cobrado)

    conn.execute("UPDATE reservas SET estado = 'cancelada' WHERE id = ?", (reserva["id"],))
    conn.execute(
        "UPDATE solicitudes_reserva SET estado = 'cancelled', actualizada_en = ? WHERE id = ?",
        (_iso(ahora), reserva["solicitud_id"]),
    )
    if monto_devuelto:
        conn.execute(
            "INSERT INTO reembolsos(reserva_id, fecha, monto, motivo) VALUES (?, ?, ?, ?)",
            (reserva["id"], _iso(ahora), monto_devuelto,
             "Recuperación del propietario; devolución contable de uso no consumido, sin pago real."),
        )
    detalle = {
        "estacionamiento_id": reserva["estacionamiento_id"],
        "inicio": reserva["inicio"], "termino": reserva["termino"],
        "inicio_uso_registrado": efectivo, "bloques_efectivos": bloques_usados,
        "monto_original": int(reserva["monto"]), "monto_cobrado": monto_cobrado,
        "monto_devuelto": monto_devuelto, "sin_pago_real": True,
    }
    _registrar_evento_reserva(
        conn, reserva["id"], "cancelacion_por_recuperacion_propietario",
        actor_usuario_id, "vigente", "cancelada", ahora, detalle,
    )
    _registrar_historial(
        conn, ahora, propietario_id, "cancelar_reserva", reserva["estacionamiento_id"],
        "Sin alternativa corporativa; cobro por uso registrado y devolución contable del saldo no utilizado.",
        inicio, termino, reserva["id"],
    )
    return monto_devuelto, detalle


def cambiar_disponibilidad(propietario_id, identificador, inicio, termino,
                           accion, *, path=DEFAULT_DB, ahora=None,
                           actor_usuario_id=None, idempotency_key=None):
    """Aplica [inicio, término) y toda su contingencia en una única transacción.

    Liberar habilita bloques para clientes; bloquear los reserva para el dueño.
    La reubicación exige el mismo tipo y cobertura de todo el período restante.
    Los reembolsos son registros contables del prototipo, redondeados a pesos.
    """
    ahora = _ahora(ahora)
    _validar_periodo(inicio, termino, ahora)
    if idempotency_key is not None and actor_usuario_id is None:
        raise ValidacionError("La clave de idempotencia requiere una cuenta autenticada.")
    if accion not in ("liberar", "bloquear"):
        raise ValidacionError("Selecciona liberar o bloquear.")
    identificador = (identificador or "").strip().upper()
    resultado = {"reubicadas": [], "canceladas": [], "reembolso_total": 0}
    with conexion(path, escritura=True) as conn:
        payload_hash = None
        if actor_usuario_id is not None:
            if not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key) <= 128:
                raise ValidacionError("La operación requiere una clave de idempotencia válida.")
            identidad = conn.execute(
                """SELECT u.rol, p.id AS propietario_id FROM usuarios u
                   LEFT JOIN propietarios p ON p.usuario_id = u.id WHERE u.id = ?""",
                (actor_usuario_id,),
            ).fetchone()
            if identidad is None or identidad["rol"] != "propietario" or identidad["propietario_id"] is None:
                raise ValidacionError("La cuenta no tiene permisos de propietario.")
            propietario_id = identidad["propietario_id"]
            payload_hash = _hash_payload({
                "estacionamiento_id": identificador,
                "inicio": _iso(inicio),
                "termino": _iso(termino),
                "accion": accion,
            })
            repetido = _resultado_idempotente(
                conn, idempotency_key, actor_usuario_id, "cambiar_disponibilidad", payload_hash,
            )
            if repetido is not None:
                return repetido
        origen = conn.execute(
            "SELECT * FROM estacionamientos WHERE identificador = ? AND propietario_id = ?",
            (identificador, propietario_id),
        ).fetchone()
        if not origen:
            raise ValidacionError("El estacionamiento no pertenece al propietario seleccionado.")
        perfil_propietario = conn.execute(
            "SELECT usuario_id FROM propietarios WHERE id = ?", (propietario_id,),
        ).fetchone()
        participacion = conn.execute(
            "SELECT estado, actor_usuario_id FROM participacion_corporativa WHERE estacionamiento_id = ?",
            (identificador,),
        ).fetchone()
        actor_propietario = actor_usuario_id
        if actor_propietario is None and perfil_propietario:
            actor_propietario = perfil_propietario["usuario_id"]
        if actor_propietario is None and participacion:
            actor_propietario = participacion["actor_usuario_id"]
        if accion == "bloquear":
            afectadas = conn.execute(
                """SELECT * FROM reservas WHERE estacionamiento_id = ? AND estado = 'vigente'
                   AND inicio < ? AND termino > ? AND termino > ? ORDER BY inicio, id""",
                (identificador, _iso(termino), _iso(inicio), _iso(ahora)),
            ).fetchall()
            for reserva in afectadas:
                destino = _destino_disponible(conn, origen, reserva, ahora)
                if destino:
                    detalle_reasignacion = (
                        f"Recuperación prioritaria del propietario; destino {destino}."
                    )
                    asignacion = None
                    if (reserva["solicitud_id"] is not None
                            or reserva["solicitud_particular_id"] is not None):
                        asignacion = conn.execute(
                            """SELECT * FROM asignaciones_reserva
                               WHERE reserva_id = ? AND fin_reasignacion IS NULL""",
                            (reserva["id"],),
                        ).fetchone()
                        if asignacion is None:
                            raise ValidacionError("La reserva corporativa no tiene una asignación activa trazable.")
                        actor_asignacion = actor_propietario or asignacion["actor_usuario_id"]
                        conn.execute(
                            """UPDATE asignaciones_reserva SET fin_reasignacion = ?,
                               motivo = COALESCE(motivo, '') || ? WHERE id = ?""",
                            (_iso(ahora), f" | {detalle_reasignacion}", asignacion["id"]),
                        )
                        inicio_segmento = max(datetime.fromisoformat(reserva["inicio"]), ahora)
                        conn.execute(
                            """INSERT INTO asignaciones_reserva
                               (reserva_id, estacionamiento_id, inicio, termino, asignado_en,
                                actor_usuario_id, motivo)
                               VALUES (?, ?, ?, ?, ?, ?, ?)""",
                            (reserva["id"], destino, _iso(inicio_segmento), reserva["termino"],
                             _iso(ahora), actor_asignacion, detalle_reasignacion),
                        )
                    conn.execute("UPDATE reservas SET estacionamiento_id = ? WHERE id = ?",
                                 (destino, reserva["id"]))
                    if (reserva["solicitud_id"] is not None
                            or reserva["solicitud_particular_id"] is not None):
                        _registrar_evento_reserva(
                            conn, reserva["id"], "reasignacion_por_recuperacion_propietario",
                            actor_propietario, identificador, destino, ahora,
                            {"motivo": detalle_reasignacion, "inicio": reserva["inicio"],
                             "termino": reserva["termino"], "monto": int(reserva["monto"])},
                        )
                    _registrar_historial(conn, ahora, propietario_id, "reubicar_reserva", identificador,
                                         "Reubicación por bloqueo del propietario.", inicio, termino,
                                         reserva["id"], destino)
                    resultado["reubicadas"].append({"reserva_id": reserva["id"], "destino": destino})
                else:
                    if reserva["solicitud_id"] is not None:
                        monto, _ = _cancelar_reserva_corporativa(
                            conn, reserva, ahora, actor_propietario, propietario_id,
                        )
                    elif reserva["solicitud_particular_id"] is not None:
                        monto = 0
                        conn.execute(
                            """UPDATE asignaciones_reserva SET fin_reasignacion = ?,
                               motivo = COALESCE(motivo, '') || ' | Cancelada por recuperación del propietario.'
                               WHERE reserva_id = ? AND fin_reasignacion IS NULL""",
                            (_iso(ahora), reserva["id"]),
                        )
                        conn.execute("UPDATE reservas SET estado = 'cancelada' WHERE id = ?", (reserva["id"],))
                        conn.execute(
                            "UPDATE solicitudes_particulares SET estado = 'cancelled', actualizada_en = ? WHERE id = ?",
                            (_iso(ahora), reserva["solicitud_particular_id"]),
                        )
                        _registrar_evento_reserva(
                            conn, reserva["id"], "cancelacion_por_recuperacion_propietario",
                            actor_propietario, "vigente", "cancelada", ahora,
                            {"motivo": "Recuperación prioritaria del propietario.",
                             "sin_pago_real": True, "reembolso_no_definido": True},
                        )
                        _registrar_historial(conn, ahora, propietario_id, "cancelar_reserva", identificador,
                                             "Sin alternativa; solicitud B2C cancelada. No se registra reembolso: no hay cobro real ni política aprobada.",
                                             inicio, termino, reserva["id"])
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
        if participacion:
            ofrecido = int(accion == "liberar" and participacion["estado"] == "activa")
            operacion = idempotency_key or uuid.uuid4().hex
            conn.executemany(
                """INSERT INTO eventos_oferta
                   (estacionamiento_id, inicio, termino, ofrecido, registrado_en, actor_usuario_id, origen_operacion)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                ((identificador, bloque, _iso(datetime.fromisoformat(bloque) + BLOQUE), ofrecido,
                  _iso(ahora), participacion["actor_usuario_id"], operacion)
                 for bloque in _bloques(inicio, termino)),
            )
        _registrar_historial(conn, ahora, propietario_id, accion, identificador,
                             "Período disponible para clientes." if accion == "liberar"
                             else "Período reservado para el propietario.", inicio, termino)
        actor_evento = actor_usuario_id
        if actor_evento is None and participacion:
            actor_evento = participacion["actor_usuario_id"]
        if actor_evento is None:
            actor_evento = actor_propietario
        detalle_evento = {
            "inicio": _iso(inicio), "termino": _iso(termino), "accion": accion,
            "resultado": resultado,
        }
        conn.execute(
            """INSERT INTO eventos_operacion
               (entity_type, entity_id, evento, actor_usuario_id, estado_anterior, estado_nuevo, registrado_en, payload)
               VALUES ('estacionamiento', ?, ?, ?, NULL, ?, ?, ?)""",
            (identificador, f"disponibilidad_{accion}", actor_evento, accion, _iso(ahora),
             json.dumps(detalle_evento, ensure_ascii=False, sort_keys=True)),
        )
        if idempotency_key is not None:
            _guardar_idempotencia(
                conn, idempotency_key, actor_usuario_id, "cambiar_disponibilidad",
                payload_hash, identificador, resultado, ahora,
            )
    return resultado


def cambiar_disponibilidad_autenticada(actor_usuario_id, identificador, inicio, termino,
                                       accion, *, path=DEFAULT_DB, ahora=None,
                                       idempotency_key):
    """Operación pública: deriva propietario y valida actor dentro de la transacción."""
    return cambiar_disponibilidad(
        None, identificador, inicio, termino, accion, path=path, ahora=ahora,
        actor_usuario_id=actor_usuario_id, idempotency_key=idempotency_key,
    )
