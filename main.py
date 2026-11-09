"""Interfaz del propietario. Ejecutar con: python -m streamlit run main.py."""

import os
from pathlib import Path

import streamlit as st

from src.database import DEFAULT_DB, inicializar
from src.ui_cliente_piloto import PAGINAS
from src.ui_administrador import mostrar_administrador
from src.ui_propietario import mostrar_propietario

from src.acceso import requerir_usuario

DB_PATH = Path(os.environ.get("ESTACIONAMIENTOS_DB", DEFAULT_DB))

st.set_page_config(page_title="Gestión de estacionamientos", page_icon="🅿️", layout="wide")
inicializar(DB_PATH)
if 'usuario_id' not in st.session_state:
    st.title("Estacionamientos")
usuario = requerir_usuario(DB_PATH)
assert usuario is not None
if usuario['rol'] == 'cliente':
    archivos = ("inicio", "reservar", "mis_reservas", "activos", "convenios")
    paginas = [st.Page(
        f"src/pages_cliente/{archivo}.py",
        title=nombre, url_path=f"cliente-{archivo}",
        default=indice == 0,
    ) for indice, (nombre, archivo) in enumerate(zip(PAGINAS, archivos))]
    st.navigation(paginas, position="sidebar").run()
    st.stop()
st.title("Gestión de estacionamientos")
if usuario['rol'] == 'administrador':
    mostrar_administrador(usuario, DB_PATH)
    st.stop()
if usuario['rol'] != 'propietario':
    st.stop()
mostrar_propietario(usuario, DB_PATH)
