"""Panel administrativo por tareas sobre los servicios de negocio existentes."""
from datetime import date, datetime, time, timedelta
import json
import uuid

import streamlit as st

from src.database import conexion
from src.dashboard_analitico import mostrar_analitica
from src.ui_comun import (actualizar, aviso, encabezado, estado_texto, filtrar_estado,
                          formulario, metricas, navegacion_lateral, paso, tabla, tarjeta,
                          texto_plano, vacio)

PAGINAS = ("Resumen", "Solicitudes particulares", "Asignaciones", "Validar acceso",
           "Historial", "Solicitudes corporativas · B2B", "Empresas y convenios · B2B",
           "Autorizaciones · B2B", "Analítica")
ICONOS = dict(zip(PAGINAS, ('dashboard', 'inbox', 'assignment', 'how_to_reg', 'history',
                            'business_center', 'domain', 'verified_user', 'analytics'), strict=True))
DESCRIPCIONES = dict(zip(PAGINAS, (
    'Prioriza las solicitudes pendientes y revisa las tareas que requieren intervención.',
    'Revisa las solicitudes sin convenio empresarial.',
    'Asigna espacios elegibles y resuelve contingencias de reservas corporativas.',
    'Verifica el ingreso manualmente. No sustituye la autorización empresarial.',
    'Consulta hasta los 200 eventos de operación más recientes.',
    'Revisa las solicitudes vinculadas a convenios de empresa.',
    'Define empresas, vigencias, cupos y condiciones de los convenios.',
    'Registra las respuestas verificadas fuera de la aplicación.',
    'Consulta la operación y las estimaciones de todos los estacionamientos.',
), strict=True))


def _clave(*parts):
    signature = json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str)
    keys = st.session_state.setdefault("admin_idempotencia", {})
    return keys.setdefault(signature, uuid.uuid4().hex), signature


def _execute(operation, signature, message, *, reset_assignment=False, reset_reassignment=False):
    try:
        result = operation()
    except (ValueError, PermissionError) as exc:
        aviso('error', texto_plano(exc))
        return None
    except Exception:
        st.error("No se pudo completar la operación. Revisa la selección y vuelve a intentar.")
        return None
    st.session_state["admin_idempotencia"].pop(signature, None)
    if reset_assignment:
        st.session_state["admin_assign_step"] = 1
        for key in ("admin_assign_request", "admin_assign_eligible", "admin_assign_selection", "admin_assign_destination"):
            st.session_state.pop(key, None)
    if reset_reassignment:
        st.session_state["admin_reassign_step"] = 1
        for key in ("admin_reassign_selected", "admin_reassign_destination_value", "admin_reassign_reason_value"):
            st.session_state.pop(key, None)
    nivel = ('warning' if result and (result.get('status') == 'no_space' or result.get('resultado') == 'denied')
             else 'success')
    st.session_state["admin_mensaje"] = (nivel, message(result) if callable(message) else message)
    st.rerun()


def _friendly_date(value):
    try:
        return datetime.fromisoformat(value).strftime("%d/%m/%Y · %H:%M")
    except (TypeError, ValueError):
        return value or "—"


def _detalle_evento(value):
    try:
        payload = json.loads(value or "{}")
    except (TypeError, ValueError):
        return "Operación registrada"
    labels = (("estacionamiento_origen", "Origen"), ("estacionamiento_id", "Destino"),
              ("status", "Resultado"), ("motivo", "Motivo"), ("resultado", "Resultado"))
    details = [f"{label}: {payload[key]}" for key, label in labels if payload.get(key) not in (None, "")]
    return " · ".join(details) if details else "Operación registrada"


def _go_to_page(page):
    st.session_state["admin_nav"] = page


