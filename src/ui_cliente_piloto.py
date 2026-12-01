"""Piloto de experiencia cliente: navegación y reservas sin cambiar reglas de negocio."""
from datetime import date, datetime, time, timedelta
import json
import os
from pathlib import Path
import uuid

import streamlit as st
from src.database import DEFAULT_DB
from src.usuarios import obtener_usuario
from src.ui_comun import (actualizar, aviso, bienvenida_cliente, encabezado, estado_texto, etiqueta,
                          filtrar_estado, formulario, metricas, paso as indicador, tarjeta,
                          resumen_reserva, texto_plano, vacio)

from src.cliente import (
    ErrorCliente, actualizar_conductor, actualizar_vehiculo, cancelar_reserva,
    cancelar_reserva_particular, cancelar_solicitud, cancelar_solicitud_particular,
    liberar_reserva, listar_autorizaciones, listar_conductores,
    listar_convenios_disponibles, listar_solicitudes,
    listar_solicitudes_particulares, listar_vehiculos, registrar_conductor,
    registrar_vehiculo, solicitar_autorizacion_empresa, solicitar_reserva,
    solicitar_reserva_particular,
)

PAGINAS = ("Inicio", "Reservar", "Mis reservas", "Vehículos y conductores", "Convenios empresariales")
PASOS = ("Modalidad", "Fecha y vehículo", "Revisar solicitud", "Enviar solicitud")
CAMPOS_RESERVA = ("vehiculo", "autorizacion", "fecha", "hora", "duracion")
PAGINA_RESERVAR = 'src/pages_cliente/reservar.py'


def mostrar_actual(pagina):
    """Las rutas del cliente revalidan identidad y rol antes de consultar datos."""
    path = Path(os.environ.get("ESTACIONAMIENTOS_DB", DEFAULT_DB))
    usuario = obtener_usuario(st.session_state.get("usuario_id"), path=path)
    if usuario is None or usuario["rol"] != "cliente":
        st.error("Esta experiencia está disponible solo para clientes.")
        st.stop()
    mostrar_pagina(pagina, usuario, path)


def _fecha(valor):
    return datetime.fromisoformat(valor).strftime("%d/%m/%Y · %H:%M")


def _estado_reserva(row):
    if row["reserva_estado"] == "cancelada":
        return "Cancelada"
    if row["reserva_estado"] == "finalizada":
        return "Finalizada"
    if row["estado"] == "confirmed" and row["reserva_estado"] == "vigente":
        return "Finalizada" if datetime.fromisoformat(row["termino"]) <= datetime.now() else "Confirmada"
    return estado_texto(row["estado"])


def _accion(actor, path, nombre, argumentos, operacion):
    """Retiene la clave ante errores y la descarta tras una escritura correcta."""
    firma = json.dumps([actor, nombre, argumentos], default=str, ensure_ascii=False)
    claves = st.session_state.setdefault("piloto_idempotencia", {})
    clave = claves.setdefault(firma, uuid.uuid4().hex)
    try:
        resultado = operacion(idempotency_key=clave)
    except ErrorCliente as exc:
        aviso('error', texto_plano(exc))
        return None
    claves.pop(firma, None)
    return resultado


def _mensaje():
    if mensaje := st.session_state.pop("piloto_mensaje", None):
        aviso('success', mensaje)


def _cambiar_paso(paso):
    st.session_state["piloto_paso"] = paso
    st.rerun()


def mostrar_pagina(pagina, usuario, path):
    """Cada página lee SQLite en cada ejecución; no almacena consultas en caché."""
    if usuario["rol"] != "cliente":
        st.error("Esta experiencia está disponible solo para clientes.")
        return
    if pagina not in PAGINAS:
        st.error("Página no disponible.")
        return
    if pagina != 'Inicio':
        encabezado(pagina, contexto='Espacio cliente')
    _mensaje()
    actor = usuario["id"]
    if pagina == "Inicio":
        _inicio_cliente(usuario, path)
    elif pagina == "Reservar":
        _reservar(actor, path)
    elif pagina == "Mis reservas":
        _mis_reservas(actor, path)
    elif pagina == "Vehículos y conductores":
        _activos(actor, path)
    else:
        _convenios(actor, path)


