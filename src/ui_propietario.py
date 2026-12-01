"""Experiencia de propietario alineada con el piloto del cliente."""
from datetime import date, datetime, time, timedelta
import uuid

import streamlit as st

from src.database import consultar_propietario, listar_estacionamientos
from src.dashboard_analitico import mostrar_analitica
from src.propietario import TIPOS, ValidacionError, cambiar_disponibilidad_autenticada, registrar_estacionamiento
from src.propietario_b2b import ErrorParticipacion, configurar_participacion_corporativa, listar_participacion_corporativa
from src.ui_comun import (actualizar, aviso, encabezado, estado_texto, etiqueta, formulario,
                          metricas, navegacion_lateral, paso, tabla, tarjeta, texto_plano, vacio)

PAGINAS = ("Inicio", "Mis estacionamientos", "Gestionar disponibilidad", "Mis reservas", "Historial", "Participación corporativa", "Analítica")
ICONOS = dict(zip(PAGINAS, ('home', 'local_parking', 'schedule', 'event_available', 'history', 'handshake', 'analytics'), strict=True))
DESCRIPCIONES = dict(zip(PAGINAS, (
    'Controla los horarios que ofreces y consulta las reservas de tus espacios.',
    'Registrar un espacio no habilita horarios automáticamente.',
    'Libera o bloquea un horario en bloques de 30 minutos.',
    'Consulta las reservas vigentes asociadas a tus estacionamientos.',
    'Revisa operaciones y contingencias que afectaron tus espacios.',
    'La participación en convenios es voluntaria. Activarla no libera horarios.',
    'Consulta la operación y las estimaciones de tus estacionamientos.',
), strict=True))


def _cambiar_paso(paso):
    st.session_state["prop_wizard_step"] = paso
    st.rerun()


def _iniciar_disponibilidad(accion):
    st.session_state["prop_wizard_step"] = 1
    st.session_state["prop_wizard_selected_action"] = accion
    st.session_state.pop('prop_wizard_range', None)
    _ir_a('Gestionar disponibilidad')


def _ir_a(pagina):
    st.session_state['propietario_nav'] = pagina


def _idempotency(namespace, signature):
    keys = st.session_state.setdefault(namespace, {})
    return keys.setdefault(signature, uuid.uuid4().hex), keys


def _nombre_estado_periodo(period):
    return "Disponible" if period["disponible"] else "Bloqueado"


