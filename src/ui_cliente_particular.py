"""Flujo Streamlit de reservas particulares B2C."""

from datetime import date, datetime, time, timedelta
import uuid

import streamlit as st

from src.cliente import (
    ErrorCliente,
    cancelar_reserva_particular,
    cancelar_solicitud_particular,
    listar_solicitudes_particulares,
    listar_vehiculos,
    solicitar_reserva_particular,
)


def mostrar_cliente_particular(usuario, path):
    actor = usuario["id"]
    if message := st.session_state.pop("b2c_message", None):
        st.success(message)
    st.subheader("Reserva particular")
    st.write("Reserva sin convenio empresarial. La solicitud queda pendiente hasta que administración asigne un espacio disponible.")
    vehicles = [row for row in listar_vehiculos(actor, path=path) if row["estado"] == "activo"]
    if not vehicles:
        st.info("Para reservar en B2C necesitas un vehículo activo. La gestión está disponible en el modo corporativo de esta misma cuenta.")
        st.button(
            "Ir a Conductores y vehículos",
            key="b2c_ir_a_vehiculos",
            on_click=lambda: st.session_state.__setitem__(
                "cliente_modalidad_reserva", "Corporativa (B2B)"
            ),
        )
    else:
        by_id = {row["id"]: row for row in vehicles}
        with st.form("cliente_b2c_solicitar"):
            vehicle_id = st.selectbox(
                "Vehículo", list(by_id),
                format_func=lambda ident: by_id[ident]["patente"],
            )
            tomorrow = date.today() + timedelta(days=1)
            left, right = st.columns(2)
            with left:
                start_date = st.date_input("Fecha", value=tomorrow, min_value=date.today())
                start_time = st.time_input("Hora de inicio", value=time(9), step=1800)
            with right:
                duration = st.selectbox("Duración", [30, 60, 90, 120, 180, 240], format_func=lambda n: f"{n // 60} h" if n % 60 == 0 else f"{n} min")
                st.caption("Bloques de 30 minutos")
            submit = st.form_submit_button("Solicitar reserva particular", type="primary")
        if submit:
            start = datetime.combine(start_date, start_time)
            end = start + timedelta(minutes=duration)
            signature = f"{actor}|{vehicle_id}|{start.isoformat()}|{end.isoformat()}"
            keys = st.session_state.setdefault("b2c_idempotency", {})
            key = keys.setdefault(signature, uuid.uuid4().hex)
            try:
                result = solicitar_reserva_particular(
                    actor, vehicle_id, start, end, path=path,
                    idempotency_key=key,
                )
            except ErrorCliente as exc:
                st.error(str(exc))
            else:
                keys.pop(signature, None)
                st.session_state["b2c_message"] = (
                    f"Solicitud registrada para {result['patente']}, "
                    f"{start:%d-%m-%Y %H:%M}–{end:%H:%M}. Aún no hay un "
                    f"estacionamiento asignado. Estimación provisional "
                    f"${result['monto']:,} CLP; no es un cobro."
                )
                st.rerun()

    requests = listar_solicitudes_particulares(actor, path=path)
    st.subheader("Mis solicitudes particulares")
    if requests:
        st.dataframe([
            {"Vehículo": row["patente"], "Inicio": row["inicio"],
             "Término": row["termino"], "Estado": {
                 "pending_assignment": "Pendiente de asignación",
                 "confirmed": "Confirmada", "rejected": "Rechazada",
                 "cancelled": "Cancelada", "completed": "Finalizada",
             }.get(row["estado"], row["estado"]),
             "Estacionamiento": row["estacionamiento_id"] or "Por asignar"}
            for row in requests
        ], hide_index=True, width="stretch")
        pending = [row for row in requests if row["estado"] == "pending_assignment"]
        if pending:
            by_request = {row["id"]: row for row in pending}
            with st.form("cliente_b2c_cancelar"):
                request_id = st.selectbox(
                    "Solicitud pendiente", list(by_request),
                    format_func=lambda ident: f"{by_request[ident]['patente']} · {by_request[ident]['inicio']}",
                )
                reason = st.text_input("Motivo", max_chars=500)
                cancel = st.form_submit_button("Cancelar solicitud")
            if cancel:
                signature = f"{actor}|{request_id}|{reason.strip()}"
                keys = st.session_state.setdefault("b2c_cancel_idempotency", {})
                key = keys.setdefault(signature, uuid.uuid4().hex)
                try:
                    cancelar_solicitud_particular(
                        actor, request_id, reason, path=path, idempotency_key=key,
                    )
                except ErrorCliente as exc:
                    st.error(str(exc))
                else:
                    keys.pop(signature, None)
                    st.session_state["b2c_message"] = "Solicitud cancelada; no se había asignado ni cobrado un estacionamiento."
                    st.rerun()
        confirmed = [
            row for row in requests
            if row["estado"] == "confirmed" and row["reserva_id"] is not None
                and row["reserva_estado"] == "vigente"
        ]
        if confirmed:
            st.caption("Si cancelas una reserva confirmada, el estado económico queda pendiente de revisión. No se realizan cobros ni devoluciones.")
            by_reservation = {row["reserva_id"]: row for row in confirmed}
            with st.form("cliente_b2c_cancelar_reserva"):
                reservation_id = st.selectbox(
                    "Reserva particular vigente", list(by_reservation),
                    format_func=lambda ident: (
                        f"{by_reservation[ident]['patente']} · "
                        f"{by_reservation[ident]['inicio']} · "
                        f"{by_reservation[ident]['estacionamiento_id']}"
                    ),
                )
                reason = st.text_input("Motivo de cancelación de reserva", max_chars=500)
                cancel_booking = st.form_submit_button("Cancelar reserva particular")
            if cancel_booking:
                signature = f"{actor}|{reservation_id}|{reason.strip()}"
                keys = st.session_state.setdefault("b2c_booking_cancel_idempotency", {})
                key = keys.setdefault(signature, uuid.uuid4().hex)
                try:
                    cancelar_reserva_particular(
                        actor, reservation_id, reason, path=path,
                        idempotency_key=key,
                    )
                except ErrorCliente as exc:
                    st.error(str(exc))
                else:
                    keys.pop(signature, None)
                    st.session_state["b2c_message"] = "Reserva cancelada; la liquidación queda pendiente de verificación."
                    st.rerun()
    else:
        st.info("Aún no tienes solicitudes particulares. Selecciona un vehículo y elige horario para comenzar.")