def _inicio_cliente(usuario, path):
    actor = usuario['id']
    filas = [('Particular', r) for r in listar_solicitudes_particulares(actor, path=path)]
    filas += [('Por convenio', r) for r in listar_solicitudes(actor, path=path)]
    pendientes = sum(r['estado'] == 'pending_assignment' for _, r in filas)
    confirmadas = [(tipo, r) for tipo, r in filas if _estado_reserva(r) == 'Confirmada']
    confirmadas.sort(key=lambda par: par[1]['inicio'])
    en_app = st.session_state.get('usuario_id') == actor
    with st.container(key='bienvenida_cliente'):
        bienvenida_cliente(usuario['nombre'])
        if en_app and st.button('Solicitar reserva', icon=':material/event_available:', type='primary'):
            st.switch_page(PAGINA_RESERVAR)
    columnas = st.grid(columns=2, min_column_width=310)
    with columnas.cell():
        st.header('Próximas reservas', anchor=False)
        if not confirmadas:
            vacio('Aún no tienes reservas confirmadas. Cuando administración asigne un espacio, lo verás aquí.')
        for tipo, row in confirmadas[:3]:
            resumen_reserva(row['patente'], f"{_fecha(row['inicio'])} → {_fecha(row['termino'])}",
                            row['estacionamiento_id'] or 'Espacio asignado', tipo)
        if en_app:
            st.page_link('src/pages_cliente/mis_reservas.py', label='Ver mis reservas', icon=':material/arrow_forward:')
    with columnas.cell():
        with st.container(key='accesos_cliente'):
            st.header('Accesos rápidos', anchor=False)
            if en_app:
                st.page_link('src/pages_cliente/activos.py', label='Gestionar vehículos y conductores', icon=':material/directions_car:')
                st.page_link('src/pages_cliente/convenios.py', label='Consultar convenios empresariales', icon=':material/handshake:')
        metricas((('Solicitudes pendientes de asignación', pendientes, 'clock'),))


def _reservar(actor, path):
    with st.container(width=640):
        _asistente_reserva(actor, path)


def _guardar_horario(borrador):
    borrador.update({campo: st.session_state.get(f"piloto_{campo}") for campo in CAMPOS_RESERVA})


