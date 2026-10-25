"""Interfaz del propietario. Ejecutar con: python -m streamlit run main.py."""

import csv
from datetime import date, datetime, time, timedelta
import os
from pathlib import Path

import streamlit as st

from src.database import (
    DEFAULT_DB, ROOT, consultar_propietario, inicializar,
    listar_estacionamientos, listar_propietarios,
)
from src.propietario import TIPOS, ValidacionError, cambiar_disponibilidad, registrar_estacionamiento

DB_PATH = Path(os.environ.get("ESTACIONAMIENTOS_DB", DEFAULT_DB))

st.set_page_config(page_title="Gestión de estacionamientos", page_icon="🅿️", layout="wide")
inicializar(DB_PATH)
st.title("Gestión de estacionamientos")
st.caption("Módulo del propietario")
st.sidebar.header("Propietario")
propietarios = listar_propietarios(DB_PATH)
por_id = {p["id"]: p["nombre"] for p in propietarios}
propietario_id = st.sidebar.selectbox("Propietario de demostración", por_id, format_func=por_id.get)
st.sidebar.warning("Modo demostración: este selector no es un inicio de sesión ni protege el acceso.")
st.sidebar.caption("SQLite local · Fechas en hora local · Bloques de 30 minutos")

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
registro, periodos, historial = st.tabs(["Registrar estacionamiento", "Liberar / bloquear", "Historial"])

with registro:
    st.subheader("Registrar un estacionamiento")
    st.write("El registro vincula el espacio al propietario seleccionado. No habilita horarios automáticamente.")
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

with periodos:
    st.subheader("Liberar o bloquear un período")
    st.write("Liberar permite reservas de clientes. Bloquear reserva el período para el propietario. El término no se incluye en el período.")
    if not espacios:
        st.info("Registra un estacionamiento antes de gestionar sus horarios.")
    else:
        elegido = st.selectbox("Estacionamiento", [e["identificador"] for e in espacios])
        accion = st.radio("Operación", ["Liberar", "Bloquear"], horizontal=True)
        if accion == "Bloquear":
            st.warning("El bloqueo intentará reubicar las reservas afectadas en espacios del mismo tipo y disponibles durante todo el tiempo restante. Si no hay alternativa, las cancelará.")
            st.caption("Devolución: total antes del inicio; proporcional al tiempo restante si comenzó, redondeada al peso más cercano. Solo se registra: no se mueve dinero real.")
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
                    resultado = cambiar_disponibilidad(
                        propietario_id, elegido, datetime.combine(fecha_inicio, hora_inicio),
                        datetime.combine(fecha_termino, hora_termino), accion.lower(), path=DB_PATH,
                    )
                except ValidacionError as exc:
                    st.error(str(exc))
                else:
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
