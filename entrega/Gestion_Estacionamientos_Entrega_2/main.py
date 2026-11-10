"""Interfaz del propietario. Ejecutar con: python -m streamlit run main.py."""

import csv
from datetime import date, datetime, time, timedelta
import os
from pathlib import Path
import uuid

import streamlit as st

from src.database import (
    DEFAULT_DB, ROOT, consultar_propietario, inicializar,
    listar_estacionamientos,
)
from src.propietario import TIPOS, ValidacionError, cambiar_disponibilidad_autenticada, registrar_estacionamiento
from src.propietario_b2b import (
    ErrorParticipacion, configurar_participacion_corporativa,
    listar_participacion_corporativa,
)
from src.ui_cliente import mostrar_cliente
from src.ui_administrador import mostrar_administrador

from src.acceso import requerir_usuario

DB_PATH = Path(os.environ.get("ESTACIONAMIENTOS_DB", DEFAULT_DB))

st.set_page_config(page_title="Gestión de estacionamientos", page_icon="🅿️", layout="wide")
inicializar(DB_PATH)
st.title("Gestión de estacionamientos")
usuario = requerir_usuario(DB_PATH)
assert usuario is not None
if usuario['rol'] == 'cliente':
    mostrar_cliente(usuario, DB_PATH)
    st.stop()
if usuario['rol'] == 'administrador':
    mostrar_administrador(usuario, DB_PATH)
    st.stop()
if usuario['rol'] != 'propietario':
    st.stop()
propietario_id = usuario['propietario_id']
st.caption("Módulo del propietario")
st.sidebar.caption("Fechas en hora local · Bloques de 30 minutos")

with st.container():
    if mensaje := st.session_state.pop("mensaje", None):
        st.success(mensaje)
    if resultado := st.session_state.pop("resultado", None):
        if resultado["reubicadas"]:
            st.info("Reservas reubicadas; se conservan su precio y horario.")
            st.dataframe(resultado["reubicadas"], hide_index=True)
        if resultado["canceladas"]:
            st.warning(f"Reservas canceladas. Devolución registrada: ${resultado['reembolso_total']:,} CLP. No se realizaron pagos.")
            st.dataframe(resultado["canceladas"], hide_index=True)

espacios = listar_estacionamientos(propietario_id, DB_PATH)
datos = consultar_propietario(propietario_id, DB_PATH)
registro, corporativo, periodos, historial = st.tabs([
    "Registrar estacionamiento", "Participación corporativa", "Liberar / bloquear", "Historial",
])

with registro:
    st.subheader("Registrar un estacionamiento")
    st.write("El registro vincula el espacio a tu cuenta. No habilita horarios automáticamente.")
    with st.form("registro", clear_on_submit=False):
        identificador = st.text_input("Identificador", placeholder="E01", max_chars=20)
        ubicacion = st.text_input("Ubicación", placeholder="Nivel -1, sector A", max_chars=200)
        tipo = st.selectbox("Tipo", TIPOS)
        registrar = st.form_submit_button("Registrar estacionamiento", type="primary")
    if registrar:
        try:
            nuevo = registrar_estacionamiento(propietario_id, identificador, ubicacion, tipo, path=DB_PATH)
        except ValidacionError as exc:
            st.error(str(exc))
        else:
            st.session_state.mensaje = f"Estacionamiento {nuevo} registrado sin horarios habilitados."
            st.rerun()
    st.subheader("Mis estacionamientos")
    if espacios:
        st.dataframe(espacios, hide_index=True, width="stretch")
    else:
        st.info("Todavía no tienes estacionamientos registrados.")

with corporativo:
    st.subheader("Participación corporativa voluntaria")
    st.write("La adhesión no crea disponibilidad ni cancela reservas existentes. Cada horario debe liberarse por separado y la prioridad del propietario se mantiene.")
    participaciones = listar_participacion_corporativa(usuario['id'], path=DB_PATH)
    if participaciones:
        st.dataframe(participaciones, hide_index=True, width="stretch")
    if not espacios:
        st.info("Registra un estacionamiento antes de configurar su participación.")
    else:
        with st.form("participacion_corporativa"):
            espacio_b2b = st.selectbox("Estacionamiento", [e["identificador"] for e in espacios], key="b2b_espacio")
            estado_b2b = st.selectbox("Participación", ["activa", "inactiva"], key="b2b_estado")
            condiciones_b2b = st.text_area("Condiciones corporativas", max_chars=500)
            guardar_b2b = st.form_submit_button("Guardar participación", type="primary")
        if guardar_b2b:
            firma_b2b = f"{espacio_b2b}|{estado_b2b}|{condiciones_b2b.strip()}"
            claves_b2b = st.session_state.setdefault("participacion_idempotencia", {})
            clave_b2b = claves_b2b.setdefault(firma_b2b, uuid.uuid4().hex)
            try:
                configurar_participacion_corporativa(
                    usuario['id'], espacio_b2b, estado_b2b, condiciones_b2b,
                    path=DB_PATH, idempotency_key=clave_b2b,
                )
            except ErrorParticipacion as exc:
                st.error(str(exc))
            else:
                claves_b2b.pop(firma_b2b, None)
                st.session_state.mensaje = f"Participación {estado_b2b} guardada para {espacio_b2b}."
                st.rerun()

