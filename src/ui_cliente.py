"""Interfaz Streamlit aislada para las operaciones del cliente B2B."""

from datetime import date, datetime, time, timedelta
import json
import uuid

import streamlit as st

from src.cliente import (
    ErrorCliente,
    actualizar_conductor,
    actualizar_vehiculo,
    cancelar_reserva,
    cancelar_solicitud,
    liberar_reserva,
    listar_autorizaciones,
    listar_conductores,
    listar_convenios_disponibles,
    listar_solicitudes,
    listar_vehiculos,
    registrar_conductor,
    registrar_vehiculo,
    solicitar_autorizacion_empresa,
    solicitar_reserva,
)
from src.ui_cliente_particular import mostrar_cliente_particular


def _clave(nombre, *partes):
    firma = json.dumps([nombre, *partes], ensure_ascii=False, sort_keys=True, default=str)
    claves = st.session_state.setdefault("cliente_idempotencia", {})
    return claves.setdefault(firma, uuid.uuid4().hex), firma


def _confirmada(row):
    return row.get("reserva_id") is not None and row.get("reserva_estado") == "vigente"


def mostrar_cliente(usuario, path):
    actor = usuario["id"]
    st.caption("Módulo de reservas particulares y corporativas")
    st.sidebar.caption("Fechas locales · Solicitar no confirma ni reserva un espacio")
    if message := st.session_state.pop("cliente_mensaje", None):
        st.success(message)
    if info := st.session_state.pop("cliente_info", None):
        st.info(info)

    modalidad = st.radio(
        "¿Qué tipo de reserva necesitas?",
        ["Particular (B2C)", "Corporativa (B2B)"], horizontal=True,
        key="cliente_modalidad_reserva",
    )
    if modalidad == "Particular (B2C)":
        mostrar_cliente_particular(usuario, path)
        return

    assets, authorizations, bookings = st.tabs([
        "Conductores y vehículos", "Autorizaciones de empresa", "Solicitudes y reservas",
    ])

    with assets:
        drivers = listar_conductores(actor, path=path)
        vehicles = listar_vehiculos(actor, path=path)
        left, right = st.columns(2)
        with left:
            st.subheader("Conductores")
            with st.form("cliente_agregar_conductor"):
                driver_name = st.text_input("Nombre del conductor", max_chars=100, key="cliente_nuevo_conductor")
                add_driver = st.form_submit_button("Agregar conductor", type="primary")
            if add_driver:
                try:
                    key, signature = _clave("registrar_conductor", driver_name.strip())
                    registrar_conductor(actor, driver_name, path=path, idempotency_key=key)
                except ErrorCliente as exc:
                    st.error(str(exc))
                else:
                    st.session_state["cliente_idempotencia"].pop(signature, None)
                    st.session_state["cliente_mensaje"] = "Conductor registrado."
                    st.rerun()
            if drivers:
                st.dataframe(drivers, hide_index=True, width="stretch")
                by_driver = {row["id"]: row for row in drivers}
                selected_driver = st.selectbox(
                    "Editar conductor", list(by_driver),
                    format_func=lambda ident: f"{by_driver[ident]['nombre']} · {by_driver[ident]['estado']}",
                    key="cliente_editar_conductor_id",
                )
                current_driver = by_driver[selected_driver]
                with st.form("cliente_editar_conductor"):
                    edited_driver_name = st.text_input(
                        "Nombre", value=current_driver["nombre"], max_chars=100,
                        key=f"cliente_nombre_conductor_{selected_driver}",
                    )
                    driver_active = st.checkbox(
                        "Conductor activo", value=current_driver["estado"] == "activo",
                        key=f"cliente_estado_conductor_{selected_driver}",
                    )
                    save_driver = st.form_submit_button("Guardar conductor")
                if save_driver:
                    state = "activo" if driver_active else "inactivo"
                    try:
                        key, signature = _clave("actualizar_conductor", selected_driver, edited_driver_name.strip(), state)
                        actualizar_conductor(
                            actor, selected_driver, nombre=edited_driver_name, estado=state,
                            path=path, idempotency_key=key,
                        )
                    except ErrorCliente as exc:
                        st.error(str(exc))
                    else:
                        st.session_state["cliente_idempotencia"].pop(signature, None)
                        st.session_state["cliente_mensaje"] = "Conductor actualizado."
                        st.rerun()
            else:
                st.caption("Aún no has registrado conductores.")

        with right:
            st.subheader("Vehículos")
            with st.form("cliente_agregar_vehiculo"):
                plate = st.text_input("Patente", max_chars=20, key="cliente_nuevo_vehiculo")
                add_vehicle = st.form_submit_button("Agregar vehículo", type="primary")
            if add_vehicle:
                try:
                    key, signature = _clave("registrar_vehiculo", plate)
                    registrar_vehiculo(actor, plate, path=path, idempotency_key=key)
                except ErrorCliente as exc:
                    st.error(str(exc))
                else:
                    st.session_state["cliente_idempotencia"].pop(signature, None)
                    st.session_state["cliente_mensaje"] = "Vehículo registrado."
                    st.rerun()
            if vehicles:
                st.dataframe(vehicles, hide_index=True, width="stretch")
                by_vehicle = {row["id"]: row for row in vehicles}
                selected_vehicle = st.selectbox(
                    "Editar vehículo", list(by_vehicle),
                    format_func=lambda ident: f"{by_vehicle[ident]['patente']} · {by_vehicle[ident]['estado']}",
                    key="cliente_editar_vehiculo_id",
                )
                current_vehicle = by_vehicle[selected_vehicle]
                with st.form("cliente_editar_vehiculo"):
                    edited_plate = st.text_input(
                        "Patente", value=current_vehicle["patente"], max_chars=20,
                        key=f"cliente_patente_{selected_vehicle}",
                    )
                    vehicle_active = st.checkbox(
                        "Vehículo activo", value=current_vehicle["estado"] == "activo",
                        key=f"cliente_estado_vehiculo_{selected_vehicle}",
                    )
                    save_vehicle = st.form_submit_button("Guardar vehículo")
                if save_vehicle:
                    state = "activo" if vehicle_active else "inactivo"
                    try:
                        key, signature = _clave("actualizar_vehiculo", selected_vehicle, edited_plate, state)
                        actualizar_vehiculo(
                            actor, selected_vehicle, patente=edited_plate, estado=state,
                            path=path, idempotency_key=key,
                        )
                    except ErrorCliente as exc:
                        st.error(str(exc))
                    else:
                        st.session_state["cliente_idempotencia"].pop(signature, None)
                        st.session_state["cliente_mensaje"] = "Vehículo actualizado."
                        st.rerun()
            else:
                st.caption("Aún no has registrado vehículos.")

    with authorizations:
        agreements = listar_convenios_disponibles(actor, path=path)
        drivers = [row for row in listar_conductores(actor, path=path) if row["estado"] == "activo"]
        vehicles = [row for row in listar_vehiculos(actor, path=path) if row["estado"] == "activo"]
        st.subheader("Solicitar autorización empresarial")
        st.write("La solicitud queda pendiente. Sólo el administrador registra una confirmación externa de la empresa.")
        if not agreements:
            st.info("No hay convenios vigentes disponibles en este momento.")
        elif not drivers or not vehicles:
            st.info("Registra un conductor y un vehículo activos antes de solicitar autorización.")
        else:
            with st.form("cliente_solicitar_autorizacion"):
                agreement_by_id = {row["id"]: row for row in agreements}
                agreement_id = st.selectbox(
                    "Convenio", list(agreement_by_id),
                    format_func=lambda ident: f"{agreement_by_id[ident]['empresa']} · {agreement_by_id[ident]['nombre']}",
                    key="cliente_convenio_autorizacion",
                )
                driver_by_id = {row["id"]: row for row in drivers}
                driver_id = st.selectbox(
                    "Conductor", list(driver_by_id),
                    format_func=lambda ident: driver_by_id[ident]["nombre"],
                    key="cliente_conductor_autorizacion",
                )
                vehicle_by_id = {row["id"]: row for row in vehicles}
                vehicle_id = st.selectbox(
                    "Vehículo", list(vehicle_by_id),
                    format_func=lambda ident: vehicle_by_id[ident]["patente"],
                    key="cliente_vehiculo_autorizacion",
                )
                request_authorization = st.form_submit_button("Solicitar autorización", type="primary")
            if request_authorization:
                try:
                    key, signature = _clave("solicitar_autorizacion", agreement_id, driver_id, vehicle_id)
                    solicitar_autorizacion_empresa(
                        actor, agreement_id, driver_id, vehicle_id,
                        path=path, idempotency_key=key,
                    )
                except ErrorCliente as exc:
                    st.error(str(exc))
                else:
                    st.session_state["cliente_idempotencia"].pop(signature, None)
                    st.session_state["cliente_mensaje"] = "Solicitud de autorización enviada; queda pendiente de confirmación externa."
                    st.rerun()
        auth_rows = listar_autorizaciones(actor, path=path)
        st.subheader("Mis autorizaciones")
        if auth_rows:
            st.dataframe([
                {"Empresa": row["empresa"], "Convenio": row["convenio"],
                 "Conductor": row["conductor_id"], "Patente": row["patente"],
                 "Estado": row["estado"], "Válida desde": row["valido_desde"],
                 "Válida hasta": row["valido_hasta"]}
                for row in auth_rows
            ], hide_index=True, width="stretch")
        else:
            st.caption("Aún no hay solicitudes de autorización.")

    with bookings:
        auth_rows = listar_autorizaciones(actor, path=path)
        active_auth = [row for row in auth_rows if row["estado"] == "active"]
        st.subheader("Solicitar una reserva")
        st.write("La solicitud no asigna ni bloquea un estacionamiento. El monto y el reparto mostrados por el servicio son una estimación provisional, no un cobro; tarifa y porcentajes siguen pendientes de cotejo con el informe original. No se procesan pagos ni se calculan cargos o devoluciones por cancelación.")
        if not active_auth:
            st.info("Necesitas una autorización empresarial activa para solicitar una reserva.")
        else:
            with st.form("cliente_solicitar_reserva"):
                auth_by_id = {row["id"]: row for row in active_auth}
                auth_id = st.selectbox(
                    "Autorización", list(auth_by_id),
                    format_func=lambda ident: f"{auth_by_id[ident]['empresa']} · {auth_by_id[ident]['conductor']} · {auth_by_id[ident]['patente']}",
                    key="cliente_autorizacion_reserva",
                )
                start_date = st.date_input("Fecha de inicio", value=date.today() + timedelta(days=1), min_value=date.today())
                start_time = st.time_input("Hora de inicio", value=time(9), step=1800)
                end_date = st.date_input("Fecha de término", value=date.today() + timedelta(days=1), min_value=date.today())
                end_time = st.time_input("Hora de término", value=time(10), step=1800)
                request_booking = st.form_submit_button("Solicitar reserva", type="primary")
            if request_booking:
                auth = auth_by_id[auth_id]
                start = datetime.combine(start_date, start_time)
                end = datetime.combine(end_date, end_time)
                try:
                    key, signature = _clave("solicitar_reserva", auth_id, start.isoformat(), end.isoformat())
                    solicitar_reserva(
                        actor, auth["convenio_id"], auth["conductor_id"], auth["vehiculo_id"],
                        start, end, path=path, idempotency_key=key,
                    )
                except ErrorCliente as exc:
                    st.error(str(exc))
                else:
                    st.session_state["cliente_idempotencia"].pop(signature, None)
                    st.session_state["cliente_mensaje"] = "Solicitud registrada; pendiente de asignación administrativa."
                    st.rerun()

        requests = listar_solicitudes(actor, path=path)
        st.subheader("Solicitudes y reservas")
        if requests:
            st.dataframe([
                {"Empresa": row["empresa"], "Convenio": row["convenio"],
                 "Conductor": row["conductor"], "Patente": row["patente"],
                 "Inicio": row["inicio"], "Término": row["termino"],
                 "Estado solicitud": row["estado"], "Estacionamiento": row["estacionamiento_id"],
                 "Estado reserva": row["reserva_estado"]}
                for row in requests
            ], hide_index=True, width="stretch")
        else:
            st.caption("Aún no hay solicitudes.")

        pending = [row for row in requests if row["estado"] == "pending_assignment"]
        if pending:
            with st.form("cliente_cancelar_solicitud"):
                request_ids = [row["id"] for row in pending]
                request_id = st.selectbox("Solicitud pendiente", request_ids, key="cliente_cancelar_solicitud_id")
                reason = st.text_input("Motivo de cancelación", max_chars=500, key="cliente_cancelar_solicitud_motivo")
                cancel_pending = st.form_submit_button("Cancelar solicitud")
            if cancel_pending:
                try:
                    key, signature = _clave("cancelar_solicitud", request_id, reason.strip())
                    cancelar_solicitud(actor, request_id, reason, path=path, idempotency_key=key)
                except ErrorCliente as exc:
                    st.error(str(exc))
                else:
                    st.session_state["cliente_idempotencia"].pop(signature, None)
                    st.session_state["cliente_mensaje"] = "Solicitud cancelada. No se asignó un espacio."
                    st.rerun()

        confirmed = [row for row in requests if _confirmada(row)]
        if confirmed:
            with st.form("cliente_cerrar_reserva"):
                reservations = {row["reserva_id"]: row for row in confirmed}
                reservation_id = st.selectbox(
                    "Reserva vigente", list(reservations),
                    format_func=lambda ident: f"#{ident} · {reservations[ident]['estacionamiento_id']} · {reservations[ident]['inicio']}",
                    key="cliente_reserva_cerrar_id",
                )
                close_reason = st.text_input("Motivo", max_chars=500, key="cliente_reserva_cerrar_motivo")
                close_action = st.selectbox("Acción", ["Cancelar", "Liberar anticipadamente"], key="cliente_reserva_cerrar_accion")
                close_booking = st.form_submit_button("Confirmar acción")
            if close_booking:
                operation = "cancelar_reserva" if close_action == "Cancelar" else "liberar_reserva"
                try:
                    key, signature = _clave(operation, reservation_id, close_reason.strip())
                    if operation == "cancelar_reserva":
                        result = cancelar_reserva(actor, reservation_id, close_reason, path=path, idempotency_key=key)
                    else:
                        result = liberar_reserva(actor, reservation_id, close_reason, path=path, idempotency_key=key)
                except ErrorCliente as exc:
                    st.error(str(exc))
                else:
                    st.session_state["cliente_idempotencia"].pop(signature, None)
                    st.session_state["cliente_mensaje"] = "Reserva cerrada; la regla económica sigue pendiente de verificación."
                    st.session_state["cliente_info"] = result["liquidacion"]
                    st.rerun()