def _asistente_reserva(actor, path):
    paso = st.session_state.get("piloto_paso", 1)
    borrador = st.session_state.setdefault("piloto_borrador", {})
    indicador(paso, PASOS)
    if paso == 1:
        st.write('Elige cómo quieres solicitar el estacionamiento.')
        if "piloto_modalidad" not in st.session_state and "modalidad" in borrador:
            st.session_state["piloto_modalidad"] = borrador["modalidad"]
        modalidad = st.radio("Modalidad", ["Particular", "Por convenio empresarial"],
                             key="piloto_modalidad", horizontal=True)
        if modalidad == "Particular":
            aviso('info', 'No necesitas un convenio. La solicitud queda pendiente hasta que administración asigne un espacio.')
        else:
            st.info("Usa un convenio de empresa y una autorización externa activa para el conductor y vehículo elegidos.")
        if st.button("Continuar", type="primary", key="piloto_siguiente_modalidad"):
            borrador["modalidad"] = modalidad
            _cambiar_paso(2)
        return
    if paso == 2:
        modalidad = borrador["modalidad"]
        autorizaciones = []
        vehiculos = [v for v in listar_vehiculos(actor, path=path) if v["estado"] == "activo"]
        if not vehiculos:
            st.info("Aún no tienes vehículos activos. Registra uno aquí y continuarás en este paso.")
        with st.expander("Agregar un vehículo sin salir de la reserva", expanded=not bool(vehiculos)):
            patente = st.text_input("Patente del nuevo vehículo", max_chars=20, key="piloto_nueva_patente")
            if st.button("Guardar vehículo", key="piloto_guardar_vehiculo"):
                resultado = _accion(actor, path, "registrar_vehiculo", [patente.strip().upper()],
                                    lambda **kw: registrar_vehiculo(actor, patente, path=path, **kw))
                if resultado:
                    for campo in ('fecha', 'hora', 'duracion'):
                        if f'piloto_{campo}' in st.session_state:
                            borrador[campo] = st.session_state[f'piloto_{campo}']
                    borrador['vehiculo'] = resultado['id']
                    st.session_state.pop('piloto_vehiculo', None)
                    st.session_state["piloto_mensaje"] = "Vehículo registrado. Continúa con tu horario."
                    st.rerun()
        if vehiculos:
            ids = [v["id"] for v in vehiculos]
            if st.session_state.get("piloto_vehiculo") not in ids:
                st.session_state.pop("piloto_vehiculo", None)
            st.selectbox("Vehículo", ids, key="piloto_vehiculo",
                         index=ids.index(borrador.get('vehiculo')) if borrador.get('vehiculo') in ids else 0,
                         format_func=lambda ident: next(v["patente"] for v in vehiculos if v["id"] == ident))
        if modalidad != "Particular":
            autorizaciones = [a for a in listar_autorizaciones(actor, path=path)
                              if a["estado"] == "active" and a["vehiculo_id"] == st.session_state.get("piloto_vehiculo")]
            if autorizaciones:
                por_id = {a["id"]: a for a in autorizaciones}
                st.selectbox("Autorización de empresa y conductor", list(por_id), key="piloto_autorizacion",
                             index=list(por_id).index(borrador.get('autorizacion')) if borrador.get('autorizacion') in por_id else 0,
                             format_func=lambda ident: f"{por_id[ident]['empresa']} · {por_id[ident]['conductor']} · {por_id[ident]['patente']}")
            else:
                st.warning("Este vehículo no tiene autorización empresarial activa. Solicítala en Convenios empresariales y espera la confirmación externa de administración.")
        left, right = st.columns(2)
        with left:
            st.date_input("Fecha", value=max(date.today(), borrador.get('fecha') or date.today() + timedelta(days=1)), min_value=date.today(), key="piloto_fecha", format='DD/MM/YYYY')
            st.time_input("Hora de inicio", value=borrador.get('hora') or time(9), step=1800, key="piloto_hora")
        with right:
            st.selectbox("Duración", list(range(30, 481, 30)), key="piloto_duracion",
                         index=(borrador.get('duracion') or 30) // 30 - 1,
                         format_func=lambda n: f"{n // 60} h {n % 60:02d} min" if n >= 60 else f"{n} min")
            st.caption("En bloques de 30 minutos · máximo 8 horas en esta vista")
        back, forward = st.columns(2)
        if back.button("Volver", key="piloto_volver_modalidad"):
            _guardar_horario(borrador)
            _cambiar_paso(1)
        if forward.button("Revisar solicitud", type="primary", key="piloto_siguiente_fecha"):
            inicio = datetime.combine(st.session_state["piloto_fecha"], st.session_state["piloto_hora"])
            if not vehiculos:
                st.error("Registra un vehículo activo para continuar.")
            elif modalidad != "Particular" and not autorizaciones:
                st.error("Necesitas una autorización empresarial activa para este vehículo.")
            elif inicio <= datetime.now():
                st.error("Elige una fecha y hora futuras.")
            else:
                _guardar_horario(borrador)
                _cambiar_paso(3)
        return
    inicio = datetime.combine(borrador["fecha"], borrador["hora"])
    termino = inicio + timedelta(minutes=borrador["duracion"])
    vehiculos = {v["id"]: v for v in listar_vehiculos(actor, path=path) if v["estado"] == "activo"}
    vehiculo = vehiculos.get(borrador.get("vehiculo"))
    modalidad = borrador["modalidad"]
    autorizacion = None
    if modalidad != "Particular":
        autorizacion = next((a for a in listar_autorizaciones(actor, path=path)
                             if a["id"] == borrador.get("autorizacion") and a["estado"] == "active"
                             and vehiculo and a["vehiculo_id"] == vehiculo["id"]), None)
    if vehiculo is None or (modalidad != "Particular" and autorizacion is None):
        st.warning("El vehículo o la autorización ya no está disponible. Revisa tus datos antes de continuar.")
        if st.button("Volver a fecha y vehículo"):
            _cambiar_paso(2)
        return
    with tarjeta():
        st.write(f"Modalidad: {modalidad}")
        st.write(f"Vehículo: {vehiculo['patente']}")
        if autorizacion:
            st.write(f"Empresa: {autorizacion['empresa']} · Conductor: {autorizacion['conductor']}")
        st.write(f"Inicio: {inicio:%d/%m/%Y · %H:%M}")
        st.write(f"Término: {termino:%d/%m/%Y · %H:%M}")
        st.write(f"Duración: {borrador['duracion']} minutos")
        st.caption("No se realiza ningún cobro.")
    aviso('info', 'Después de enviar, la solicitud queda pendiente de asignación. Todavía no es una reserva confirmada.')
    back, forward = st.columns(2)
    if back.button("Editar fecha o vehículo", key="piloto_editar_reserva"):
        _cambiar_paso(2)
    if paso == 3:
        if forward.button("Continuar al envío", type="primary", key="piloto_siguiente_revision"):
            _cambiar_paso(4)
        return
    if forward.button("Enviar solicitud", type="primary", key="piloto_enviar"):
        args = [modalidad, vehiculo["id"], inicio.isoformat(), termino.isoformat(),
                autorizacion["id"] if autorizacion else None]
        if autorizacion:
            operacion = lambda **kw: solicitar_reserva(
                actor, autorizacion["convenio_id"], autorizacion["conductor_id"], vehiculo["id"],
                inicio, termino, path=path, **kw)
        else:
            operacion = lambda **kw: solicitar_reserva_particular(
                actor, vehiculo["id"], inicio, termino, path=path, **kw)
        resultado = _accion(actor, path, "solicitar_reserva", args, operacion)
        if resultado:
            st.session_state["piloto_paso"] = 1
            st.session_state.pop('piloto_borrador', None)
            st.session_state["piloto_mensaje"] = (
                "Solicitud enviada: pendiente de asignación. Consulta Mis reservas; "
                "administración debe asignar un estacionamiento antes de confirmar.")
            st.rerun()


