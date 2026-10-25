"""Pantallas de acceso y sesión de Streamlit para el prototipo local."""

import sqlite3
import time
import streamlit as st

from src.usuarios import UsuarioError, autenticar, obtener_usuario, registrar_cuenta


def _cerrar_sesion():
    # Incluye formularios, resultados y mensajes del propietario anterior.
    st.session_state.clear()


def _iniciar_sesion(path):
    if time.monotonic() < st.session_state.get('acceso_esperar_hasta', 0):
        st.session_state['acceso_error'] = 'Espera 30 segundos antes de volver a intentar.'
        return
    identidad = autenticar(st.session_state.get('login_usuario', ''),
                           st.session_state.get('login_clave', ''), path=path)
    st.session_state['login_clave'] = ''
    if identidad is None:
        intentos = st.session_state.get('acceso_intentos', 0) + 1
        st.session_state['acceso_intentos'] = intentos
        if intentos >= 5:
            st.session_state['acceso_esperar_hasta'] = time.monotonic() + 30
            st.session_state['acceso_intentos'] = 0
        st.session_state['acceso_error'] = 'Usuario o contraseña incorrectos.'
        return
    _cerrar_sesion()
    st.session_state['usuario_id'] = identidad['id']


def _registrar(path):
    clave = st.session_state.get('registro_clave', '')
    confirmacion = st.session_state.get('registro_confirmacion', '')
    st.session_state['registro_clave'] = ''
    st.session_state['registro_confirmacion'] = ''
    if clave != confirmacion:
        st.session_state['acceso_error'] = 'Las contraseñas no coinciden.'
        return
    try:
        registrar_cuenta(st.session_state.get('registro_nombre', ''),
                         st.session_state.get('registro_usuario', ''), clave,
                         st.session_state.get('registro_rol', 'propietario'), path=path)
    except UsuarioError as exc:
        st.session_state['acceso_error'] = str(exc)
    except sqlite3.Error:
        st.session_state['acceso_error'] = 'No pudimos guardar la cuenta. Inténtalo nuevamente.'
    else:
        _cerrar_sesion()
        st.session_state['acceso_exito'] = 'Cuenta creada. Inicia sesión con tu usuario y contraseña.'


def requerir_usuario(path):
    """Detiene la pantalla sin sesión; devuelve identidad revalidada con la base."""
    usuario_id = st.session_state.get('usuario_id')
    usuario = obtener_usuario(usuario_id, path=path) if usuario_id is not None else None
    if usuario is None and usuario_id is not None:
        _cerrar_sesion()
    if usuario is not None:
        st.sidebar.header(usuario['nombre'])
        st.sidebar.caption(f"Usuario: {usuario['nombre_usuario']} · Rol: {usuario['rol']}")
        st.sidebar.button('Cerrar sesión', on_click=_cerrar_sesion, key='cerrar_sesion')
        return usuario

    st.caption('Ingresa con tu cuenta para acceder a tus funciones.')
    entrar, crear = st.tabs(['Iniciar sesión', 'Crear cuenta'])
    with entrar:
        with st.form('login'):
            st.text_input('Usuario', key='login_usuario', max_chars=40)
            st.text_input('Contraseña', type='password', key='login_clave', max_chars=128)
            st.form_submit_button('Ingresar', on_click=_iniciar_sesion, args=(path,), type='primary')
    with crear:
        st.write('Crea tu cuenta de propietario o cliente. Cada propietario comienza sin estacionamientos registrados.')
        with st.form('crear_cuenta'):
            st.text_input('Nombre', key='registro_nombre', max_chars=100)
            st.text_input('Nombre de usuario', key='registro_usuario', max_chars=40,
                          help='Entre 3 y 40 caracteres: letras, números, punto, guion o guion bajo.')
            st.selectbox('Tipo de cuenta', ['propietario', 'cliente'], key='registro_rol')
            st.text_input('Contraseña nueva', type='password', key='registro_clave', max_chars=128,
                          help='Entre 12 y 128 caracteres.')
            st.text_input('Repetir contraseña', type='password', key='registro_confirmacion', max_chars=128)
            st.form_submit_button('Crear cuenta', on_click=_registrar, args=(path,), type='primary')
    if mensaje := st.session_state.pop('acceso_error', None):
        st.error(mensaje)
    if mensaje := st.session_state.pop('acceso_exito', None):
        st.success(mensaje)
    st.stop()
