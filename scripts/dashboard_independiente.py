"""Acceso autenticado a dashboard sin depender del menú de main.py.

Ejecutar con ESTACIONAMIENTOS_DB apuntando a la base demo independiente.
"""
import os
from pathlib import Path
import sys

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.database import DEFAULT_DB
from src.usuarios import autenticar, obtener_usuario
from src.dashboard_analitico import dashboard
from src.ui_comun import MARCA, ROLES, aviso, encabezado, estilos_producto

st.set_page_config(page_title=f"Analítica — {MARCA}", layout="wide")
estilos_producto()
encabezado("Analítica", "Dashboard operacional y económico de los estacionamientos autorizados.", contexto=MARCA)

ruta = os.environ.get("ESTACIONAMIENTOS_DB")
if not ruta:
    aviso("error", "Define ESTACIONAMIENTOS_DB con la ruta de una base SQLite independiente.")
    st.stop()
db_path = Path(ruta).expanduser()
if not db_path.is_file() or db_path.resolve() == DEFAULT_DB.resolve():
    aviso("error", "La base debe existir y ser independiente de la base operativa.")
    st.stop()

user_id = st.session_state.get("dashboard_user_id")
identity = obtener_usuario(user_id, path=db_path) if user_id is not None else None
if identity is None:
    st.session_state.pop("dashboard_user_id", None)
    with st.form("dashboard_login"):
        username = st.text_input("Usuario")
        password = st.text_input("Contraseña", type="password")
        submit = st.form_submit_button("Iniciar sesión")
    if submit:
        identity = autenticar(username, password, path=db_path)
        if identity and identity["rol"] in ("administrador", "propietario"):
            st.session_state["dashboard_user_id"] = identity["id"]
            st.rerun()
        elif identity:
            aviso("error", "El dashboard está disponible para administración y propietarios.")
        else:
            aviso("error", "Credenciales inválidas.")
    st.stop()

if identity["rol"] not in ("administrador", "propietario"):
    st.session_state.pop("dashboard_user_id", None)
    aviso("error", "Rol sin permiso para consultar el dashboard.")
    st.stop()

col, action = st.columns([5, 1])
col.caption(f"Sesión: {identity['nombre']} · {ROLES.get(identity['rol'], identity['rol'])}")
if action.button("Cerrar sesión"):
    st.session_state.pop("dashboard_user_id", None)
    st.rerun()


def identidad_vigente(path=db_path):
    actor = st.session_state.get('dashboard_user_id')
    return obtener_usuario(actor, path=path) if actor is not None else None


dashboard(db_path, identity, identidad_vigente)
