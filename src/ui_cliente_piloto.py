"""Piloto de experiencia cliente: navegación y reservas sin cambiar reglas de negocio."""
from datetime import date, datetime, time, timedelta
import json
import os
from pathlib import Path
import uuid

import streamlit as st
from src.database import DEFAULT_DB
from src.usuarios import obtener_usuario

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
ESTADOS = {
    "pending_assignment": "Pendiente de asignación", "confirmed": "Confirmada",
    "cancelled": "Cancelada", "completed": "Finalizada", "rejected": "Rechazada",
    "pending": "Pendiente de confirmación empresarial", "active": "Activa",
    "revoked": "Revocada", "expired": "Vencida",
}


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
    return ESTADOS.get(row["estado"], "Estado en revisión")


def _accion(actor, path, nombre, argumentos, operacion):
    """Retiene la clave ante errores y la descarta tras una escritura correcta."""
    firma = json.dumps([actor, nombre, argumentos], default=str, ensure_ascii=False)
    claves = st.session_state.setdefault("piloto_idempotencia", {})
    clave = claves.setdefault(firma, uuid.uuid4().hex)
    try:
        resultado = operacion(idempotency_key=clave)
    except ErrorCliente as exc:
        st.error(str(exc))
        return None
    claves.pop(firma, None)
    return resultado


def _mensaje():
    if mensaje := st.session_state.pop("piloto_mensaje", None):
        st.success(mensaje)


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
    st.caption("ESTACIONAMIENTOS  /  ESPACIO CLIENTE")
    st.title(pagina)
    _mensaje()
    actor = usuario["id"]
    if pagina == "Inicio":
        particulares = listar_solicitudes_particulares(actor, path=path)
        empresas = listar_solicitudes(actor, path=path)
        pendientes = sum(row["estado"] == "pending_assignment" for row in particulares + empresas)
        confirmadas = sum(row["estado"] == "confirmed" and row["reserva_estado"] == "vigente" for row in particulares + empresas)
        st.write(f"Hola, {usuario['nombre']}. Tus solicitudes y reservas en un solo lugar.")
        a, b = st.columns(2)
        a.metric("Pendientes de asignación", pendientes)
        b.metric("Reservas confirmadas vigentes", confirmadas)
        st.info("Solicitar no confirma un estacionamiento. Administración debe asignar un espacio antes de que la reserva quede confirmada.")
        st.write("Usa Reservar para crear una solicitud; Mis reservas para consultar su estado y actualizar la vista.")
    elif pagina == "Reservar":
        _reservar(actor, path)
    elif pagina == "Mis reservas":
        _mis_reservas(actor, path)
    elif pagina == "Vehículos y conductores":
        _activos(actor, path)
    else:
        _convenios(actor, path)


