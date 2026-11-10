"""Operaciones administrativas para empresas, convenios y autorizaciones."""

from datetime import datetime
import hashlib
import json
import sqlite3

from .database import DEFAULT_DB, conexion


class ErrorAdministracion(ValueError):
    """Datos o transición administrativa inválidos."""


def _ahora(value):
    if value is None:
        value = datetime.now()
    if not isinstance(value, datetime) or value.tzinfo is not None:
        raise ErrorAdministracion("ahora debe ser una fecha y hora local sin zona.")
    return value.replace(microsecond=0).isoformat(timespec="seconds")


def _fecha(value, campo):
    if not isinstance(value, str):
        raise ErrorAdministracion(f"{campo} debe ser ISO local a segundos.")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%S")
    except ValueError as exc:
        raise ErrorAdministracion(f"{campo} debe ser ISO local a segundos.") from exc
    if parsed.isoformat(timespec="seconds") != value:
        raise ErrorAdministracion(f"{campo} debe ser ISO local a segundos.")
    return value


def _texto(value, campo, *, max_len=2000, allow_empty=False):
    if not isinstance(value, str):
        raise ErrorAdministracion(f"{campo} debe ser texto.")
    cleaned = value.strip()
    if (not cleaned and not allow_empty) or len(cleaned) > max_len:
        raise ErrorAdministracion(f"{campo} inválido.")
    return cleaned


def _admin(conn, actor_user_id):
    row = conn.execute("SELECT rol FROM usuarios WHERE id=?", (actor_user_id,)).fetchone()
    if row is None or row["rol"] != "administrador":
        raise PermissionError("Se requiere rol administrador.")