def _cuadricula(espacios, datos, fecha, desde=0, hasta=24):
    starts = [datetime.combine(fecha, time(hour, minute))
              for hour in range(desde, hasta) for minute in (0, 30)]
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
    """Renderiza la vista seleccionada leyendo SQLite."""
    pagina = navegacion_lateral(PAGINAS, ICONOS, key='propietario_nav')
    encabezado(pagina, DESCRIPCIONES[pagina])
    if pagina == 'Analítica':
        mostrar_analitica(usuario, path)
        return
    if mensaje := st.session_state.pop("prop_mensaje", None):
        aviso('success', texto_plano(mensaje))
    actualizar('prop_actualizar')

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
        tareas = st.grid(columns=2, min_column_width=310)
        with tareas.cell(), st.container(key='tarea_operativa'):
            st.header('Gestiona tus horarios', anchor=False)
            if spaces:
                st.write('Publica horarios disponibles o retira los que no puedas ofrecer.')
                with st.container(horizontal=True):
                    st.button('Liberar disponibilidad', icon=':material/lock_open:', type='primary', on_click=_iniciar_disponibilidad, args=('Liberar',))
                    st.button('Bloquear disponibilidad', icon=':material/lock:', on_click=_iniciar_disponibilidad, args=('Bloquear',))
            else:
                st.write('Registra tu primer estacionamiento para empezar a ofrecer horarios.')
                st.button('Registrar mi primer espacio', icon=':material/add:', type='primary',
                          on_click=_ir_a, args=('Mis estacionamientos',))
        with tareas.cell(), st.container(key='tarea_secundaria'):
            st.header('Actividad de tus espacios', anchor=False)
            st.write('Consulta reservas vigentes o revisa los últimos cambios de disponibilidad.')
            with st.container(horizontal=True):
                st.button('Consultar reservas', icon=':material/calendar_month:', on_click=_ir_a, args=('Mis reservas',))
                st.button('Ver historial', icon=':material/history:', on_click=_ir_a, args=('Historial',))
        metricas((('Estacionamientos', len(spaces), 'parking'), ('Bloques disponibles', offers, 'clock'),
                  ('Reservas activas', len(active), 'calendar'), ('Participaciones activas', active_participation, 'building')))
    elif pagina == "Mis estacionamientos":
        with formulario("prop_registro"):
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
        st.subheader('Espacios registrados', anchor=False)
        if spaces:
            if len(spaces) <= 6:
                with st.grid(min_column_width=220):
                    for row in spaces:
                        with tarjeta():
                            st.markdown(f"**{texto_plano(row['identificador'])}** · {texto_plano(row['tipo'])}")
                            st.caption(texto_plano(row['ubicacion']))
            with st.expander('Consultar en tabla', expanded=len(spaces) > 6, icon=':material/table_rows:'):
                tabla([{"Estacionamiento": row["identificador"], "Ubicación": row["ubicacion"], "Tipo": row["tipo"]} for row in spaces])
        else:
            vacio("Todavía no tienes estacionamientos. Registra uno para comenzar.")
    elif pagina == "Gestionar disponibilidad":
        step = st.session_state.get("prop_wizard_step", 1)
        names = ("Seleccionar estacionamiento", "Elegir operación", "Definir fecha y horario", "Revisar y confirmar")
        paso(step, names)
        if not spaces:
            st.info("Registra primero un estacionamiento en Mis estacionamientos.")
        elif step == 1:
            ids = [row["identificador"] for row in spaces]
            previo = st.session_state.get('prop_wizard_selected_space')
            st.selectbox("Estacionamiento", ids, index=ids.index(previo) if previo in ids else 0, key="prop_wizard_space", width=320)
            if st.button("Continuar", type="primary", key="prop_wiz_next1"):
                st.session_state["prop_wizard_selected_space"] = st.session_state["prop_wizard_space"]
                _cambiar_paso(2)
        elif step == 2:
            elegido = st.session_state.get('prop_wizard_selected_action')
            st.radio("Operación", ["Liberar", "Bloquear"], index=int(elegido == 'Bloquear'), horizontal=True, key="prop_wizard_action")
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
            previo_inicio, previo_fin = st.session_state.get('prop_wizard_range', (datetime.combine(tomorrow, time(9)), datetime.combine(tomorrow, time(10))))
            with st.container(horizontal=True):
                st.date_input("Fecha", value=max(previo_inicio.date(), date.today()), min_value=date.today(), key="prop_wizard_date", width=210)
                st.date_input("Fecha de término", value=max(previo_fin.date(), date.today()), min_value=date.today(), key="prop_wizard_end_date", width=210)
            with st.container(horizontal=True):
                st.time_input("Hora de inicio", value=previo_inicio.time(), step=1800, key="prop_wizard_start", width=210)
                st.time_input("Hora de término", value=previo_fin.time(), step=1800, key="prop_wizard_end", width=210)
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
                with tarjeta(width=640):
                    st.write(f"Operación: {action.lower()} disponibilidad de {texto_plano(space)}")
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
                            cambiar_disponibilidad_autenticada(usuario["id"], space, start, end, action.lower(), path=path, idempotency_key=key)
                        except ValidacionError as exc:
                            st.error(str(exc))
                        else:
                            keys.pop(signature, None)
                            st.session_state["prop_wizard_step"] = 1
                            st.session_state.pop("prop_wizard_selected_space", None)
                            st.session_state.pop("prop_wizard_selected_action", None)
                            st.session_state.pop('prop_wizard_range', None)
                            st.session_state.pop("prop_confirm_block", None)
                            st.session_state["prop_mensaje"] = f"Disponibilidad actualizada: {action.lower()} {space}."
                            st.rerun()
        _mostrar_cuadricula(spaces, data)
    elif pagina == "Mis reservas":
        current = [row for row in reservations if row["estado"] == "vigente"]
        tabla([{"Estacionamiento": row["estacionamiento_id"], "Inicio": row["inicio"], "Término": row["termino"], "Estado": "Activa"} for row in current],
              vacio_texto='No hay reservas vigentes en tus estacionamientos.')
    elif pagina == "Participación corporativa":
        participations = listar_participacion_corporativa(usuario["id"], path=path)
        if participations:
            tabla([{"Estacionamiento": row["estacionamiento_id"], "Participación": estado_texto(row["estado"]), "Condiciones": row.get("condiciones", "")} for row in participations])
        if not spaces:
            st.info("Registra un estacionamiento antes de configurar participación.")
        else:
            with formulario("prop_participacion"):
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
        tabla([{"Fecha": row["fecha"], "Acción": row["accion"].replace("_", " ").capitalize(), "Estacionamiento": row["estacionamiento_id"], "Destino": row.get("destino_id"), "Período": f"{row.get('inicio') or ''} → {row.get('termino') or ''}", "Detalle": row["detalle"]} for row in data["historial"]],
              vacio_texto='Aún no hay operaciones registradas.')


def _mostrar_cuadricula(spaces, data):
    st.subheader('Vista horaria por estacionamiento', anchor=False)
    if not spaces:
        vacio('Registra un estacionamiento para consultar sus horarios.')
        return
    tramos = {'Día completo': (0, 24), 'Madrugada · 00–06 h': (0, 6), 'Mañana · 06–12 h': (6, 12),
              'Tarde · 12–18 h': (12, 18), 'Noche · 18–24 h': (18, 24)}
    with st.container(horizontal=True):
        fecha = st.date_input('Fecha para consultar', value=date.today(), key='prop_grid_date', width=220)
        tramo = st.selectbox('Tramo horario', tramos, key='prop_grid_tramo', width=240)
    st.markdown(' · '.join(etiqueta(s) for s in ('Disponible', 'Bloqueado', 'Reservado', 'Sin declarar')))
    st.caption('Sin declarar significa que el horario no se ha ofrecido. Desplaza la tabla o elige un tramo para ver menos columnas.')
    tabla(_cuadricula(spaces, data, fecha, *tramos[tramo or 'Día completo']))