def _reservar(actor, path):
    paso = st.session_state.get("piloto_paso", 1)
    borrador = st.session_state.setdefault("piloto_borrador", {})
    st.markdown(f"Paso {paso} de 4")
    st.progress(paso / 4, text=f"Paso {paso} de 4 · " + (
        "Modalidad", "Fecha y vehículo", "Revisar solicitud", "Enviar solicitud"
    )[paso - 1])
    st.caption("Puedes volver a los pasos anteriores sin perder la fecha ni el vehículo elegido.")
    if paso == 1:
        st.subheader("Nueva reserva particular")
        st.caption("La reserva particular es el flujo principal. La modalidad empresarial es una ampliación por convenio.")
        if "piloto_modalidad" not in st.session_state and "modalidad" in borrador:
            st.session_state["piloto_modalidad"] = borrador["modalidad"]
        modalidad = st.radio("Modalidad", ["Particular", "Por convenio empresarial"],
                             key="piloto_modalidad", horizontal=True)
        if modalidad == "Particular":
            st.info("Reserva con tu vehículo, sin convenio. Queda pendiente hasta que administración asigne un espacio.")
        else:
            st.info("Usa un convenio de empresa y una autorización externa activa para el conductor y vehículo elegidos.")
        if st.button("Continuar", type="primary", key="piloto_siguiente_modalidad"):
            borrador["modalidad"] = modalidad
            _cambiar_paso(2)
        return
    if paso == 2:
        st.subheader("Fecha y vehículo")
        modalidad = borrador["modalidad"]
        autorizaciones = []
        for campo in ("vehiculo", "autorizacion", "fecha", "hora", "duracion"):
            if f"piloto_{campo}" not in st.session_state and campo in borrador:
                st.session_state[f"piloto_{campo}"] = borrador[campo]
        vehiculos = [v for v in listar_vehiculos(actor, path=path) if v["estado"] == "activo"]
        if not vehiculos:
            st.info("Aún no tienes vehículos activos. Registra uno aquí y continuarás en este paso.")
        with st.expander("Agregar un vehículo sin salir de la reserva", expanded=not bool(vehiculos)):
            patente = st.text_input("Patente del nuevo vehículo", max_chars=20, key="piloto_nueva_patente")
            if st.button("Guardar vehículo", key="piloto_guardar_vehiculo"):
                resultado = _accion(actor, path, "registrar_vehiculo", [patente.strip().upper()],
                                    lambda **kw: registrar_vehiculo(actor, patente, path=path, **kw))
                if resultado:
                    st.session_state["piloto_vehiculo"] = resultado["id"]
                    st.session_state["piloto_mensaje"] = "Vehículo registrado. Continúa con tu horario."
                    st.rerun()
        if vehiculos:
            ids = [v["id"] for v in vehiculos]
            if st.session_state.get("piloto_vehiculo") not in ids:
                st.session_state.pop("piloto_vehiculo", None)
            st.selectbox("Vehículo", ids, key="piloto_vehiculo",
                         format_func=lambda ident: next(v["patente"] for v in vehiculos if v["id"] == ident))
        if modalidad != "Particular":
            autorizaciones = [a for a in listar_autorizaciones(actor, path=path)
                              if a["estado"] == "active" and a["vehiculo_id"] == st.session_state.get("piloto_vehiculo")]
            if autorizaciones:
                por_id = {a["id"]: a for a in autorizaciones}
                st.selectbox("Autorización de empresa y conductor", list(por_id), key="piloto_autorizacion",
                             format_func=lambda ident: f"{por_id[ident]['empresa']} · {por_id[ident]['conductor']} · {por_id[ident]['patente']}")
            else:
                st.warning("Este vehículo no tiene autorización empresarial activa. Solicítala en Convenios empresariales y espera la confirmación externa de administración.")
        left, right = st.columns(2)
        with left:
            st.date_input("Fecha", value=date.today() + timedelta(days=1), min_value=date.today(), key="piloto_fecha")
            st.time_input("Hora de inicio", value=time(9), step=1800, key="piloto_hora")
        with right:
            st.selectbox("Duración", list(range(30, 481, 30)), key="piloto_duracion",
                         format_func=lambda n: f"{n // 60} h {n % 60:02d} min" if n >= 60 else f"{n} min")
            st.caption("En bloques de 30 minutos · máximo 8 horas en esta vista")
        back, forward = st.columns(2)
        if back.button("Volver", key="piloto_volver_modalidad"):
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
                borrador.update({campo: st.session_state.get(f"piloto_{campo}") for campo in
                                 ("vehiculo", "autorizacion", "fecha", "hora", "duracion")})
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
    st.subheader("Revisar solicitud" if paso == 3 else "Enviar solicitud")
    with st.container(border=True):
        st.write(f"Modalidad: {modalidad}")
        st.write(f"Vehículo: {vehiculo['patente']}")
        if autorizacion:
            st.write(f"Empresa: {autorizacion['empresa']} · Conductor: {autorizacion['conductor']}")
        st.write(f"Inicio: {inicio:%d/%m/%Y · %H:%M}")
        st.write(f"Término: {termino:%d/%m/%Y · %H:%M}")
        st.write(f"Duración: {borrador['duracion']} minutos")
        st.caption("No se muestra precio estimado: la tarifa del servicio aún es provisional y no está verificada. No hay cobro real.")
        st.info("Estado después de solicitar: pendiente de asignación. Administración debe asignar un estacionamiento para confirmar la reserva.")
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
            st.session_state["piloto_mensaje"] = (
                "Solicitud enviada: pendiente de asignación. Consulta Mis reservas; "
                "administración debe asignar un estacionamiento antes de confirmar.")
            st.rerun()