with periodos:
    st.subheader("Liberar o bloquear un período")
    st.write("Liberar permite reservas de clientes. Bloquear reserva el período para el propietario. El término no se incluye en el período.")
    if not espacios:
        st.info("Registra un estacionamiento antes de gestionar sus horarios.")
    else:
        elegido = st.selectbox("Estacionamiento", [e["identificador"] for e in espacios])
        accion = st.radio("Operación", ["Liberar", "Bloquear"], horizontal=True)
        if accion == "Bloquear":
            st.warning("El bloqueo intentará reubicar las reservas afectadas en un espacio del mismo tipo, disponible durante todo el período restante y —para reservas corporativas— con participación voluntaria activa. Si no hay alternativa, las cancelará.")
            st.caption("En reservas corporativas se cobra solo el uso de acceso registrado, redondeado a bloques de 30 minutos, y se registra el saldo no utilizado; las reservas legadas conservan su prorrateo previo. Solo se registra: no se mueve dinero real.")
        with st.form("periodo"):
            izquierda, derecha = st.columns(2)
            manana = date.today() + timedelta(days=1)
            with izquierda:
                fecha_inicio = st.date_input("Fecha de inicio", value=manana, min_value=date.today())
                hora_inicio = st.time_input("Hora de inicio", value=time(9), step=1800)
            with derecha:
                fecha_termino = st.date_input("Fecha de término", value=manana, min_value=date.today())
                hora_termino = st.time_input("Hora de término", value=time(10), step=1800)
            confirmar = True
            if accion == "Bloquear":
                confirmar = st.checkbox("Confirmo el bloqueo y la posible reubicación o cancelación de reservas con devolución registrada.")
            aplicar = st.form_submit_button("Aplicar período", type="primary")
        if aplicar:
            if not confirmar:
                st.error("Confirma las consecuencias del bloqueo antes de aplicarlo.")
            else:
                try:
                    inicio_periodo = datetime.combine(fecha_inicio, hora_inicio)
                    termino_periodo = datetime.combine(fecha_termino, hora_termino)
                    firma = f"{elegido}|{inicio_periodo.isoformat()}|{termino_periodo.isoformat()}|{accion.lower()}"
                    claves = st.session_state.setdefault("periodo_idempotencia", {})
                    clave = claves.setdefault(firma, uuid.uuid4().hex)
                    resultado = cambiar_disponibilidad_autenticada(
                        usuario['id'], elegido, inicio_periodo,
                        termino_periodo, accion.lower(), path=DB_PATH, idempotency_key=clave,
                    )
                except ValidacionError as exc:
                    st.error(str(exc))
                else:
                    claves.pop(firma, None)
                    st.session_state.mensaje = f"Período actualizado: {accion.lower()} {elegido}."
                    st.session_state.resultado = resultado
                    st.rerun()
        st.subheader("Bloques declarados")
        if datos["periodos"]:
            st.dataframe([
                {"Estacionamiento": p["estacionamiento_id"], "Inicio": p["inicio"],
                 "Estado": "Disponible" if p["disponible"] else "Bloqueado"}
                for p in datos["periodos"]
            ], hide_index=True, width="stretch")
        else:
            st.info("Sin períodos declarados: no hay horarios habilitados para reservar.")
        st.subheader("Reservas en mis estacionamientos")
        if datos["reservas"]:
            st.dataframe(datos["reservas"], hide_index=True, width="stretch")
        else:
            st.caption("No hay reservas asignadas a tus estacionamientos.")

with historial:
    st.subheader("Historial de operaciones")
    st.caption("Conserva registros, períodos, origen y destino de reubicaciones, cancelaciones y devoluciones.")
    if datos["historial"]:
        st.dataframe(datos["historial"], hide_index=True, width="stretch")
    else:
        st.info("Aún no hay operaciones registradas.")

with st.expander("Datos históricos del proyecto Hito Evaluativo"):
    st.write("El CSV original contiene observaciones de E01 a E50: 1 = libre y 0 = ocupado por el residente. Son antecedentes históricos, no reservas ni permisos actuales.")
    @st.cache_data
    def leer_historico():
        with (ROOT / "data" / "dataset_estacionamientos.csv").open(encoding="utf-8-sig", newline="") as archivo:
            return list(csv.DictReader(archivo))
    filas = leer_historico()
    espacio_historico = st.selectbox("Identificador histórico", [f"E{i:02}" for i in range(1, 51)])
    st.caption(f"{len(filas)} observaciones por estacionamiento. Muestra de las últimas 12; sin importación a la disponibilidad actual.")
    st.dataframe([
        {"Fecha y hora": fila["FechaHora"], "Disponible históricamente": fila[espacio_historico] == "1"}
        for fila in filas[-12:]
    ], hide_index=True)