def _mis_reservas(actor, path):
    st.caption("Si administración hizo cambios, actualiza la lista para verlos.")
    actualizar('piloto_actualizar')
    filas = [("particular", row) for row in listar_solicitudes_particulares(actor, path=path)]
    filas += [("empresa", row) for row in listar_solicitudes(actor, path=path)]
    filas.sort(key=lambda item: item[1]["creada_en"], reverse=True)
    if not filas:
        vacio("Todavía no tienes solicitudes. Ve a Reservar para comenzar con un vehículo y horario.")
        return
    filas = filtrar_estado(filas, lambda item: _estado_reserva(item[1]), key='piloto_filtro_estado')
    for tipo, row in filas:
        estado = _estado_reserva(row)
        vigente = row["reserva_estado"] == "vigente" and row["estado"] == "confirmed"
        with tarjeta(width=640):
            st.markdown(f"**{texto_plano(row['patente'])}** · {etiqueta(estado)}")
            st.caption("Particular" if tipo == "particular" else f"Convenio · {texto_plano(row['empresa'])}")
            st.markdown(f"{_fecha(row['inicio'])} → {_fecha(row['termino'])}")
            st.markdown(f"Estacionamiento: **{texto_plano(row['estacionamiento_id'] or 'Por asignar')}**")
            if row["estado"] == "pending_assignment":
                motivo = st.text_input("Motivo para cancelar", max_chars=500,
                                       key=f"piloto_motivo_{tipo}_{row['id']}")
                if st.button("Cancelar solicitud", icon=':material/event_busy:', key=f"piloto_cancelar_{tipo}_{row['id']}"):
                    funcion = cancelar_solicitud_particular if tipo == "particular" else cancelar_solicitud
                    resultado = _accion(actor, path, "cancelar_solicitud_" + tipo, [row["id"], motivo],
                                        lambda **kw: funcion(actor, row["id"], motivo, path=path, **kw))
                    if resultado:
                        st.session_state["piloto_mensaje"] = "Solicitud cancelada."
                        st.rerun()
            elif vigente and datetime.fromisoformat(row["termino"]) > datetime.now():
                motivo = st.text_input("Motivo para cerrar la reserva", max_chars=500,
                                       key=f"piloto_motivo_reserva_{tipo}_{row['id']}")
                if st.button("Cancelar reserva", icon=':material/event_busy:', key=f"piloto_cancelar_reserva_{tipo}_{row['id']}"):
                    funcion = cancelar_reserva_particular if tipo == "particular" else cancelar_reserva
                    resultado = _accion(actor, path, "cancelar_reserva_" + tipo, [row["reserva_id"], motivo],
                                        lambda **kw: funcion(actor, row["reserva_id"], motivo, path=path, **kw))
                    if resultado:
                        st.session_state["piloto_mensaje"] = "Reserva cancelada. La liquidación queda pendiente de verificación."
                        st.rerun()
                if tipo == "empresa" and datetime.fromisoformat(row["inicio"]) <= datetime.now():
                    if st.button("Liberar anticipadamente", key=f"piloto_liberar_{row['id']}"):
                        resultado = _accion(actor, path, "liberar_reserva", [row["reserva_id"], motivo],
                                            lambda **kw: liberar_reserva(actor, row["reserva_id"], motivo, path=path, **kw))
                        if resultado:
                            st.session_state["piloto_mensaje"] = "Reserva liberada. La liquidación queda pendiente de verificación."
                            st.rerun()


