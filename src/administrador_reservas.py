"""Operaciones administrativas para reservas corporativas y control de acceso."""

from datetime import datetime, timedelta
import hashlib
import json

from src.cliente import normalizar_patente, vehiculo_con_reserva_solapada
from src.database import DEFAULT_DB, conexion
from src.equidad import ordenar_candidatos


class ErrorAdministrador(ValueError):
    """Solicitud administrativa inválida o no autorizada."""


def _datetime(value, field="Fecha"):
    if value is None:
        value = datetime.now().replace(microsecond=0)
    if isinstance(value, str):
        try:
            value = datetime.strptime(value, "%Y-%m-%dT%H:%M:%S")
        except ValueError as exc:
            raise ErrorAdministrador(f"{field} debe ser ISO local a segundos.") from exc
    if (not isinstance(value, datetime) or value.tzinfo is not None
            or value.microsecond):
        raise ErrorAdministrador(f"{field} debe ser local, sin zona y a segundos.")
    return value


def _iso(value, field="Fecha"):
    return _datetime(value, field).isoformat(timespec="seconds")


def _admin(conn, actor_user_id):
    row = conn.execute("SELECT rol FROM usuarios WHERE id=?", (actor_user_id,)).fetchone()
    if row is None or row["rol"] != "administrador":
        raise ErrorAdministrador("Se requiere rol administrador.")


def _idempotency(conn, actor_user_id, operation, idempotency_key, payload):
    if (not isinstance(idempotency_key, str) or not idempotency_key.strip()
            or len(idempotency_key) > 128):
        raise ErrorAdministrador("Clave de idempotencia obligatoria (1-128 caracteres).")
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    row = conn.execute(
        "SELECT * FROM idempotencia_operacion WHERE clave=?", (idempotency_key,),
    ).fetchone()
    if row is None:
        return idempotency_key, digest, None
    if (row["actor_usuario_id"] != actor_user_id
            or row["operation_name"] != operation
            or row["payload_hash"] != digest):
        raise ErrorAdministrador("Conflicto de clave de idempotencia.")
    return idempotency_key, digest, json.loads(row["result_data"])


def _save_idempotency(conn, actor_user_id, operation, key, digest, result, now):
    conn.execute(
        """INSERT INTO idempotencia_operacion
           (clave,actor_usuario_id,operation_name,payload_hash,result_reference,result_data,creado_en)
           VALUES(?,?,?,?,?,?,?)""",
        (key, actor_user_id, operation, digest, str(result.get("id", "")),
         json.dumps(result, ensure_ascii=False, sort_keys=True), now),
    )


def _event(conn, entity_type, entity_id, event, actor_user_id, now, payload,
           old_state=None, new_state=None):
    conn.execute(
        """INSERT INTO eventos_operacion
           (entity_type,entity_id,evento,actor_usuario_id,estado_anterior,estado_nuevo,registrado_en,payload)
           VALUES(?,?,?,?,?,?,?,?)""",
        (entity_type, str(entity_id), event, actor_user_id, old_state, new_state,
         now, json.dumps(payload, ensure_ascii=False, sort_keys=True)),
    )


def _booking_blocks(start, end):
    blocks = []
    cursor = start
    while cursor < end:
        blocks.append(cursor.isoformat(timespec="seconds"))
        cursor += timedelta(minutes=30)
    return blocks


def _validar_vehiculo_sin_otra_reserva(conn, vehiculo_id, inicio, termino,
                                       *, solicitud_b2b_id=None,
                                       solicitud_b2c_id=None):
    """Revalida solapamientos del vehículo al asignar solicitudes existentes."""
    if vehiculo_con_reserva_solapada(conn, vehiculo_id, inicio, termino,
                                     excluir_b2b_id=solicitud_b2b_id,
                                     excluir_b2c_id=solicitud_b2c_id):
        raise ErrorAdministrador(
            "El vehículo ya tiene otra solicitud pendiente o reserva vigente "
            "que se cruza con ese período."
        )


def _peak_with_proposed(conn, convenio_id, start, end):
    rows = conn.execute(
        """SELECT s.inicio,s.termino FROM solicitudes_reserva s
           LEFT JOIN reservas r ON r.solicitud_id=s.id
           WHERE s.convenio_id=? AND s.estado='confirmed'
             AND (r.estado IS NULL OR r.estado='vigente')
             AND s.inicio<? AND s.termino>?""",
        (convenio_id, end, start),
    ).fetchall()
    events = [(start, 1), (end, -1)]
    for row in rows:
        events.append((row["inicio"], 1))
        events.append((row["termino"], -1))
    current = maximum = 0
    for _, delta in sorted(events, key=lambda item: (item[0], item[1])):
        current += delta
        maximum = max(maximum, current)
    return maximum


