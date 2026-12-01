"""Entrada Streamlit: autentica y monta únicamente las vistas del rol actual."""

import os
from pathlib import Path

import streamlit as st

from src.database import DEFAULT_DB, inicializar
from src.ui_cliente_piloto import PAGINAS
from src.ui_administrador import mostrar_administrador
from src.ui_propietario import mostrar_propietario

from src.acceso import cuentas_de_desarrollo, identidad_actual, mostrar_acceso, mostrar_cuenta, mostrar_mensajes
from src.ui_comun import MARCA, ROLES, barra_marca, estilos_producto

DB_PATH = Path(os.environ.get("ESTACIONAMIENTOS_DB", DEFAULT_DB))

inicializar(DB_PATH)
cuentas = cuentas_de_desarrollo(DB_PATH)
usuario = identidad_actual(DB_PATH, cuentas)
inicio_nuevo = st.session_state.pop('acceso_nuevo_inicio', False)
rol = usuario['rol'] if usuario else None
gestor = rol in ('administrador', 'propietario')
st.set_page_config(page_title=MARCA, page_icon=':material/local_parking:', layout='wide',
                   initial_sidebar_state='auto' if gestor else 'collapsed')
archivos = ('inicio', 'reservar', 'mis_reservas', 'activos', 'convenios')
iconos = ('home', 'event_available', 'calendar_month', 'directions_car', 'handshake')
paginas = [st.Page(f'src/pages_cliente/{archivo}.py', title=nombre,
                   icon=f':material/{icono}:', url_path=f'cliente-{archivo}', default=indice == 0)
           for indice, (archivo, nombre, icono) in enumerate(zip(archivos, PAGINAS, iconos, strict=True))]
# Enviar siempre una navegación explícita: omitirla dejaba enlaces de cliente en el frontend.
# Las rutas son alias conocidos; la vista cliente se ejecuta exclusivamente bajo el guard de rol.
activa = st.navigation(paginas, position='hidden')
if activa.url_path and (inicio_nuevo or rol != 'cliente'):
    st.switch_page(paginas[0])

estilos_producto()
generacion = st.session_state.get('acceso_generacion', 0)
layout = 'layout_gestion' if gestor else 'layout_sin_lateral'
with st.container(key=f'identidad_{generacion}'), st.container(key=layout):
    if usuario is None:
        mostrar_acceso(DB_PATH, cuentas)
    else:
        with st.container(key='producto_cabecera'):
            with st.container(horizontal=True, horizontal_alignment='distribute', vertical_alignment='center'):
                barra_marca(f"Espacio {ROLES[usuario['rol']].lower()}", usuario['nombre_usuario'])
                with st.container(width='content', horizontal=True, vertical_alignment='center', gap='small'):
                    mostrar_cuenta(usuario, DB_PATH, cuentas)
            if rol == 'cliente':
                with st.container(key='cliente_enlaces', horizontal=True, gap='small'):
                    for pagina in paginas:
                        with st.container(width='content', key='cliente_actual' if pagina == activa else None):
                            st.page_link(pagina, label=pagina.title, icon=pagina.icon)
        mostrar_mensajes()
        if rol == 'cliente':
            activa.run()
        elif rol == 'administrador':
            mostrar_administrador(usuario, DB_PATH)
        elif rol == 'propietario':
            mostrar_propietario(usuario, DB_PATH)