def _activos(actor, path):
    st.write("Registra tus vehículos para reservar. Para un convenio, también necesitas un conductor activo.")
    columnas = st.grid(columns=2, min_column_width=300)
    with columnas.cell():
        st.subheader("Vehículos")
        with formulario("piloto_crear_vehiculo"):
            patente = st.text_input("Nueva patente", max_chars=20)
            crear = st.form_submit_button("Agregar vehículo", type="primary")
        if crear:
            if _accion(actor, path, "registrar_vehiculo", [patente.strip().upper()],
                       lambda **kw: registrar_vehiculo(actor, patente, path=path, **kw)):
                st.session_state["piloto_mensaje"] = "Vehículo agregado."
                st.rerun()
        vehiculos = listar_vehiculos(actor, path=path)
        if not vehiculos:
            vacio("No hay vehículos. Agrega una patente para comenzar.")
        for row in vehiculos:
            with st.expander(f"{texto_plano(row['patente'])} · {estado_texto(row['estado'])}", icon=':material/directions_car:'):
                with formulario(f"piloto_editar_vehiculo_{row['id']}"):
                    nueva = st.text_input("Patente", value=row["patente"])
                    activo = st.checkbox("Activo", value=row["estado"] == "activo")
                    guardar = st.form_submit_button("Guardar cambios")
                if guardar:
                    estado = "activo" if activo else "inactivo"
                    if _accion(actor, path, "actualizar_vehiculo", [row["id"], nueva, estado],
                               lambda **kw: actualizar_vehiculo(actor, row["id"], patente=nueva,
                                                                   estado=estado, path=path, **kw)):
                        st.session_state["piloto_mensaje"] = "Vehículo actualizado."
                        st.rerun()
    with columnas.cell():
        st.subheader("Conductores")
        with formulario("piloto_crear_conductor"):
            nombre = st.text_input("Nombre del conductor", max_chars=100)
            crear = st.form_submit_button("Agregar conductor", type="primary")
        if crear:
            if _accion(actor, path, "registrar_conductor", [nombre.strip()],
                       lambda **kw: registrar_conductor(actor, nombre, path=path, **kw)):
                st.session_state["piloto_mensaje"] = "Conductor agregado."
                st.rerun()
        conductores = listar_conductores(actor, path=path)
        if not conductores:
            vacio("Aún no hay conductores. Son necesarios para solicitar una autorización empresarial.")
        for row in conductores:
            with st.expander(f"{texto_plano(row['nombre'])} · {estado_texto(row['estado'])}", icon=':material/person:'):
                with formulario(f"piloto_editar_conductor_{row['id']}"):
                    nuevo = st.text_input("Nombre", value=row["nombre"])
                    activo = st.checkbox("Activo", value=row["estado"] == "activo")
                    guardar = st.form_submit_button("Guardar cambios")
                if guardar:
                    estado = "activo" if activo else "inactivo"
                    if _accion(actor, path, "actualizar_conductor", [row["id"], nuevo, estado],
                               lambda **kw: actualizar_conductor(actor, row["id"], nombre=nuevo,
                                                                    estado=estado, path=path, **kw)):
                        st.session_state["piloto_mensaje"] = "Conductor actualizado."
                        st.rerun()