def _candidatos(actor, path, row, modalidad):
    """Consulta disponibilidad completa para presentar opciones antes de asignar."""
    from src.administrador_reservas import listar_estacionamientos_corporativos
    start = datetime.fromisoformat(row["inicio"])
    end = datetime.fromisoformat(row["termino"])
    blocks = []
    current = start
    while current < end:
        blocks.append(current.isoformat(timespec="seconds"))
        current += timedelta(minutes=30)
    if modalidad == "B2B":
        candidate_rows = listar_estacionamientos_corporativos(actor, path=path)
        ids = [item["estacionamiento_id"] for item in candidate_rows]
    else:
        with conexion(path) as conn:
            ids = [item[0] for item in conn.execute("SELECT identificador FROM estacionamientos ORDER BY identificador")]
    eligible = []
    with conexion(path) as conn:
        for ident in ids:
            conflict = conn.execute(
                "SELECT 1 FROM reservas WHERE estacionamiento_id=? AND estado='vigente' AND inicio<? AND termino>? LIMIT 1",
                (ident, end.isoformat(timespec="seconds"), start.isoformat(timespec="seconds")),
            ).fetchone()
            available = {r[0] for r in conn.execute(
                "SELECT inicio FROM disponibilidad WHERE estacionamiento_id=? AND disponible=1 AND inicio>=? AND inicio<?",
                (ident, start.isoformat(timespec="seconds"), end.isoformat(timespec="seconds")),
            )}
            if conflict is None and all(block in available for block in blocks):
                eligible.append(ident)
    from src.equidad import ordenar_candidatos
    with conexion(path) as conn:
        owner_candidates = [dict(row) for row in conn.execute(
            "SELECT identificador AS estacionamiento_id,propietario_id FROM estacionamientos WHERE identificador IN (%s)" % (",".join("?" for _ in eligible) or "NULL"), eligible,
        )]
        ranked = ordenar_candidatos(conn, owner_candidates, datetime.now().replace(microsecond=0))
    return [row["estacionamiento_id"] for row in ranked]


