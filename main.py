"""Entrada Streamlit: autentica y monta únicamente las vistas del rol actual."""

import os
from pathlib import Path

import streamlit as st

from src.database import DEFAULT_DB, inicializar
from src.ui_cliente_piloto import PAGINAS
from src.ui_administrador import mostrar_administrador
from src.ui_propietario import mostrar_propietario

from src.acceso import mostrar_cuenta, requerir_usuario
from src.ui_comun import MARCA

DB_PATH = Path(os.environ.get("ESTACIONAMIENTOS_DB", DEFAULT_DB))

st.set_page_config(page_title=MARCA, page_icon=":material/local_parking:", layout="wide")
inicializar(DB_PATH)
usuario = requerir_usuario(DB_PATH)
assert usuario is not None
inicio_nuevo = st.session_state.pop('acceso_nuevo_inicio', False)
if usuario['rol'] == 'cliente':
    archivos = ("inicio", "reservar", "mis_reservas", "activos", "convenios")
    iconos = ('home', 'event_available', 'calendar_month', 'directions_car', 'handshake')
    paginas = [st.Page(
        f"src/pages_cliente/{archivo}.py",
        title=nombre, icon=f':material/{iconos[indice]}:', url_path=f"cliente-{archivo}",
        default=indice == 0,
    ) for indice, (nombre, archivo) in enumerate(zip(PAGINAS, archivos))]
    activa = st.navigation(paginas, position='top')
    if inicio_nuevo and activa.url_path:
        st.switch_page(paginas[0])
    mostrar_cuenta(usuario, DB_PATH, lateral=False)
    activa.run()
    st.stop()
mostrar_cuenta(usuario, DB_PATH, lateral=True)
if usuario['rol'] == 'administrador':
    mostrar_administrador(usuario, DB_PATH)
    st.stop()
if usuario['rol'] != 'propietario':
    st.stop()
mostrar_propietario(usuario, DB_PATH)
