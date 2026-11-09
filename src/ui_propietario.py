"""Experiencia de propietario alineada con el piloto del cliente."""
from datetime import date, datetime, time, timedelta
import uuid

import streamlit as st

from src.database import consultar_propietario, listar_estacionamientos
from src.propietario import TIPOS, ValidacionError, cambiar_disponibilidad_autenticada, registrar_estacionamiento
from src.propietario_b2b import ErrorParticipacion, configurar_participacion_corporativa, listar_participacion_corporativa

PAGINAS = ("Inicio", "Mis estacionamientos", "Gestionar disponibilidad", "Mis reservas", "Historial", "Participación corporativa")


def _cambiar_paso(paso):
    st.session_state["prop_wizard_step"] = paso
    st.rerun()


def _iniciar_disponibilidad(accion):
    st.session_state["prop_wizard_step"] = 1
    st.session_state["prop_wizard_selected_action"] = accion
    st.session_state["propietario_nav"] = "Gestionar disponibilidad"


def _idempotency(namespace, signature):
    keys = st.session_state.setdefault(namespace, {})
    return keys.setdefault(signature, uuid.uuid4().hex), keys


def _nombre_estado_periodo(period):
    return "Disponible" if period["disponible"] else "Bloqueado"


def _cuadricula(espacios, datos, fecha):
    starts = [datetime.combine(fecha, time(hour, minute))
              for hour in range(6, 24) for minute in (0, 30)]
    periods = {(row["estacionamiento_id"], row["inicio"]): row for row in datos["periodos"]}
    bookings = [row for row in datos["reservas"] if row["estado"] == "vigente"]
    rows = []
    for space in espacios:
        values = {"Estacionamiento": space["identificador"], "Ubicación": space["ubicacion"]}
        for start in starts:
            end = start + timedelta(minutes=30)
            key = (space["identificador"], start.isoformat(timespec="seconds"))
            reserved = any(row["estacionamiento_id"] == space["identificador"]
                           and datetime.fromisoformat(row["inicio"]) < end
                           and datetime.fromisoformat(row["termino"]) > start for row in bookings)
            period = periods.get(key)
            status = "Reservado" if reserved else (_nombre_estado_periodo(period) if period else "Sin declarar")
            values[start.strftime("%H:%M")] = status
        rows.append(values)
    return rows


