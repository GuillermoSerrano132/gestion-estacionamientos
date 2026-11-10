"""Interfaz Streamlit para la administración B2B y control de acceso."""

from datetime import date, datetime, time, timedelta
import json
import uuid

import streamlit as st


def _clave(*parts):
    signature = json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str)
    keys = st.session_state.setdefault("admin_idempotencia", {})
    return keys.setdefault(signature, uuid.uuid4().hex), signature


def _execute(operation, signature, message):
    try:
        result = operation()
    except (ValueError, PermissionError) as exc:
        st.error(str(exc))
        return None
    except Exception:
        st.error("No se pudo completar la operación. Revisa los datos e inténtalo de nuevo.")
        return None
    st.session_state["admin_idempotencia"].pop(signature, None)
    st.session_state["admin_mensaje"] = message(result) if callable(message) else message
    st.session_state["admin_resultado"] = result
    st.rerun()


def mostrar_administrador(usuario, path):
    from src.administrador_particular import (
        asignar_reserva_particular,
        listar_solicitudes_particulares_admin,
        validar_acceso_particular,
    )
    from src.administrador_convenios import (
        crear_empresa,
        gestionar_convenio,
        listar_autorizaciones_pendientes,
        listar_convenios,
        listar_empresas,
        listar_solicitudes_reserva,
        registrar_confirmacion_empresa,
    )
    from src.administrador_reservas import (
        asignar_reserva,
        listar_estacionamientos_corporativos,
        reasignar_reserva,
        validar_acceso,
    )

    actor = usuario["id"]
    if message := st.session_state.pop("admin_mensaje", None):
        st.success(message)
    if result := st.session_state.pop("admin_resultado", None):
        st.caption(f"Resultado: {result}")

    agreements_tab, authorizations_tab, requests_tab = st.tabs([
        "Empresas y convenios", "Autorizaciones externas", "Asignaciones y acceso",
    ])

    with agreements_tab:
        companies = listar_empresas(actor, path=path)
        agreements = listar_convenios(actor, path=path)
        left, right = st.columns(2)
        with left:
            st.subheader("Registrar empresa")
            with st.form("admin_crear_empresa"):
                company_name = st.text_input("Nombre de la empresa", max_chars=150)
                create_company = st.form_submit_button("Crear empresa", type="primary")
            if create_company:
                key, signature = _clave("crear_empresa", company_name.strip())
                _execute(
                    lambda: crear_empresa(
                        actor, company_name, path=path, idempotency_key=key,
                    ),
                    signature, "Empresa creada.",
                )

            if companies:
                st.dataframe([
                    {"ID": row["id"], "Empresa": row["nombre"], "Estado": row["estado"]}
                    for row in companies
                ], hide_index=True, width="stretch")
            else:
                st.caption("No hay empresas registradas.")

        with right:
            st.subheader("Crear convenio en borrador")
            if not companies:
                st.info("Registra una empresa antes de crear un convenio.")
            else:
                company_by_id = {row["id"]: row for row in companies if row["estado"] == "activa"}
                if not company_by_id:
                    st.info("No hay empresas activas para contratar.")
                else:
                    with st.form("admin_crear_convenio"):
                        company_id = st.selectbox(
                            "Empresa", list(company_by_id),
                            format_func=lambda ident: company_by_id[ident]["nombre"],
                            key="admin_convenio_empresa",
                        )
                        agreement_name = st.text_input("Nombre del convenio", max_chars=150)
                        start_date = st.date_input(
                            "Vigente desde", value=date.today(), key="admin_convenio_desde",
                        )
                        end_date = st.date_input(
                            "Vigente hasta", value=date.today() + timedelta(days=365),
                            key="admin_convenio_hasta",
                        )
                        capacity = st.number_input(
                            "Cupo máximo del convenio", min_value=1, step=1, value=10,
                            key="admin_convenio_cupo",
                        )
                        terms = st.text_area("Condiciones acordadas", max_chars=2000)
                        create_agreement = st.form_submit_button("Crear borrador")
                    if create_agreement:
                        start = datetime.combine(start_date, time.min).isoformat(timespec="seconds")
                        end = datetime.combine(end_date, time.min).isoformat(timespec="seconds")
                        key, signature = _clave(
                            "crear_convenio", company_id, agreement_name.strip(), start,
                            end, int(capacity), terms,
                        )
                        _execute(
                            lambda: gestionar_convenio(
                                actor, "crear", empresa_id=company_id,
                                nombre=agreement_name, vigente_desde=start,
                                vigente_hasta=end, cupo_maximo=int(capacity),
                                condiciones=terms, path=path, idempotency_key=key,
                            ),
                            signature, "Convenio creado en borrador.",
                        )

        st.subheader("Convenios y estado")
        if agreements:
            st.dataframe([
                {"ID": row["id"], "Empresa": row.get("empresa_nombre", row.get("empresa", "")),
                 "Convenio": row["nombre"], "Estado": row["estado"],
                 "Desde": row["vigente_desde"], "Hasta": row["vigente_hasta"],
                 "Cupo": row["cupo_maximo"]}
                for row in agreements
            ], hide_index=True, width="stretch")
            by_id = {row["id"]: row for row in agreements}
            selected_id = st.selectbox(
                "Gestionar convenio", list(by_id),
                format_func=lambda ident: f"#{ident} · {by_id[ident].get('empresa_nombre', '')} · {by_id[ident]['nombre']} · {by_id[ident]['estado']}",
                key="admin_convenio_gestion_id",
            )
            selected = by_id[selected_id]
            transitions = {
                "borrador": [("activar", "Activar")],
                "vigente": [("suspender", "Suspender"), ("cancelar", "Cancelar")],
                "suspendido": [("reactivar", "Reactivar"), ("cancelar", "Cancelar")],
                "cancelado": [],
            }.get(selected["estado"], [])
            if transitions:
                action = st.selectbox(
                    "Operación", [value[0] for value in transitions],
                    format_func=lambda code: next(label for key, label in transitions if key == code),
                    key=f"admin_convenio_accion_{selected_id}",
                )
                if st.button("Aplicar cambio de estado", key=f"admin_convenio_aplicar_{selected_id}"):
                    key, signature = _clave("gestionar_convenio", action, selected_id)
                    _execute(
                        lambda: gestionar_convenio(
                            actor, action, convenio_id=selected_id, path=path,
                            idempotency_key=key,
                        ),
                        signature, "Estado del convenio actualizado.",
                    )
            else:
                st.caption("El convenio cancelado es de solo lectura.")
        else:
            st.caption("No hay convenios registrados.")

    with authorizations_tab:
        pending_auth = listar_autorizaciones_pendientes(actor, path=path)
        st.subheader("Solicitudes de autorización pendientes")
        if not pending_auth:
            st.info("No hay autorizaciones pendientes.")
        else:
            st.dataframe([
                {"ID": row["id"], "Empresa": row.get("empresa_nombre", ""),
                 "Convenio": row.get("convenio_nombre", ""),
                 "Conductor ID": row["conductor_id"], "Vehículo ID": row["vehiculo_id"],
                 "Estado": row["estado"]}
                for row in pending_auth
            ], hide_index=True, width="stretch")
            auth_by_id = {row["id"]: row for row in pending_auth}
            with st.form("admin_confirmar_autorizacion"):
                auth_id = st.selectbox(
                    "Autorización", list(auth_by_id),
                    format_func=lambda ident: f"#{ident} · {auth_by_id[ident].get('empresa_nombre', '')} · conductor {auth_by_id[ident]['conductor_id']}",
                )
                result_state = st.radio(
                    "Resultado de verificación externa", ["active", "rejected"],
                    format_func=lambda value: "Confirmada por empresa" if value == "active" else "Rechazada por empresa",
                    horizontal=True,
                )
                external_reference = st.text_input("Referencia externa verificable", max_chars=200)
                valid_from_date = st.date_input("Válida desde", value=date.today())
                valid_from_time = st.time_input("Hora de inicio", value=datetime.now().time().replace(second=0, microsecond=0))
                has_end = st.checkbox("Definir vencimiento de autorización")
                if has_end:
                    valid_to_date = st.date_input("Válida hasta", value=date.today() + timedelta(days=365))
                    valid_to_time = st.time_input("Hora de término", value=time(23, 30))
                else:
                    valid_to_date = None
                    valid_to_time = None
                confirm_auth = st.form_submit_button("Registrar respuesta externa")
            if confirm_auth:
                start = datetime.combine(valid_from_date, valid_from_time).isoformat(timespec="seconds")
                end = (
                    datetime.combine(valid_to_date, valid_to_time).isoformat(timespec="seconds")
                    if valid_to_date is not None else None
                )
                key, signature = _clave(
                    "registrar_confirmacion_empresa", auth_id, result_state,
                    external_reference.strip(), start, end,
                )
                _execute(
                    lambda: registrar_confirmacion_empresa(
                        actor, auth_id, result_state, external_reference,
                        start, end, path=path, idempotency_key=key,
                    ),
                    signature, "Respuesta externa registrada.",
                )

    with requests_tab:
        requests = listar_solicitudes_reserva(actor, path=path)
        st.subheader("Solicitudes corporativas")
        if requests:
            st.dataframe([
                {"ID": row["id"], "Empresa": row.get("empresa_nombre", ""),
                 "Convenio": row.get("convenio_nombre", ""),
                 "Cliente": row["cliente_usuario_id"], "Conductor": row["conductor_id"],
                 "Vehículo": row["vehiculo_id"], "Inicio": row["inicio"],
                 "Término": row["termino"], "Estado": row["estado"],
                 "Reserva": row.get("reserva_id"), "Estacionamiento": row.get("estacionamiento_id")}
                for row in requests
            ], hide_index=True, width="stretch")
        else:
            st.info("No hay solicitudes corporativas.")

        pending = [row for row in requests if row["estado"] == "pending_assignment"]
        if pending:
            by_request = {row["id"]: row for row in pending}
            with st.form("admin_asignar_reserva"):
                request_id = st.selectbox(
                    "Solicitud pendiente de asignación", list(by_request),
                    format_func=lambda ident, rows=by_request: f"#{ident} · {rows[ident].get('empresa_nombre', '')} · {rows[ident]['inicio']}",
                )
                assign = st.form_submit_button("Buscar espacio y asignar", type="primary")
            if assign:
                key, signature = _clave("asignar_reserva", request_id)
                _execute(
                    lambda: asignar_reserva(
                        actor, request_id, path=path, idempotency_key=key,
                    ),
                    signature,
                    lambda result: (
                        "Sin espacio elegible; la solicitud sigue pendiente."
                        if result.get("status") == "no_space"
                        else "Solicitud asignada."
                    ),
                )

        confirmed = [
            row for row in requests
            if row.get("reserva_id") is not None and row.get("estado") == "confirmed"
        ]
        if confirmed:
            st.subheader("Reasignación manual por contingencia")
            destination_rows = listar_estacionamientos_corporativos(actor, path=path)
            destination_by_id = {
                row["estacionamiento_id"]: row for row in destination_rows
            }
            if not destination_by_id:
                st.info("No hay estacionamientos con participación corporativa activa.")
            else:
                reservation_by_id = {row["reserva_id"]: row for row in confirmed}
                with st.form("admin_reasignar_reserva"):
                    reassignment_id = st.selectbox(
                        "Reserva a reasignar", list(reservation_by_id),
                        format_func=lambda ident: (
                            f"#{ident} · {reservation_by_id[ident].get('estacionamiento_id', '')} · "
                            f"{reservation_by_id[ident]['inicio']}"
                        ),
                    )
                    destination_id = st.selectbox(
                        "Nuevo estacionamiento", list(destination_by_id),
                        format_func=lambda ident: ident,
                    )
                    reassignment_reason = st.text_area(
                        "Motivo de reasignación", max_chars=500,
                    )
                    reassign = st.form_submit_button("Reasignar reserva")
                if reassign:
                    reason = reassignment_reason.strip()
                    key, signature = _clave(
                        "reasignar_reserva", reassignment_id, destination_id, reason,
                    )
                    _execute(
                        lambda: reasignar_reserva(
                            actor, reassignment_id, destination_id, reason,
                            path=path, idempotency_key=key,
                        ),
                        signature,
                        lambda result: f"Reserva reasignada a {result['estacionamiento_id']}.",
                    )

            st.subheader("Validación de ingreso")
            by_reservation = {row["reserva_id"]: row for row in confirmed}
            with st.form("admin_validar_acceso"):
                reservation_id = st.selectbox(
                    "Reserva", list(by_reservation),
                    format_func=lambda ident, rows=by_reservation: f"#{ident} · {rows[ident].get('estacionamiento_id', '')} · {rows[ident]['inicio']}",
                )
                row = by_reservation[reservation_id]
                driver_id = st.number_input(
                    "ID del conductor presentado", min_value=1,
                    value=int(row["conductor_id"]), step=1,
                )
                plate = st.text_input("Patente presentada", max_chars=20)
                validate_access = st.form_submit_button("Validar ingreso")
            if validate_access:
                normalized_plate = "".join(plate.split()).upper()
                key, signature = _clave(
                    "validar_acceso", reservation_id, int(driver_id), normalized_plate,
                )
                _execute(
                    lambda: validar_acceso(
                        actor, reservation_id, int(driver_id), plate,
                        path=path, idempotency_key=key,
                    ),
                    signature,
                    lambda result: (
                        "Ingreso autorizado."
                        if result.get("resultado") == "allowed"
                        else "Ingreso denegado; motivo registrado."
                    ),
                )
        else:
            st.caption("No hay reservas confirmadas para validar en este momento.")

        st.divider()
        st.subheader("Solicitudes particulares (B2C)")
        particular_requests = listar_solicitudes_particulares_admin(actor, path=path)
        if particular_requests:
            st.dataframe([
                {"Cliente": row["cliente_nombre"], "Vehículo": row["patente"],
                 "Inicio": row["inicio"], "Término": row["termino"],
                 "Estado": row["estado"],
                 "Estacionamiento": row["estacionamiento_id"] or "Por asignar"}
                for row in particular_requests
            ], hide_index=True, width="stretch")
        else:
            st.info("No hay solicitudes particulares pendientes.")

        particular_pending = [
            row for row in particular_requests if row["estado"] == "pending_assignment"
        ]
        if particular_pending:
            by_request = {row["id"]: row for row in particular_pending}
            with st.form("admin_asignar_particular"):
                particular_id = st.selectbox(
                    "Solicitud particular pendiente", list(by_request),
                    format_func=lambda ident: (
                        f"{by_request[ident]['cliente_nombre']} · "
                        f"{by_request[ident]['patente']} · {by_request[ident]['inicio']}"
                    ),
                )
                assign_particular = st.form_submit_button(
                    "Buscar espacio y asignar reserva particular", type="primary",
                )
            if assign_particular:
                key, signature = _clave("asignar_reserva_particular", particular_id)
                _execute(
                    lambda: asignar_reserva_particular(
                        actor, particular_id, path=path, idempotency_key=key,
                    ),
                    signature,
                    lambda result: (
                        "Sin espacio elegible; la solicitud sigue pendiente."
                        if result.get("status") == "no_space"
                        else f"Reserva particular asignada a {result['estacionamiento_id']}."
                    ),
                )

        particular_confirmed = [
            row for row in particular_requests
            if row["reserva_id"] is not None and row["reserva_estado"] == "vigente"
        ]
        if particular_confirmed:
            by_reservation = {row["reserva_id"]: row for row in particular_confirmed}
            with st.form("admin_validar_acceso_particular"):
                reservation_id = st.selectbox(
                    "Reserva particular para validar", list(by_reservation),
                    format_func=lambda ident: (
                        f"{by_reservation[ident]['cliente_nombre']} · "
                        f"{by_reservation[ident]['patente']} · "
                        f"{by_reservation[ident]['inicio']}"
                    ),
                )
                plate = st.text_input("Patente presentada (particular)", max_chars=20)
                validate_particular = st.form_submit_button("Validar ingreso particular")
            if validate_particular:
                normalized_plate = "".join(plate.split()).upper()
                key, signature = _clave(
                    "validar_acceso_particular", reservation_id, normalized_plate,
                )
                _execute(
                    lambda: validar_acceso_particular(
                        actor, reservation_id, plate, path=path,
                        idempotency_key=key,
                    ),
                    signature,
                    lambda result: (
                        "Ingreso particular autorizado."
                        if result.get("resultado") == "allowed"
                        else "Ingreso particular denegado; motivo registrado."
                    ),
                )