def _mis_reservas(actor, path):
    st.caption("La lista se consulta de nuevo en cada interacción. Si otra sesión hizo cambios, pulsa Actualizar estados.")
    if st.button("Actualizar estados", key="piloto_actualizar"):
        st.rerun()
    filas = [("particular", row) for row in listar_solicitudes_particulares(actor, path=path)]
    filas += [("empresa", row) for row in listar_solicitudes(actor, path=path)]
    filas.sort(key=lambda item: item[1]["creada_en"], reverse=True)
    if not filas:
        st.info("Todavía no tienes solicitudes. Ve a Reservar para comenzar con un vehículo y horario.")
        return
    for tipo, row in filas:
        estado = _estado_reserva(row)
        vigente = row["reserva_estado"] == "vigente" and row["estado"] == "confirmed"
        with st.container(border=True):
            st.markdown(f"### {row['patente']} · {estado}")
            st.caption("Particular" if tipo == "particular" else f"Convenio · {row['empresa']}")
            st.write(f"{_fecha(row['inicio'])} → {_fecha(row['termino'])}")
            st.write(f"Estacionamiento: {row['estacionamiento_id'] or 'Por asignar'}")
            if row["estado"] == "pending_assignment":
                motivo = st.text_input("Motivo para cancelar", max_chars=500,
                                       key=f"piloto_motivo_{tipo}_{row['id']}")
                if st.button("Cancelar solicitud", key=f"piloto_cancelar_{tipo}_{row['id']}"):
                    funcion = cancelar_solicitud_particular if tipo == "particular" else cancelar_solicitud
                    resultado = _accion(actor, path, "cancelar_solicitud_" + tipo, [row["id"], motivo],
                                        lambda **kw: funcion(actor, row["id"], motivo, path=path, **kw))
                    if resultado:
                        st.session_state["piloto_mensaje"] = "Solicitud cancelada."
                        st.rerun()
            elif vigente and datetime.fromisoformat(row["termino"]) > datetime.now():
                motivo = st.text_input("Motivo para cerrar la reserva", max_chars=500,
                                       key=f"piloto_motivo_reserva_{tipo}_{row['id']}")
                if st.button("Cancelar reserva", key=f"piloto_cancelar_reserva_{tipo}_{row['id']}"):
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
    a, b = st.columns(2)
    with a:
        st.subheader("Vehículos")
        with st.form("piloto_crear_vehiculo"):
            patente = st.text_input("Nueva patente", max_chars=20)
            crear = st.form_submit_button("Agregar vehículo", type="primary")
        if crear:
            if _accion(actor, path, "registrar_vehiculo", [patente.strip().upper()],
                       lambda **kw: registrar_vehiculo(actor, patente, path=path, **kw)):
                st.session_state["piloto_mensaje"] = "Vehículo agregado."
                st.rerun()
        vehiculos = listar_vehiculos(actor, path=path)
        if not vehiculos:
            st.info("No hay vehículos. Agrega una patente para comenzar.")
        for row in vehiculos:
            with st.expander(f"{row['patente']} · {row['estado']}"):
                with st.form(f"piloto_editar_vehiculo_{row['id']}"):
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
    with b:
        st.subheader("Conductores")
        with st.form("piloto_crear_conductor"):
            nombre = st.text_input("Nombre del conductor", max_chars=100)
            crear = st.form_submit_button("Agregar conductor", type="primary")
        if crear:
            if _accion(actor, path, "registrar_conductor", [nombre.strip()],
                       lambda **kw: registrar_conductor(actor, nombre, path=path, **kw)):
                st.session_state["piloto_mensaje"] = "Conductor agregado."
                st.rerun()
        conductores = listar_conductores(actor, path=path)
        if not conductores:
            st.info("Aún no hay conductores. Son necesarios para solicitar una autorización empresarial.")
        for row in conductores:
            with st.expander(f"{row['nombre']} · {row['estado']}"):
                with st.form(f"piloto_editar_conductor_{row['id']}"):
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
        st.info("No hay convenios vigentes disponibles en este momento.")
    elif not conductores or not vehiculos:
        st.info("Registra un conductor y un vehículo activos en Vehículos y conductores para solicitar autorización.")
    else:
        por_convenio = {c["id"]: c for c in convenios}
        por_conductor = {d["id"]: d for d in conductores}
        por_vehiculo = {v["id"]: v for v in vehiculos}
        with st.form("piloto_solicitar_autorizacion"):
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
        st.info("Todavía no tienes autorizaciones empresariales.")
    for row in autorizaciones:
        with st.container(border=True):
            st.markdown(f"**{row['empresa']} · {row['convenio']}**")
            st.write(f"{row['conductor']} · {row['patente']} · {ESTADOS.get(row['estado'], 'En revisión')}")
            if row["estado"] == "active":
                st.caption("Ya puedes elegir esta autorización al reservar por convenio empresarial.")