def mostrar_administrador(usuario, path):
    from src.administrador_particular import asignar_reserva_particular, listar_solicitudes_particulares_admin, validar_acceso_particular
    from src.administrador_convenios import (crear_empresa, gestionar_convenio, listar_autorizaciones_pendientes,
        listar_convenios, listar_empresas, listar_solicitudes_reserva, registrar_confirmacion_empresa)
    from src.administrador_reservas import asignar_reserva, listar_estacionamientos_corporativos, reasignar_reserva, validar_acceso

    actor = usuario["id"]
    page = navegacion_lateral(PAGINAS, ICONOS, key='admin_nav')
    encabezado(page, DESCRIPCIONES[page])
    if page == 'Analítica':
        mostrar_analitica(usuario, path)
        return
    if message := st.session_state.pop("admin_mensaje", None):
        aviso(message[0], texto_plano(message[1]))
    actualizar('admin_actualizar')

    b2b = listar_solicitudes_reserva(actor, path=path)
    b2c = listar_solicitudes_particulares_admin(actor, path=path)
    with conexion(path) as conn:
        customer_names = {row["id"]: row["nombre"] for row in conn.execute("SELECT id,nombre FROM usuarios WHERE rol='cliente'")}
    for row in b2b:
        row["cliente_nombre"] = customer_names.get(row["cliente_usuario_id"], "Cliente")
    auths = listar_autorizaciones_pendientes(actor, path=path)
    agreements = listar_convenios(actor, path=path)
    pending_b2b = [row for row in b2b if row["estado"] == "pending_assignment"]
    pending_b2c = [row for row in b2c if row["estado"] == "pending_assignment"]
    active_reservations = [row for row in b2b if row.get("reserva_id") and row.get("estado") == "confirmed"]
    if page == "Resumen":
        today = date.today().isoformat()
        current_agreements = [row for row in agreements if row["estado"] == "vigente" and row["vigente_desde"][:10] <= today < row["vigente_hasta"][:10]]
        intervention_count = sum(not _candidatos(actor, path, row, kind) for kind, rows in (("B2B", pending_b2b), ("B2C", pending_b2c)) for row in rows)
        tareas = st.grid(columns=2, min_column_width=310)
        with tareas.cell(), st.container(key='tarea_operativa'):
            st.header('Bandeja de trabajo', anchor=False)
            total = len(pending_b2c) + len(pending_b2b)
            st.write(f'Hay {total} {"solicitud pendiente" if total == 1 else "solicitudes pendientes"} de asignación.'
                     if total else 'No hay solicitudes por asignar. Las nuevas solicitudes aparecerán en la bandeja.')
            with st.container(horizontal=True):
                st.button('Revisar solicitudes', type='primary', icon=':material/inbox:', on_click=_go_to_page, args=('Solicitudes particulares',))
                st.button('Gestionar asignaciones', icon=':material/assignment:', on_click=_go_to_page, args=('Asignaciones',))
        with tareas.cell(), st.container(key='tarea_secundaria'):
            st.header('Control de acceso', anchor=False)
            st.write('Verifica un ingreso o registra la respuesta externa de una empresa.')
            with st.container(horizontal=True):
                st.button('Verificar ingreso', icon=':material/how_to_reg:', on_click=_go_to_page, args=('Validar acceso',))
                st.button('Revisar autorizaciones', icon=':material/verified_user:', on_click=_go_to_page, args=('Autorizaciones · B2B',))
        metricas((('Solicitudes B2C pendientes', len(pending_b2c), 'inbox'),
                  ('Solicitudes B2B pendientes', len(pending_b2b), 'inbox'),
                  ('Autorizaciones pendientes', len(auths), 'shield'),
                  ('Convenios vigentes', len(current_agreements), 'building'),
                  ('Requieren intervención', intervention_count, 'attention')))
    elif page in ("Solicitudes particulares", "Solicitudes corporativas · B2B"):
        corporativa = page == 'Solicitudes corporativas · B2B'
        filas = []
        for row in b2b if corporativa else b2c:
            fila = {'Cliente': row.get('cliente_nombre', f"Cuenta {row['cliente_usuario_id']}")}
            if corporativa:
                fila['Empresa'] = row.get('empresa_nombre', '')
            fila.update({'Modalidad': 'Convenio B2B' if corporativa else 'Particular B2C',
                         'Vehículo': row.get('patente', ''),
                         'Fecha y horario': f"{_friendly_date(row['inicio'])} → {_friendly_date(row['termino'])}",
                         'Estado': estado_texto(row['estado'])})
            filas.append(fila)
        filas = filtrar_estado(filas, lambda fila: fila['Estado'], key='admin_cola_b2b' if corporativa else 'admin_cola_b2c')
        tabla(filas, vacio_texto='No hay solicitudes para mostrar en esta modalidad.')
        if pending_b2b or pending_b2c:
            st.caption("Las solicitudes pendientes se gestionan en Asignaciones.")
            st.button("Ir a asignaciones", type="primary", on_click=_go_to_page, args=("Asignaciones",))
    elif page == "Asignaciones":
        st.caption("Primero solicitudes particulares. Las corporativas usan el mismo flujo de asignación con sus controles adicionales.")
        st.subheader("Asignar una solicitud")
        pending_items = [("B2C", row) for row in pending_b2c] + [("B2B", row) for row in pending_b2b]
        if not pending_items:
            vacio("No hay solicitudes pendientes de asignación.")
        else:
            step = st.session_state.get("admin_assign_step", 1)
            labels = ("Seleccionar solicitud", "Consultar espacios compatibles", "Confirmar criterio de asignación", "Revisar y ejecutar")
            paso(step, labels)
            request_by_key = {f"{kind}:{row['id']}": (kind, row) for kind, row in pending_items}
            if step == 1:
                selection = st.selectbox("Solicitud pendiente", list(request_by_key), format_func=lambda key: f"{request_by_key[key][1].get('cliente_nombre', 'Cliente')} · {request_by_key[key][1].get('patente', 'Vehículo')} · {request_by_key[key][0]} · {_friendly_date(request_by_key[key][1]['inicio'])}", key="admin_assign_selection")
                if st.button("Continuar", type="primary", key="admin_assign_next1"):
                    st.session_state["admin_assign_request"] = selection
                    st.session_state["admin_assign_step"] = 2
                    st.rerun()
            elif step == 2:
                selection = st.session_state.get("admin_assign_request")
                item = request_by_key.get(selection)
                if item is None:
                    st.warning("La solicitud ya no está pendiente. Reinicia el flujo.")
                    st.session_state["admin_assign_step"] = 1
                else:
                    kind, row = item
                    eligible = _candidatos(actor, path, row, kind)
                    st.write(f"{row.get('cliente_nombre', 'Cliente')} · {row.get('patente', '')} · {_friendly_date(row['inicio'])} → {_friendly_date(row['termino'])}")
                    if eligible:
                        st.success(f"{len(eligible)} estacionamiento(s) con disponibilidad completa: {', '.join(eligible)}")
                        st.info("El servicio asigna automáticamente respetando su política de prioridad. No se permite forzar un destino que altere esa regla.")
                        st.session_state["admin_assign_eligible"] = eligible
                    else:
                        st.warning("No hay espacios compatibles para todo el horario. La solicitud permanecerá pendiente.")
                        st.session_state["admin_assign_eligible"] = []
                    left, right = st.columns(2)
                    if left.button("Volver", key="admin_assign_back2"):
                        st.session_state["admin_assign_step"] = 1
                        st.rerun()
                    if right.button("Revisar asignación", type="primary", disabled=not eligible, key="admin_assign_next2"):
                        st.session_state["admin_assign_step"] = 3
                        st.rerun()
            elif step == 3:
                eligible = st.session_state.get("admin_assign_eligible", [])
                st.selectbox("Destino recomendado por prioridad vigente", [eligible[0]] if eligible else [], key="admin_assign_destination")
                st.write("Alternativas compatibles revisadas: " + (", ".join(eligible) if eligible else "ninguno"))
                left, right = st.columns(2)
                if left.button("Volver", key="admin_assign_back3"):
                    st.session_state["admin_assign_step"] = 2
                    st.rerun()
                if right.button("Revisar y confirmar", type="primary", disabled=not eligible, key="admin_assign_next3"):
                    st.session_state["admin_assign_step"] = 4
                    st.rerun()
            else:
                selection = st.session_state.get("admin_assign_request")
                item = request_by_key.get(selection)
                if item:
                    kind, row = item
                    eligible = st.session_state.get("admin_assign_eligible", [])
                    tarjeta(width=640).text(f"{kind} · {row.get('cliente_nombre', 'Cliente')} · {row.get('patente', '')} · {_friendly_date(row['inicio'])} → {_friendly_date(row['termino'])}")
                    st.info("Al ejecutar, el backend vuelve a validar permisos, disponibilidad y prioridad. La reserva solo se confirma si la operación termina correctamente.")
                    if st.button("Ejecutar asignación", type="primary", key="admin_assign_execute", disabled=not eligible):
                        op_name = "asignar_reserva" if kind == "B2B" else "asignar_reserva_particular"
                        key, signature = _clave(op_name, row["id"])
                        operation = (lambda: asignar_reserva(actor, row["id"], path=path, idempotency_key=key)) if kind == "B2B" else (lambda: asignar_reserva_particular(actor, row["id"], path=path, idempotency_key=key))
                        _execute(operation, signature, lambda result: ("Sin espacio elegible; la solicitud sigue pendiente." if result.get("status") == "no_space" else f"Reserva asignada a {result.get('estacionamiento_id', 'un espacio elegible')}."), reset_assignment=True)
        st.divider()
        st.subheader("Reasignar por contingencia · convenio B2B")
        if active_reservations:
            reservation_by_id = {row["reserva_id"]: row for row in active_reservations}
            step = st.session_state.get("admin_reassign_step", 1)
            paso(step, ('Seleccionar reserva', 'Indicar motivo', 'Elegir alternativa', 'Revisar y confirmar'))
            if step == 1:
                rid = st.selectbox("Reserva", list(reservation_by_id), format_func=lambda value: f"{reservation_by_id[value].get('empresa_nombre','Cliente')} · {reservation_by_id[value].get('patente','')} · {_friendly_date(reservation_by_id[value]['inicio'])}", key="admin_reassign_reservation")
                if st.button("Continuar", key="admin_reassign_next1"):
                    st.session_state["admin_reassign_selected"] = rid
                    st.session_state["admin_reassign_step"] = 2
                    st.rerun()
            elif step == 2:
                row = reservation_by_id.get(st.session_state.get("admin_reassign_selected"))
                if row:
                    st.write(f"Estacionamiento original: {row.get('estacionamiento_id', '—')}")
                    st.text_input("Motivo de contingencia", max_chars=500, key="admin_reassign_reason")
                    if st.button("Consultar alternativas", type="primary", key="admin_reassign_next2"):
                        st.session_state["admin_reassign_reason_value"] = st.session_state.get("admin_reassign_reason", "").strip()
                        st.session_state["admin_reassign_step"] = 3
                        st.rerun()
            elif step == 3:
                row = reservation_by_id.get(st.session_state.get("admin_reassign_selected"))
                destinations = listar_estacionamientos_corporativos(actor, path=path)
                eligible = []
                if row:
                    start = datetime.fromisoformat(row["inicio"])
                    end = datetime.fromisoformat(row["termino"])
                    now = datetime.now()
                    effective = max(start, now.replace(minute=(now.minute // 30) * 30, second=0, microsecond=0))
                    blocks = []
                    block = effective
                    while block < end:
                        blocks.append(block.isoformat(timespec="seconds"))
                        block += timedelta(minutes=30)
                    for dest in destinations:
                        ident = dest["estacionamiento_id"]
                        if ident == row.get("estacionamiento_id"):
                            continue
                        with conexion(path) as conn:
                            space = conn.execute("SELECT tipo FROM estacionamientos WHERE identificador=?", (ident,)).fetchone()
                            source = conn.execute("SELECT tipo FROM estacionamientos WHERE identificador=?", (row.get("estacionamiento_id"),)).fetchone()
                            available = {x[0] for x in conn.execute("SELECT inicio FROM disponibilidad WHERE estacionamiento_id=? AND disponible=1", (ident,))}
                            conflict = conn.execute("SELECT 1 FROM reservas WHERE estacionamiento_id=? AND estado='vigente' AND id<>? AND inicio<? AND termino>? LIMIT 1", (ident, row["reserva_id"], row["termino"], effective.isoformat(timespec="seconds"))).fetchone()
                        if space and source and space[0] == source[0] and blocks and all(b in available for b in blocks) and conflict is None:
                            eligible.append(ident)
                if eligible:
                    st.selectbox("Alternativas compatibles", eligible, key="admin_reassign_destination")
                    st.write(f"Origen: {row.get('estacionamiento_id')} · Destinos compatibles: {', '.join(eligible)}")
                    if st.button("Revisar reasignación", type="primary", key="admin_reassign_next3"):
                        st.session_state["admin_reassign_destination_value"] = st.session_state["admin_reassign_destination"]
                        st.session_state["admin_reassign_step"] = 4
                        st.rerun()
                else:
                    st.warning("No se encontraron alternativas compatibles durante todo el período restante.")
            else:
                row = reservation_by_id.get(st.session_state.get("admin_reassign_selected"))
                destination = st.session_state.get("admin_reassign_destination_value")
                reason = st.session_state.get("admin_reassign_reason_value", "")
                if row and destination:
                    st.warning(f"Se cambiará de {row.get('estacionamiento_id')} a {destination}. Motivo: {reason or 'pendiente de indicar'}")
                    if st.button("Confirmar reasignación", type="primary", key="admin_reassign_execute"):
                        key, signature = _clave("reasignar_reserva", row["reserva_id"], destination, reason)
                        _execute(lambda: reasignar_reserva(actor, row["reserva_id"], destination, reason, path=path, idempotency_key=key), signature, lambda result: f"Reserva reasignada de {result.get('estacionamiento_origen')} a {result.get('estacionamiento_id')}.", reset_reassignment=True)
        else:
            vacio("No hay reservas corporativas confirmadas para reasignar.")
    elif page == "Validar acceso":
        b2b_access = [row for row in b2b if row.get("reserva_id") and row.get("reserva_estado") == "vigente"]
        if b2b_access:
            st.subheader('Acceso por convenio', anchor=False)
            by_access_id = {row["reserva_id"]: row for row in b2b_access}
            with formulario("admin_validar_acceso"):
                reservation_id = st.selectbox("Reserva B2B para validar", list(by_access_id), format_func=lambda ident: f"{by_access_id[ident].get('empresa_nombre','')} · {by_access_id[ident].get('patente','')} · {_friendly_date(by_access_id[ident]['inicio'])}")
                driver_id = st.number_input("ID del conductor presentado", min_value=1, value=int(by_access_id[reservation_id]["conductor_id"]), step=1)
                plate = st.text_input("Patente presentada", max_chars=20)
                validate = st.form_submit_button("Validar ingreso")
            if validate:
                key, signature = _clave("validar_acceso", reservation_id, int(driver_id), plate.strip().upper())
                _execute(lambda: validar_acceso(actor, reservation_id, int(driver_id), plate, path=path, idempotency_key=key), signature, lambda result: "Ingreso autorizado." if result.get("resultado") == "allowed" else "Ingreso denegado; motivo registrado.")
        b2c_access = [row for row in b2c if row.get("reserva_id") and row.get("reserva_estado") == "vigente"]
        if b2c_access:
            st.subheader('Acceso particular', anchor=False)
            by_b2c_reservation = {row["reserva_id"]: row for row in b2c_access}
            with formulario("admin_validar_acceso_particular"):
                reservation_id = st.selectbox("Reserva particular para validar", list(by_b2c_reservation), format_func=lambda ident: f"{by_b2c_reservation[ident]['cliente_nombre']} · {by_b2c_reservation[ident]['patente']} · {_friendly_date(by_b2c_reservation[ident]['inicio'])}")
                plate = st.text_input("Patente presentada (particular)", max_chars=20)
                validate = st.form_submit_button("Validar ingreso particular")
            if validate:
                key, signature = _clave("validar_acceso_particular", reservation_id, plate.strip().upper())
                _execute(lambda: validar_acceso_particular(actor, reservation_id, plate, path=path, idempotency_key=key), signature, lambda result: "Ingreso particular autorizado." if result.get("resultado") == "allowed" else "Ingreso particular denegado; motivo registrado.")
        if not b2b_access and not b2c_access:
            vacio("No hay ingresos pendientes de validar.")
    elif page == "Empresas y convenios · B2B":
        companies = listar_empresas(actor, path=path)
        agreements = listar_convenios(actor, path=path)
        columnas = st.grid(columns=2, min_column_width=300)
        with columnas.cell():
            st.subheader("Registrar empresa")
            with formulario("admin_crear_empresa"):
                name = st.text_input("Nombre de la empresa", max_chars=150)
                create = st.form_submit_button("Crear empresa", type="primary")
            if create:
                key, signature = _clave("crear_empresa", name.strip())
                _execute(lambda: crear_empresa(actor, name, path=path, idempotency_key=key), signature, "Empresa registrada.")
        with columnas.cell():
            st.subheader("Crear convenio")
            active_companies = {row["id"]: row for row in companies if row["estado"] == "activa"}
            if not active_companies:
                st.info("Registra una empresa activa antes de crear el convenio.")
            else:
                with formulario("admin_crear_convenio"):
                    company_id = st.selectbox("Empresa", list(active_companies), format_func=lambda ident: active_companies[ident]["nombre"], key="admin_convenio_empresa")
                    agreement_name = st.text_input("Nombre del convenio", max_chars=150)
                    start_date = st.date_input("Vigente desde", value=date.today(), key="admin_convenio_desde")
                    end_date = st.date_input("Vigente hasta", value=date.today() + timedelta(days=365), key="admin_convenio_hasta")
                    capacity = st.number_input("Cupo máximo del convenio", min_value=1, step=1, value=10, key="admin_convenio_cupo")
                    terms = st.text_area("Condiciones acordadas", max_chars=2000)
                    submit = st.form_submit_button("Crear borrador", type="primary")
                if submit:
                    start = datetime.combine(start_date, time.min).isoformat(timespec="seconds")
                    end = datetime.combine(end_date, time.min).isoformat(timespec="seconds")
                    key, signature = _clave("crear_convenio", company_id, agreement_name.strip(), start, end, int(capacity), terms)
                    _execute(lambda: gestionar_convenio(actor, "crear", empresa_id=company_id, nombre=agreement_name, vigente_desde=start, vigente_hasta=end, cupo_maximo=int(capacity), condiciones=terms, path=path, idempotency_key=key), signature, "Convenio creado en borrador.")
        if companies:
            st.subheader("Empresas")
            tabla([{"Empresa": row["nombre"], "Estado": estado_texto(row["estado"])} for row in companies])
        st.subheader("Convenios")
        if agreements:
            tabla([{"Empresa": row.get("empresa_nombre", ""), "Convenio": row["nombre"], "Estado": estado_texto(row["estado"]), "Desde": _friendly_date(row["vigente_desde"]), "Hasta": _friendly_date(row["vigente_hasta"]), "Cupo": row["cupo_maximo"], "Condiciones": row.get("condiciones", "")} for row in agreements])
            by_id = {row["id"]: row for row in agreements}
            selected_id = st.selectbox("Gestionar convenio", list(by_id), format_func=lambda ident: f"{by_id[ident].get('empresa_nombre','')} · {by_id[ident]['nombre']} · {by_id[ident]['estado']}", key="admin_convenio_gestion_id")
            selected = by_id[selected_id]
            transitions = {"borrador": [("activar", "Activar")], "vigente": [("suspender", "Suspender"), ("cancelar", "Cancelar")], "suspendido": [("reactivar", "Reactivar"), ("cancelar", "Cancelar")], "cancelado": []}.get(selected["estado"], [])
            if transitions:
                action = st.selectbox("Operación", [x[0] for x in transitions], format_func=lambda code: next(label for value, label in transitions if value == code), key=f"admin_convenio_accion_{selected_id}")
                if st.button("Aplicar cambio de estado", key=f"admin_convenio_aplicar_{selected_id}"):
                    key, signature = _clave("gestionar_convenio", action, selected_id)
                    _execute(lambda: gestionar_convenio(actor, action, convenio_id=selected_id, path=path, idempotency_key=key), signature, "Estado del convenio actualizado.")
        else:
            vacio("Aún no hay convenios.")
    elif page == "Autorizaciones · B2B":
        if not auths:
            vacio("No hay autorizaciones pendientes.")
        else:
            auth_by_id = {row["id"]: row for row in auths}
            tabla([{"Empresa": row["empresa_nombre"], "Convenio": row["convenio_nombre"], "Conductor": row["conductor"], "Vehículo": row["patente"], "Estado": "Pendiente"} for row in auths])
            has_end = st.checkbox("Definir vencimiento de autorización", key="admin_auth_has_end")
            with formulario("admin_confirmar_autorizacion"):
                auth_id = st.selectbox("Autorización", list(auth_by_id), format_func=lambda ident: f"{auth_by_id[ident]['empresa_nombre']} · {auth_by_id[ident]['conductor']} · {auth_by_id[ident]['patente']}")
                result_state = st.radio("Resultado de verificación externa", ["active", "rejected"], format_func=lambda value: "Confirmada por empresa" if value == "active" else "Rechazada por empresa", horizontal=True)
                reference = st.text_input("Referencia externa verificable", max_chars=200)
                valid_date = st.date_input("Válida desde", value=date.today())
                valid_time = st.time_input("Hora de inicio", value=datetime.now().time().replace(second=0, microsecond=0))
                valid_to_date = None
                valid_to_time = None
                if has_end:
                    valid_to_date = st.date_input("Válida hasta", value=date.today() + timedelta(days=365))
                    valid_to_time = st.time_input("Hora de término", value=time(23, 30))
                submit = st.form_submit_button("Registrar respuesta externa", type="primary")
            if submit:
                start = datetime.combine(valid_date, valid_time).isoformat(timespec="seconds")
                end = datetime.combine(valid_to_date, valid_to_time).isoformat(timespec="seconds") if valid_to_date is not None and valid_to_time is not None else None
                key, signature = _clave("registrar_confirmacion_empresa", auth_id, result_state, reference.strip(), start, end)
                _execute(lambda: registrar_confirmacion_empresa(actor, auth_id, result_state, reference, start, end, path=path, idempotency_key=key), signature, "Respuesta externa registrada.")
    elif page == "Historial":
        with conexion(path) as conn:
            rows = [dict(row) for row in conn.execute("SELECT entity_type,entity_id,evento,estado_anterior,estado_nuevo,registrado_en,payload FROM eventos_operacion ORDER BY id DESC LIMIT 200")]
        tabla([{"Fecha": _friendly_date(row["registrado_en"]), "Operación": row["evento"].replace("_", " ").capitalize(), "Elemento": row["entity_type"].replace("_", " ").capitalize(), "Estado": f"{row['estado_anterior'] or '—'} → {row['estado_nuevo'] or '—'}", "Detalle": _detalle_evento(row["payload"])} for row in rows],
              vacio_texto='Aún no hay operaciones registradas.')