def _convenios(actor, path):
    st.write("La autorización empresarial es distinta de la reserva. Administración registra la confirmación externa de la empresa.")
    convenios = listar_convenios_disponibles(actor, path=path)
    conductores = [d for d in listar_conductores(actor, path=path) if d["estado"] == "activo"]
    vehiculos = [v for v in listar_vehiculos(actor, path=path) if v["estado"] == "activo"]
    if not convenios:
        vacio("No hay convenios vigentes disponibles en este momento.")
    elif not conductores or not vehiculos:
        st.info("Registra un conductor y un vehículo activos en Vehículos y conductores para solicitar autorización.")
    else:
        por_convenio = {c["id"]: c for c in convenios}
        por_conductor = {d["id"]: d for d in conductores}
        por_vehiculo = {v["id"]: v for v in vehiculos}
        with formulario("piloto_solicitar_autorizacion"):
            convenio = st.selectbox("Convenio", list(por_convenio),
                                    format_func=lambda i: f"{por_convenio[i]['empresa']} · {por_convenio[i]['nombre']}")
            conductor = st.selectbox("Conductor", list(por_conductor),
                                     format_func=lambda i: por_conductor[i]["nombre"])
            vehiculo = st.selectbox("Vehículo", list(por_vehiculo),
                                    format_func=lambda i: por_vehiculo[i]["patente"])
            enviar = st.form_submit_button("Solicitar autorización", type="primary")
        if enviar:
            if _accion(actor, path, "solicitar_autorizacion", [convenio, conductor, vehiculo],
                       lambda **kw: solicitar_autorizacion_empresa(actor, convenio, conductor, vehiculo,
                                                                       path=path, **kw)):
                st.session_state["piloto_mensaje"] = "Autorización solicitada. Espera confirmación externa registrada por administración."
                st.rerun()
    st.subheader("Mis autorizaciones")
    autorizaciones = listar_autorizaciones(actor, path=path)
    if not autorizaciones:
        vacio("Todavía no tienes autorizaciones empresariales.")
    for row in autorizaciones:
        with tarjeta(width=640):
            st.markdown(f"**{texto_plano(row['empresa'])} · {texto_plano(row['convenio'])}**")
            st.markdown(etiqueta(estado_texto(row['estado'])))
            st.text(f"{row['conductor']} · {row['patente']}")
            if row["estado"] == "active":
                st.caption("Ya puedes elegir esta autorización al reservar por convenio empresarial.")