def _key(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 128:
        raise ErrorAdministracion("La clave de idempotencia es obligatoria (1-128 caracteres).")
    return value


def _check_idempotency(conn, actor, operation, payload, key):
    key = _key(key)
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    previous = conn.execute(
        "SELECT * FROM idempotencia_operacion WHERE clave=?", (key,),
    ).fetchone()
    if previous is not None:
        if (previous["actor_usuario_id"] != actor
                or previous["operation_name"] != operation
                or previous["payload_hash"] != digest):
            raise ErrorAdministracion("Conflicto de clave de idempotencia.")
        return key, digest, json.loads(previous["result_data"])
    return key, digest, None


def _record(conn, actor, operation, payload, key, digest, result, entity_type,
            entity_id, event, now, old_state=None, new_state=None):
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    conn.execute(
        """INSERT INTO eventos_operacion
           (entity_type,entity_id,evento,actor_usuario_id,estado_anterior,estado_nuevo,registrado_en,payload)
           VALUES(?,?,?,?,?,?,?,?)""",
        (entity_type, str(entity_id), event, actor, old_state, new_state, now, canonical),
    )
    conn.execute(
        """INSERT INTO idempotencia_operacion
           (clave,actor_usuario_id,operation_name,payload_hash,result_reference,result_data,creado_en)
           VALUES(?,?,?,?,?,?,?)""",
        (key, actor, operation, digest, str(entity_id),
         json.dumps(result, ensure_ascii=False, sort_keys=True), now),
    )
    return result


def _peak_concurrency(conn, convenio_id):
    events = []
    for row in conn.execute(
        """SELECT inicio,termino FROM solicitudes_reserva
           WHERE convenio_id=? AND estado='confirmed'""",
        (convenio_id,),
    ):
        events.append((row["inicio"], 1))
        events.append((row["termino"], -1))
    count = maximum = 0
    for _, delta in sorted(events, key=lambda item: (item[0], item[1])):
        count += delta
        maximum = max(maximum, count)
    return maximum


def crear_empresa(actor_user_id, nombre, *, path=DEFAULT_DB, ahora=None,
                  idempotency_key):
    cleaned_name = _texto(nombre, "Nombre de empresa", max_len=150)
    payload = {"nombre": cleaned_name}
    now = _ahora(ahora)
    with conexion(path, escritura=True) as conn:
        _admin(conn, actor_user_id)
        key, digest, previous = _check_idempotency(
            conn, actor_user_id, "crear_empresa", payload, idempotency_key,
        )
        if previous is not None:
            return previous
        try:
            cursor = conn.execute(
                "INSERT INTO empresas(nombre,estado,creado_en) VALUES(?,'activa',?)",
                (cleaned_name, now),
            )
        except sqlite3.IntegrityError as exc:
            raise ErrorAdministracion("La empresa ya existe o sus datos no son válidos.") from exc
        result = {"id": cursor.lastrowid, "nombre": cleaned_name, "estado": "activa"}
        return _record(
            conn, actor_user_id, "crear_empresa", payload, key, digest, result,
            "empresa", cursor.lastrowid, "empresa_creada", now,
            new_state="activa",
        )


def gestionar_convenio(actor_user_id, accion, *, convenio_id=None, empresa_id=None,
                       nombre=None, vigente_desde=None, vigente_hasta=None,
                       cupo_maximo=None, condiciones=None, path=DEFAULT_DB,
                       ahora=None, idempotency_key):
    action = _texto(accion, "Acción", max_len=32)
    now = _ahora(ahora)
    normalized = {
        "accion": action,
        "convenio_id": convenio_id,
        "empresa_id": empresa_id,
        "nombre": _texto(nombre, "Nombre del convenio", max_len=150) if nombre is not None else None,
        "vigente_desde": _fecha(vigente_desde, "Vigente desde") if vigente_desde is not None else None,
        "vigente_hasta": _fecha(vigente_hasta, "Vigente hasta") if vigente_hasta is not None else None,
        "cupo_maximo": cupo_maximo,
        "condiciones": _texto(condiciones, "Condiciones", allow_empty=True) if condiciones is not None else None,
    }
    payload = normalized
    with conexion(path, escritura=True) as conn:
        _admin(conn, actor_user_id)
        key, digest, previous = _check_idempotency(
            conn, actor_user_id, "gestionar_convenio", payload, idempotency_key,
        )
        if previous is not None:
            return previous

        if action == "crear":
            start = normalized["vigente_desde"]
            end = normalized["vigente_hasta"]
            cap = normalized["cupo_maximo"]
            if not normalized["nombre"] or start is None or end is None or end <= start:
                raise ErrorAdministracion("Datos o intervalo del convenio inválidos.")
            if isinstance(cap, bool) or not isinstance(cap, int) or cap <= 0:
                raise ErrorAdministracion("El cupo debe ser un entero positivo.")
            if normalized["condiciones"] is None:
                raise ErrorAdministracion("Las condiciones del convenio son obligatorias.")
            company = conn.execute(
                "SELECT estado FROM empresas WHERE id=?", (empresa_id,),
            ).fetchone()
            if company is None or company["estado"] != "activa":
                raise ErrorAdministracion("La empresa no existe o no está activa.")
            overlap = conn.execute(
                """SELECT 1 FROM convenios WHERE empresa_id=? AND estado!='cancelado'
                   AND vigente_desde<? AND vigente_hasta>? LIMIT 1""",
                (empresa_id, end, start),
            ).fetchone()
            if overlap:
                raise ErrorAdministracion("El período se solapa con otro convenio no cancelado.")
            cursor = conn.execute(
                """INSERT INTO convenios
                   (empresa_id,nombre,vigente_desde,vigente_hasta,estado,cupo_maximo,condiciones,creado_en,actualizado_en)
                   VALUES(?,?,?,?, 'borrador',?,?,?,?)""",
                (empresa_id, normalized["nombre"], start, end, cap,
                 normalized["condiciones"], now, now),
            )
            result = {
                "id": cursor.lastrowid, "empresa_id": empresa_id,
                "nombre": normalized["nombre"], "estado": "borrador",
                "vigente_desde": start, "vigente_hasta": end, "cupo_maximo": cap,
            }
            return _record(
                conn, actor_user_id, "gestionar_convenio", payload, key, digest,
                result, "convenio", cursor.lastrowid, "convenio_creado", now,
                new_state="borrador",
            )

        row = conn.execute("SELECT * FROM convenios WHERE id=?", (convenio_id,)).fetchone()
        if row is None:
            raise ErrorAdministracion("El convenio no existe.")
        old_state = row["estado"]

        if action == "actualizar":
            if old_state == "cancelado":
                raise ErrorAdministracion("Un convenio cancelado es de solo lectura.")
            start = normalized["vigente_desde"] or row["vigente_desde"]
            end = normalized["vigente_hasta"] or row["vigente_hasta"]
            name = normalized["nombre"] if normalized["nombre"] is not None else row["nombre"]
            cap = normalized["cupo_maximo"] if normalized["cupo_maximo"] is not None else row["cupo_maximo"]
            conditions = normalized["condiciones"] if normalized["condiciones"] is not None else row["condiciones"]
            if end <= start:
                raise ErrorAdministracion("Intervalo del convenio inválido.")
            if isinstance(cap, bool) or not isinstance(cap, int) or cap <= 0:
                raise ErrorAdministracion("El cupo debe ser un entero positivo.")
            if (start, end, name, cap, conditions) == (
                row["vigente_desde"], row["vigente_hasta"], row["nombre"],
                row["cupo_maximo"], row["condiciones"],
            ):
                raise ErrorAdministracion("No hay cambios para aplicar.")
            overlap = conn.execute(
                """SELECT 1 FROM convenios WHERE empresa_id=? AND id<>? AND estado!='cancelado'
                   AND vigente_desde<? AND vigente_hasta>? LIMIT 1""",
                (row["empresa_id"], convenio_id, end, start),
            ).fetchone()
            if overlap:
                raise ErrorAdministracion("El nuevo período se solapa con otro convenio no cancelado.")
            outside = conn.execute(
                """SELECT 1 FROM solicitudes_reserva WHERE convenio_id=? AND estado='confirmed'
                   AND (inicio<? OR termino>?) LIMIT 1""",
                (convenio_id, start, end),
            ).fetchone()
            if outside:
                raise ErrorAdministracion("El nuevo intervalo excluiría una reserva confirmada.")
            if cap < _peak_concurrency(conn, convenio_id):
                raise ErrorAdministracion("El cupo no puede ser menor a la concurrencia confirmada.")
            conn.execute(
                """UPDATE convenios SET nombre=?,vigente_desde=?,vigente_hasta=?,cupo_maximo=?,
                   condiciones=?,actualizado_en=? WHERE id=?""",
                (name, start, end, cap, conditions, now, convenio_id),
            )
            result = {
                "id": convenio_id, "empresa_id": row["empresa_id"], "nombre": name,
                "estado": old_state, "vigente_desde": start, "vigente_hasta": end,
                "cupo_maximo": cap,
            }
            return _record(
                conn, actor_user_id, "gestionar_convenio", payload, key, digest,
                result, "convenio", convenio_id, "convenio_actualizado", now,
                old_state=old_state, new_state=old_state,
            )

        transitions = {
            "activar": ({"borrador"}, "vigente"),
            "suspender": ({"vigente"}, "suspendido"),
            "reactivar": ({"suspendido"}, "vigente"),
            "cancelar": ({"borrador", "vigente", "suspendido"}, "cancelado"),
        }
        if action not in transitions:
            raise ErrorAdministracion("Acción de convenio no reconocida.")
        allowed, new_state = transitions[action]
        if old_state not in allowed:
            raise ErrorAdministracion("Transición de estado inválida.")
        if action in ("activar", "reactivar"):
            company = conn.execute(
                "SELECT estado FROM empresas WHERE id=?", (row["empresa_id"],),
            ).fetchone()
            if company is None or company["estado"] != "activa":
                raise ErrorAdministracion("La empresa no está activa.")
            if not row["vigente_desde"] <= now < row["vigente_hasta"]:
                raise ErrorAdministracion("El convenio está fuera de su período de vigencia.")
        conn.execute(
            "UPDATE convenios SET estado=?,actualizado_en=? WHERE id=?",
            (new_state, now, convenio_id),
        )
        result = {
            "id": convenio_id, "empresa_id": row["empresa_id"],
            "estado_anterior": old_state, "estado": new_state,
        }
        return _record(
            conn, actor_user_id, "gestionar_convenio", payload, key, digest,
            result, "convenio", convenio_id, f"convenio_{action}", now,
            old_state=old_state, new_state=new_state,
        )


def registrar_confirmacion_empresa(actor_user_id, autorizacion_id, resultado,
                                   referencia_externa, valido_desde, valido_hasta=None,
                                   *, path=DEFAULT_DB, ahora=None, idempotency_key):
    external_ref = _texto(referencia_externa, "Referencia externa", max_len=200)
    start = _fecha(valido_desde, "Válido desde")
    end = _fecha(valido_hasta, "Válido hasta") if valido_hasta is not None else None
    if resultado not in ("active", "rejected") or (end is not None and end <= start):
        raise ErrorAdministracion("La confirmación externa es inválida.")
    payload = {
        "autorizacion_id": autorizacion_id, "resultado": resultado,
        "referencia_externa": external_ref, "valido_desde": start,
        "valido_hasta": end,
    }
    now = _ahora(ahora)
    with conexion(path, escritura=True) as conn:
        _admin(conn, actor_user_id)
        key, digest, previous = _check_idempotency(
            conn, actor_user_id, "registrar_confirmacion_empresa", payload,
            idempotency_key,
        )
        if previous is not None:
            return previous
        row = conn.execute(
            "SELECT estado FROM autorizaciones_empresa WHERE id=?", (autorizacion_id,),
        ).fetchone()
        if row is None or row["estado"] != "pending":
            raise ErrorAdministracion("La autorización no existe o ya fue procesada.")
        conn.execute(
            """UPDATE autorizaciones_empresa SET estado=?,referencia_externa=?,registrado_por=?,
               valido_desde=?,valido_hasta=?,actualizado_en=? WHERE id=?""",
            (resultado, external_ref, actor_user_id, start, end, now, autorizacion_id),
        )
        result = {"id": autorizacion_id, "estado": resultado}
        return _record(
            conn, actor_user_id, "registrar_confirmacion_empresa", payload, key,
            digest, result, "autorizacion_empresa", autorizacion_id,
            "autorizacion_confirmada", now, old_state="pending", new_state=resultado,
        )


def _list_admin(actor_user_id, path, query, params=()):
    with conexion(path) as conn:
        _admin(conn, actor_user_id)
        return [dict(row) for row in conn.execute(query, params)]


def listar_empresas(actor_user_id, *, path=DEFAULT_DB):
    return _list_admin(
        actor_user_id, path,
        "SELECT id,nombre,estado,creado_en FROM empresas ORDER BY nombre,id",
    )


def listar_convenios(actor_user_id, *, path=DEFAULT_DB):
    return _list_admin(
        actor_user_id, path,
        """SELECT c.*,e.nombre AS empresa_nombre FROM convenios c
           JOIN empresas e ON e.id=c.empresa_id ORDER BY c.id""",
    )


def listar_autorizaciones_pendientes(actor_user_id, *, path=DEFAULT_DB):
    return _list_admin(
        actor_user_id, path,
        """SELECT a.id,a.convenio_id,a.conductor_id,a.vehiculo_id,a.estado,
                  a.valido_desde,a.valido_hasta,c.nombre AS convenio_nombre,
                  e.nombre AS empresa_nombre,d.nombre AS conductor,v.patente
           FROM autorizaciones_empresa a
           JOIN convenios c ON c.id=a.convenio_id
           JOIN empresas e ON e.id=c.empresa_id
           JOIN conductores d ON d.id=a.conductor_id
           JOIN vehiculos v ON v.id=a.vehiculo_id
           WHERE a.estado='pending' ORDER BY a.id""",
    )


def listar_solicitudes_reserva(actor_user_id, *, path=DEFAULT_DB):
    return _list_admin(
        actor_user_id, path,
        """SELECT s.*,c.nombre AS convenio_nombre,e.nombre AS empresa_nombre,
                  d.nombre AS conductor,v.patente,r.id AS reserva_id,
                  r.estacionamiento_id,r.estado AS reserva_estado
           FROM solicitudes_reserva s
           JOIN convenios c ON c.id=s.convenio_id
           JOIN empresas e ON e.id=c.empresa_id
           JOIN conductores d ON d.id=s.conductor_id
           JOIN vehiculos v ON v.id=s.vehiculo_id
           LEFT JOIN reservas r ON r.solicitud_id=s.id
           ORDER BY s.creada_en,s.id""",
    )