def mostrar_propietario(usuario, path):
    """Renderiza las seis vistas leyendo SQLite en cada rerun."""
    st.sidebar.caption("ESPACIO PROPIETARIO")
    pagina = st.sidebar.radio("Navegación", PAGINAS, key="propietario_nav", label_visibility="collapsed")
    st.sidebar.caption("Operación particular primero · participación B2B al final")
    st.sidebar.caption("Fechas locales · bloques de 30 minutos")
    st.caption("ESTACIONAMIENTOS  /  ESPACIO PROPIETARIO")
    st.title(pagina)
    if mensaje := st.session_state.pop("prop_mensaje", None):
        st.success(mensaje)
    if st.button("Actualizar estados", key="prop_actualizar"):
        st.rerun()

    owner_id = usuario["propietario_id"]
    spaces = listar_estacionamientos(owner_id, path)
    data = consultar_propietario(owner_id, path)
    reservations = data["reservas"]
    today = datetime.now()
    active = [row for row in reservations if row["estado"] == "vigente" and datetime.fromisoformat(row["termino"]) > today]
    if pagina == "Inicio":
        offers = sum(row["disponible"] == 1 for row in data["periodos"])
        participations = listar_participacion_corporativa(usuario["id"], path=path)
        active_participation = sum(row["estado"] == "activa" for row in participations)
        columns = st.columns(4)
        columns[0].metric("Estacionamientos", len(spaces))
        columns[1].metric("Bloques disponibles", offers)
        columns[2].metric("Reservas activas", len(active))
        columns[3].metric("Participaciones activas", active_participation)
        st.info("Liberar un horario lo ofrece para reservas. Bloquearlo lo retira de disponibilidad y puede requerir reubicar o cancelar reservas.")
        quick = st.columns(2)
        quick[0].button("Liberar disponibilidad", type="primary", on_click=_iniciar_disponibilidad, args=("Liberar",))
        quick[1].button("Bloquear disponibilidad", on_click=_iniciar_disponibilidad, args=("Bloquear",))
    elif pagina == "Mis estacionamientos":
        st.write("Registrar un espacio no habilita horarios automáticamente.")
        with st.form("prop_registro", clear_on_submit=True):
            identifier = st.text_input("Nombre o identificador", placeholder="E01", max_chars=20, key="prop_nuevo_id")
            location = st.text_input("Ubicación", placeholder="Nivel -1 · Sector A", max_chars=200, key="prop_nueva_ubicacion")
            kind = st.selectbox("Características", TIPOS, format_func=lambda value: f"{value} · {('espacio estándar' if value == 'Estándar' else 'espacio accesible')} ")
            submit = st.form_submit_button("Registrar estacionamiento", type="primary")
        if submit:
            try:
                registrar_estacionamiento(owner_id, identifier, location, kind, path=path)
            except ValidacionError as exc:
                st.error(str(exc))
            else:
                st.session_state["prop_mensaje"] = f"Estacionamiento {identifier.strip().upper()} registrado. Aún no tiene horarios liberados."
                st.rerun()
        spaces = listar_estacionamientos(owner_id, path)
        if spaces:
            st.dataframe([{"Estacionamiento": row["identificador"], "Ubicación": row["ubicacion"], "Tipo": row["tipo"]} for row in spaces], hide_index=True, width="stretch")
        else:
            st.info("Todavía no tienes estacionamientos. Registra uno para comenzar.")
    elif pagina == "Gestionar disponibilidad":
        step = st.session_state.get("prop_wizard_step", 1)
        names = ("Seleccionar estacionamiento", "Elegir operación", "Definir fecha y horario", "Revisar y confirmar")
        st.progress(step / 4, text=f"Paso {step} de 4 · {names[step - 1]}")
        st.caption("Puedes retroceder sin perder el avance actual.")
        if not spaces:
            st.info("Registra primero un estacionamiento en Mis estacionamientos.")
        elif step == 1:
            ids = [row["identificador"] for row in spaces]
            st.selectbox("Estacionamiento", ids, key="prop_wizard_space")
            if st.button("Continuar", type="primary", key="prop_wiz_next1"):
                st.session_state["prop_wizard_selected_space"] = st.session_state["prop_wizard_space"]
                _cambiar_paso(2)
        elif step == 2:
            st.radio("Operación", ["Liberar", "Bloquear"], horizontal=True, key="prop_wizard_action")
            if st.session_state["prop_wizard_action"] == "Bloquear":
                st.warning("Si hay reservas vigentes, el servicio intentará reubicarlas según las reglas actuales; sin alternativa podría cancelarlas y registrar la devolución que corresponda.")
            back, forward = st.columns(2)
            if back.button("Volver", key="prop_wiz_back2"):
                _cambiar_paso(1)
            if forward.button("Continuar", type="primary", key="prop_wiz_next2"):
                st.session_state["prop_wizard_selected_action"] = st.session_state["prop_wizard_action"]
                _cambiar_paso(3)
        elif step == 3:
            tomorrow = date.today() + timedelta(days=1)
            st.date_input("Fecha", value=tomorrow, min_value=date.today(), key="prop_wizard_date")
            st.date_input("Fecha de término", value=tomorrow, min_value=date.today(), key="prop_wizard_end_date")
            left, right = st.columns(2)
            left.time_input("Hora de inicio", value=time(9), step=1800, key="prop_wizard_start")
            right.time_input("Hora de término", value=time(10), step=1800, key="prop_wizard_end")
            back, forward = st.columns(2)
            if back.button("Volver", key="prop_wiz_back3"):
                _cambiar_paso(2)
            if forward.button("Revisar", type="primary", key="prop_wiz_next3"):
                start = datetime.combine(st.session_state["prop_wizard_date"], st.session_state["prop_wizard_start"])
                end = datetime.combine(st.session_state["prop_wizard_end_date"], st.session_state["prop_wizard_end"])
                if end <= start or start < datetime.now():
                    st.error("El término debe ser posterior al inicio y el período debe comenzar en el futuro.")
                else:
                    st.session_state["prop_wizard_range"] = (start, end)
                    _cambiar_paso(4)
        else:
            start, end = st.session_state.get("prop_wizard_range", (None, None))
            space = st.session_state.get("prop_wizard_selected_space")
            action = st.session_state.get("prop_wizard_selected_action", "Liberar")
            if start is None or space not in [row["identificador"] for row in spaces]:
                st.warning("La selección ya no está disponible. Reinicia el flujo.")
                if st.button("Empezar de nuevo"):
                    _cambiar_paso(1)
            else:
                with st.container(border=True):
                    st.write(f"Operación: {action.lower()} disponibilidad de {space}")
                    st.write(f"Período: {start:%d/%m/%Y %H:%M} → {end:%d/%m/%Y %H:%M}")
                    st.write("Bloquear puede afectar reservas existentes; liberar habilita únicamente este intervalo.")
                    st.info("El horario de término no se incluye. La operación respeta bloques de 30 minutos.")
                if action == "Bloquear":
                    st.checkbox("Confirmo que revisé las consecuencias del bloqueo", key="prop_confirm_block")
                back, forward = st.columns(2)
                if back.button("Editar horario", key="prop_wiz_back4"):
                    _cambiar_paso(3)
                label = "Confirmar liberación" if action == "Liberar" else "Confirmar bloqueo"
                if forward.button(label, type="primary", key="prop_wiz_execute"):
                    if action == "Bloquear" and not st.session_state.get("prop_confirm_block"):
                        st.error("Confirma las consecuencias antes de bloquear.")
                    else:
                        signature = f"{space}|{start.isoformat()}|{end.isoformat()}|{action}"
                        key, keys = _idempotency("prop_period_idempotency", signature)
                        try:
                            result = cambiar_disponibilidad_autenticada(usuario["id"], space, start, end, action.lower(), path=path, idempotency_key=key)
                        except ValidacionError as exc:
                            st.error(str(exc))
                        else:
                            keys.pop(signature, None)
                            st.session_state["prop_wizard_step"] = 1
                            st.session_state.pop("prop_wizard_selected_space", None)
                            st.session_state.pop("prop_wizard_selected_action", None)
                            st.session_state.pop("prop_confirm_block", None)
                            st.session_state["prop_mensaje"] = f"Disponibilidad actualizada: {action.lower()} {space}."
                            st.rerun()
        st.subheader("Vista horaria por estacionamiento")
        chosen_date = st.date_input("Fecha para consultar", value=date.today(), key="prop_grid_date")
        data = consultar_propietario(owner_id, path)
        grid = _cuadricula(spaces, data, chosen_date)
        st.caption("Disponible · Bloqueado · Reservado · Sin declarar (horario no ofrecido).")
        if grid:
            st.dataframe(grid, hide_index=True, width="stretch")
        else:
            st.info("Registra un estacionamiento para consultar sus horarios.")
    elif pagina == "Mis reservas":
        current = [row for row in reservations if row["estado"] == "vigente"]
        if current:
            st.dataframe([{"Estacionamiento": row["estacionamiento_id"], "Inicio": row["inicio"], "Término": row["termino"], "Estado": "Activa"} for row in current], hide_index=True, width="stretch")
        else:
            st.info("No hay reservas vigentes en tus estacionamientos.")
    elif pagina == "Participación corporativa":
        st.write("Participar en convenios no libera automáticamente horarios. Cada período se ofrece por separado; la prioridad del propietario se conserva.")
        participations = listar_participacion_corporativa(usuario["id"], path=path)
        if participations:
            st.dataframe([{"Estacionamiento": row["estacionamiento_id"], "Participación": "Activa" if row["estado"] == "activa" else "Inactiva", "Condiciones": row.get("condiciones", "")} for row in participations], hide_index=True, width="stretch")
        if not spaces:
            st.info("Registra un estacionamiento antes de configurar participación.")
        else:
            with st.form("prop_participacion"):
                ids = [row["identificador"] for row in spaces]
                st.selectbox("Estacionamiento", ids, key="prop_b2b_space")
                st.selectbox("Participación", ["activa", "inactiva"], key="prop_b2b_estado")
                conditions = st.text_area("Condiciones corporativas", max_chars=500, key="prop_b2b_conditions")
                save = st.form_submit_button("Guardar participación", type="primary")
            if save:
                space = st.session_state["prop_b2b_space"]
                state = st.session_state["prop_b2b_estado"]
                signature = f"{space}|{state}|{conditions.strip()}"
                key, keys = _idempotency("prop_participation_idempotency", signature)
                try:
                    configurar_participacion_corporativa(usuario["id"], space, state, conditions, path=path, idempotency_key=key)
                except ErrorParticipacion as exc:
                    st.error(str(exc))
                else:
                    keys.pop(signature, None)
                    st.session_state["prop_mensaje"] = f"Participación {state} guardada para {space}."
                    st.rerun()
    elif pagina == "Historial":
        if data["historial"]:
            st.dataframe([{"Fecha": row["fecha"], "Acción": row["accion"].replace("_", " ").capitalize(), "Estacionamiento": row["estacionamiento_id"], "Destino": row.get("destino_id"), "Período": f"{row.get('inicio') or ''} → {row.get('termino') or ''}", "Detalle": row["detalle"]} for row in data["historial"]], hide_index=True, width="stretch")
        else:
            st.info("Aún no hay operaciones registradas.")