def _no_space(conn, actor_user_id, request_id, key, digest, now, reason):
    result = {
        "id": request_id,
        "resultado": "no_space",
        "status": "no_space",
        "motivo": reason,
    }
    _event(
        conn, "solicitud_reserva", request_id, "asignacion_sin_espacio",
        actor_user_id, now, result, old_state="pending_assignment",
        new_state="pending_assignment",
    )
    _save_idempotency(conn, actor_user_id, "asignar_reserva", key, digest, result, now)
    return result


def asignar_reserva(actor_user_id, solicitud_id, *, path=DEFAULT_DB, ahora=None,
                    idempotency_key):
    now = _iso(ahora, "Ahora")
    payload = {"solicitud_id": solicitud_id}
    operation = "asignar_reserva"
    with conexion(path, escritura=True) as conn:
        _admin(conn, actor_user_id)
        key, digest, previous = _idempotency(
            conn, actor_user_id, operation, idempotency_key, payload,
        )
        if previous is not None:
            return previous

        request = conn.execute(
            """SELECT s.*,co.nombre AS empresa_nombre,co.estado AS empresa_estado,
                      c.estado AS convenio_estado,c.vigente_desde,c.vigente_hasta,
                      c.cupo_maximo,a.estado AS autorizacion_estado,
                      a.referencia_externa,a.valido_desde,a.valido_hasta,
                      a.conductor_id AS autorizacion_conductor_id,
                      a.vehiculo_id AS autorizacion_vehiculo_id,
                      d.estado AS conductor_estado,v.estado AS vehiculo_estado
               FROM solicitudes_reserva s
               JOIN convenios c ON c.id=s.convenio_id
               JOIN empresas co ON co.id=c.empresa_id
               JOIN autorizaciones_empresa a ON a.id=s.autorizacion_id
               JOIN usuarios au ON au.id=a.registrado_por AND au.rol='administrador'
               JOIN conductores d ON d.id=s.conductor_id AND d.cliente_usuario_id=s.cliente_usuario_id
               JOIN vehiculos v ON v.id=s.vehiculo_id AND v.cliente_usuario_id=s.cliente_usuario_id
               WHERE s.id=?""",
            (solicitud_id,),
        ).fetchone()
        if request is None or request["estado"] != "pending_assignment":
            raise ErrorAdministrador("La solicitud no existe o no está pendiente de asignación.")
        start = _datetime(request["inicio"], "Inicio de reserva")
        end = _datetime(request["termino"], "Término de reserva")
        _validar_vehiculo_sin_otra_reserva(
            conn, request["vehiculo_id"], request["inicio"], request["termino"],
            solicitud_b2b_id=solicitud_id,
        )
        current = _datetime(now, "Ahora")
        if (end <= start or start <= current or start.minute not in (0, 30)
                or end.minute not in (0, 30) or start.second or end.second
                or (end - start).total_seconds() % 1800):
            raise ErrorAdministrador("El período debe ser futuro y estar compuesto por bloques completos de 30 minutos.")
        start_value = start.isoformat(timespec="seconds")
        end_value = end.isoformat(timespec="seconds")
        if (request["empresa_estado"] != "activa"
                or request["convenio_estado"] != "vigente"
                or request["vigente_desde"] > start_value
                or request["vigente_hasta"] < end_value):
            raise ErrorAdministrador("Empresa o convenio no vigentes durante todo el período.")
        if (request["conductor_estado"] != "activo"
                or request["vehiculo_estado"] != "activo"):
            raise ErrorAdministrador("Conductor y vehículo deben permanecer activos para asignar.")
        if (request["autorizacion_estado"] != "active"
                or not request["referencia_externa"]
                or not request["referencia_externa"].strip()
                or request["autorizacion_conductor_id"] != request["conductor_id"]
                or request["autorizacion_vehiculo_id"] != request["vehiculo_id"]
                or request["valido_desde"] > start_value
                or (request["valido_hasta"] is not None
                    and request["valido_hasta"] < end_value)):
            raise ErrorAdministrador("La autorización externa no cubre el período solicitado.")

        if _peak_with_proposed(conn, request["convenio_id"], start_value, end_value) > request["cupo_maximo"]:
            return _no_space(
                conn, actor_user_id, solicitud_id, key, digest, now,
                "cupo_maximo_alcanzado",
            )

        blocks = _booking_blocks(start, end)
        candidates = []
        for row in conn.execute(
            """SELECT e.identificador AS estacionamiento_id,e.propietario_id
               FROM estacionamientos e
               JOIN participacion_corporativa p
                 ON p.estacionamiento_id=e.identificador AND p.estado='activa'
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
            return _no_space(
                conn, actor_user_id, solicitud_id, key, digest, now,
                "sin_estacionamiento_elegible",
            )

        station_id = ranked[0]["estacionamiento_id"]
        cursor = conn.execute(
            """INSERT INTO reservas
               (cliente,estacionamiento_id,inicio,termino,estado,monto,solicitud_id)
               VALUES(?,?,?,?,'vigente',?,?)""",
            (request["empresa_nombre"], station_id, start_value, end_value,
             request["monto"], solicitud_id),
        )
        reservation_id = cursor.lastrowid
        conn.execute(
            "UPDATE solicitudes_reserva SET estado='confirmed',actualizada_en=? WHERE id=?",
            (now, solicitud_id),
        )
        conn.execute(
            """INSERT INTO asignaciones_reserva
               (reserva_id,estacionamiento_id,inicio,termino,asignado_en,actor_usuario_id,motivo)
               VALUES(?,?,?,?,?,?,?)""",
            (reservation_id, station_id, start_value, end_value, now, actor_user_id,
             "Asignación corporativa"),
        )
        result = {
            "id": reservation_id, "solicitud_id": solicitud_id,
            "estacionamiento_id": station_id,
            "resultado": "assigned", "status": "assigned",
            "monto_es_cobro": False,
            "monto_tipo": "estimacion_provisional_no_cobrable",
        }
        _event(conn, "reserva", reservation_id, "asignada", actor_user_id,
               now, result, old_state="pending_assignment", new_state="confirmed")
        _save_idempotency(conn, actor_user_id, operation, key, digest, result, now)
        return result


def _remaining_block_starts(start, end, current):
    effective = max(start, current)
    if effective >= end:
        return effective, []
    first = effective
    if effective > start:
        first = effective.replace(minute=(effective.minute // 30) * 30,
                                  second=0, microsecond=0)
    values = []
    while first < end:
        values.append(first.isoformat(timespec="seconds"))
        first += timedelta(minutes=30)
    return effective, values


def reasignar_reserva(actor_user_id, reserva_id, estacionamiento_nuevo, motivo,
                      *, path=DEFAULT_DB, ahora=None, idempotency_key):
    now = _iso(ahora, "Ahora")
    reason = motivo.strip() if isinstance(motivo, str) else ""
    if not 1 <= len(reason) <= 500:
        raise ErrorAdministrador("Indica un motivo de reasignación de hasta 500 caracteres.")
    if not isinstance(estacionamiento_nuevo, str) or not estacionamiento_nuevo.strip():
        raise ErrorAdministrador("El estacionamiento de destino es obligatorio.")
    payload = {
        "reserva_id": reserva_id,
        "estacionamiento_nuevo": estacionamiento_nuevo,
        "motivo": reason,
    }
    operation = "reasignar_reserva"
    with conexion(path, escritura=True) as conn:
        _admin(conn, actor_user_id)
        key, digest, previous = _idempotency(
            conn, actor_user_id, operation, idempotency_key, payload,
        )
        if previous is not None:
            return previous
        booking = conn.execute(
            """SELECT r.*,a.id AS asignacion_id,a.estacionamiento_id AS estacionamiento_origen,
                      source.tipo AS tipo_origen
               FROM reservas r JOIN asignaciones_reserva a
                 ON a.reserva_id=r.id AND a.fin_reasignacion IS NULL
               JOIN estacionamientos source ON source.identificador=a.estacionamiento_id
               WHERE r.id=? AND r.solicitud_id IS NOT NULL AND r.estado='vigente'""",
            (reserva_id,),
        ).fetchone()
        if booking is None:
            raise ErrorAdministrador("La reserva corporativa no tiene una asignación vigente.")
        if estacionamiento_nuevo.casefold() == booking["estacionamiento_origen"].casefold():
            raise ErrorAdministrador("El destino debe ser distinto del estacionamiento actual.")
        start = _datetime(booking["inicio"], "Inicio de reserva")
        end = _datetime(booking["termino"], "Término de reserva")
        current = _datetime(now, "Ahora")
        if end <= start or current >= end:
            raise ErrorAdministrador("La reserva ya terminó o tiene un intervalo inválido.")
        effective, blocks = _remaining_block_starts(start, end, current)
        destination = conn.execute(
            """SELECT p.estado,e.tipo FROM estacionamientos e
               JOIN participacion_corporativa p ON p.estacionamiento_id=e.identificador
               WHERE e.identificador=?""",
            (estacionamiento_nuevo,),
        ).fetchone()
        available = {
            row["inicio"] for row in conn.execute(
                """SELECT inicio FROM disponibilidad
                   WHERE estacionamiento_id=? AND disponible=1""",
                (estacionamiento_nuevo,),
            )
        }
        conflict = conn.execute(
            """SELECT 1 FROM reservas WHERE estacionamiento_id=? AND estado='vigente'
               AND id<>? AND inicio<? AND termino>? LIMIT 1""",
            (estacionamiento_nuevo, reserva_id, booking["termino"], effective.isoformat(timespec="seconds")),
        ).fetchone()
        if (destination is None or destination["estado"] != "activa"
                or destination["tipo"] != booking["tipo_origen"]
                or not blocks or not all(block in available for block in blocks)
                or conflict is not None):
            raise ErrorAdministrador("El destino no está disponible para todo el período restante.")

        conn.execute(
            """UPDATE asignaciones_reserva SET fin_reasignacion=?,
               motivo=CASE WHEN motivo IS NULL OR trim(motivo)='' THEN ?
                           ELSE motivo || ' | ' || ? END WHERE id=?""",
            (now, reason, reason, booking["asignacion_id"]),
        )
        conn.execute(
            """INSERT INTO asignaciones_reserva
               (reserva_id,estacionamiento_id,inicio,termino,asignado_en,actor_usuario_id,motivo)
               VALUES(?,?,?,?,?,?,?)""",
            (reserva_id, estacionamiento_nuevo, effective.isoformat(timespec="seconds"),
             booking["termino"], now, actor_user_id, reason),
        )
        conn.execute(
            "UPDATE reservas SET estacionamiento_id=? WHERE id=?",
            (estacionamiento_nuevo, reserva_id),
        )
        result = {
            "id": reserva_id, "estacionamiento_origen": booking["estacionamiento_origen"],
            "estacionamiento_id": estacionamiento_nuevo, "resultado": "reassigned",
            "status": "reassigned",
        }
        _event(conn, "reserva", reserva_id, "reasignada", actor_user_id,
               now, {**result, "motivo": reason})
        _save_idempotency(conn, actor_user_id, operation, key, digest, result, now)
        return result


def listar_estacionamientos_corporativos(actor_user_id, *, path=DEFAULT_DB):
    """Devuelve únicamente destinos con adhesión corporativa activa."""
    with conexion(path) as conn:
        _admin(conn, actor_user_id)
        return [dict(row) for row in conn.execute(
            """SELECT e.identificador AS estacionamiento_id,e.propietario_id,p.condiciones
               FROM estacionamientos e
               JOIN participacion_corporativa p
                 ON p.estacionamiento_id=e.identificador AND p.estado='activa'
               ORDER BY e.identificador""",
        )]


def listar_nombres_clientes(actor_user_id, *, path=DEFAULT_DB):
    """Nombres de las cuentas cliente por id, para identificar solicitudes en el panel."""
    with conexion(path) as conn:
        _admin(conn, actor_user_id)
        return {row["id"]: row["nombre"] for row in conn.execute(
            "SELECT id,nombre FROM usuarios WHERE rol='cliente'",
        )}


def listar_eventos_operacion(actor_user_id, *, limite=200, path=DEFAULT_DB):
    """Eventos de operación más recientes primero (solo lectura)."""
    with conexion(path) as conn:
        _admin(conn, actor_user_id)
        return [dict(row) for row in conn.execute(
            """SELECT entity_type,entity_id,evento,estado_anterior,estado_nuevo,registrado_en,payload
               FROM eventos_operacion ORDER BY id DESC LIMIT ?""",
            (limite,),
        )]


def listar_candidatos_asignacion(actor_user_id, inicio, termino, modalidad, *,
                                 path=DEFAULT_DB, ahora=None):
    """Vista previa de espacios elegibles, ordenados por equidad, antes de asignar.

    B2B considera solo espacios con participación corporativa activa; B2C, todos.
    Elegible: todos los bloques de 30 minutos disponibles y sin reserva vigente
    solapada. La asignación real vuelve a validar todo en su propia transacción.
    """
    start = datetime.fromisoformat(inicio)
    end = datetime.fromisoformat(termino)
    start_value = start.isoformat(timespec="seconds")
    end_value = end.isoformat(timespec="seconds")
    blocks = _booking_blocks(start, end)
    with conexion(path) as conn:
        _admin(conn, actor_user_id)
        if modalidad == "B2B":
            ids = [row["estacionamiento_id"] for row in conn.execute(
                """SELECT e.identificador AS estacionamiento_id FROM estacionamientos e
                   JOIN participacion_corporativa p
                     ON p.estacionamiento_id=e.identificador AND p.estado='activa'
                   ORDER BY e.identificador""",
            )]
        else:
            ids = [row[0] for row in conn.execute(
                "SELECT identificador FROM estacionamientos ORDER BY identificador",
            )]
        eligible = []
        for ident in ids:
            conflict = conn.execute(
                "SELECT 1 FROM reservas WHERE estacionamiento_id=? AND estado='vigente' AND inicio<? AND termino>? LIMIT 1",
                (ident, end_value, start_value),
            ).fetchone()
            available = {row[0] for row in conn.execute(
                "SELECT inicio FROM disponibilidad WHERE estacionamiento_id=? AND disponible=1 AND inicio>=? AND inicio<?",
                (ident, start_value, end_value),
            )}
            if conflict is None and all(block in available for block in blocks):
                eligible.append(ident)
        owner_candidates = [dict(row) for row in conn.execute(
            "SELECT identificador AS estacionamiento_id,propietario_id FROM estacionamientos WHERE identificador IN (%s)"
            % (",".join("?" for _ in eligible) or "NULL"),
            eligible,
        )]
        ranked = ordenar_candidatos(conn, owner_candidates, ahora or datetime.now().replace(microsecond=0))
    return [row["estacionamiento_id"] for row in ranked]


def listar_destinos_reasignacion(actor_user_id, reserva_id, estacionamiento_origen,
                                 inicio, termino, *, path=DEFAULT_DB, ahora=None):
    """Vista previa de destinos corporativos compatibles para reasignar una reserva.

    Compatible: mismo tipo que el origen, bloques restantes disponibles desde el
    bloque actual y sin otra reserva vigente solapada. ``reasignar_reserva``
    vuelve a validar al ejecutar.
    """
    start = datetime.fromisoformat(inicio)
    end = datetime.fromisoformat(termino)
    now = ahora or datetime.now()
    effective = max(start, now.replace(minute=(now.minute // 30) * 30, second=0, microsecond=0))
    blocks = _booking_blocks(effective, end)
    eligible = []
    with conexion(path) as conn:
        _admin(conn, actor_user_id)
        destinations = [row["estacionamiento_id"] for row in conn.execute(
            """SELECT e.identificador AS estacionamiento_id FROM estacionamientos e
               JOIN participacion_corporativa p
                 ON p.estacionamiento_id=e.identificador AND p.estado='activa'
               ORDER BY e.identificador""",
        )]
        source = conn.execute(
            "SELECT tipo FROM estacionamientos WHERE identificador=?", (estacionamiento_origen,),
        ).fetchone()
        for ident in destinations:
            if ident == estacionamiento_origen:
                continue
            space = conn.execute("SELECT tipo FROM estacionamientos WHERE identificador=?", (ident,)).fetchone()
            available = {row[0] for row in conn.execute(
                "SELECT inicio FROM disponibilidad WHERE estacionamiento_id=? AND disponible=1", (ident,),
            )}
            conflict = conn.execute(
                "SELECT 1 FROM reservas WHERE estacionamiento_id=? AND estado='vigente' AND id<>? AND inicio<? AND termino>? LIMIT 1",
                (ident, reserva_id, termino, effective.isoformat(timespec="seconds")),
            ).fetchone()
            if (space and source and space[0] == source[0] and blocks
                    and all(block in available for block in blocks) and conflict is None):
                eligible.append(ident)
    return eligible


def validar_acceso(actor_user_id, reserva_id, conductor_id, patente_presentada,
                   *, path=DEFAULT_DB, ahora=None, idempotency_key):
    now = _iso(ahora, "Ahora")
    if isinstance(conductor_id, bool) or not isinstance(conductor_id, int) or conductor_id < 1:
        raise ErrorAdministrador("El identificador de conductor es inválido.")
    raw_plate = patente_presentada if isinstance(patente_presentada, str) else ""
    if len(raw_plate) > 100:
        raise ErrorAdministrador("La patente presentada excede el tamaño permitido.")
    plate, valid_plate = normalizar_patente(raw_plate)
    payload = {
        "reserva_id": reserva_id, "conductor_id": conductor_id,
        "patente_presentada": raw_plate,
    }
    operation = "validar_acceso"
    with conexion(path, escritura=True) as conn:
        _admin(conn, actor_user_id)
        key, digest, previous = _idempotency(
            conn, actor_user_id, operation, idempotency_key, payload,
        )
        if previous is not None:
            return previous
        if conn.execute("SELECT 1 FROM conductores WHERE id=?", (conductor_id,)).fetchone() is None:
            raise ErrorAdministrador("El conductor presentado no existe.")
        booking = conn.execute(
            """SELECT r.*,s.conductor_id AS conductor_reservado,
                      s.vehiculo_id,s.autorizacion_id,
                      a.conductor_id AS conductor_autorizado,
                      a.vehiculo_id AS vehiculo_autorizado,a.estado AS autorizacion_estado,
                      a.referencia_externa,a.valido_desde,a.valido_hasta,
                      d.estado AS conductor_estado,v.estado AS vehiculo_estado,
                      v.patente AS patente_registrada
               FROM reservas r
               JOIN solicitudes_reserva s ON s.id=r.solicitud_id
               JOIN autorizaciones_empresa a ON a.id=s.autorizacion_id
               JOIN conductores d ON d.id=s.conductor_id
               JOIN vehiculos v ON v.id=s.vehiculo_id
               WHERE r.id=?""",
            (reserva_id,),
        ).fetchone()
        if booking is None:
            raise ErrorAdministrador("La reserva corporativa no existe.")
        current = _datetime(now, "Ahora")
        start = _datetime(booking["inicio"], "Inicio de reserva")
        end = _datetime(booking["termino"], "Término de reserva")
        assignment = conn.execute(
            """SELECT 1 FROM asignaciones_reserva
               WHERE reserva_id=? AND fin_reasignacion IS NULL
                 AND inicio<=? AND termino>? LIMIT 1""",
            (reserva_id, now, now),
        ).fetchone()
        auth_end_valid = (
            booking["valido_hasta"] is None
            or booking["valido_hasta"] >= booking["termino"]
        )
        reason = "validacion_correcta"
        allowed = True
        checks = (
            (booking["estado"] == "vigente" and start <= current < end, "reserva_fuera_de_vigencia"),
            (assignment is not None, "sin_asignacion_vigente"),
            (conductor_id == booking["conductor_reservado"] == booking["conductor_autorizado"], "conductor_no_autorizado"),
            (booking["vehiculo_autorizado"] == booking["vehiculo_id"], "vehiculo_no_autorizado"),
            (booking["autorizacion_estado"] == "active" and bool(booking["referencia_externa"] and booking["referencia_externa"].strip()), "autorizacion_no_activa"),
            (booking["valido_desde"] <= booking["inicio"] and auth_end_valid, "autorizacion_fuera_de_vigencia"),
            (booking["conductor_estado"] == "activo", "conductor_inactivo"),
            (booking["vehiculo_estado"] == "activo", "vehiculo_inactivo"),
            (valid_plate and plate == normalizar_patente(booking["patente_registrada"])[0], "patente_no_coincide"),
        )
        for passed, failure_reason in checks:
            if not passed:
                allowed = False
                reason = failure_reason
                break
        result = {
            "id": reserva_id,
            "resultado": "allowed" if allowed else "denied",
            "motivo": reason,
        }
        conn.execute(
            """INSERT INTO validaciones_acceso
               (reserva_id,conductor_id,vehiculo_id,patente_presentada,resultado,
                actor_usuario_id,admin_user_id,registrado_en,motivo)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (reserva_id, conductor_id, booking["vehiculo_id"],
             plate or raw_plate.strip(), result["resultado"], actor_user_id,
             actor_user_id, now, reason),
        )
        _event(
            conn, "reserva", reserva_id, f"acceso_{result['resultado']}",
            actor_user_id, now, {**result, "conductor_presentado": conductor_id,
                                  "patente_presentada": plate},
        )
        _save_idempotency(conn, actor_user_id, operation, key, digest, result, now)
        return result
