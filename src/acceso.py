"""Pantallas de acceso y sesión de Streamlit para el prototipo local."""

import os
import sqlite3
import time
import streamlit as st

from src.usuarios import UsuarioError, autenticar, obtener_usuario, registrar_cuenta
from src.modo_desarrollo import FLAG, cuentas_designadas, permitido
from src.ui_comun import MARCA, ROLES, aviso, encabezado, formulario, texto_plano


def _cerrar_sesion():
    # Incluye formularios, resultados y mensajes del propietario anterior.
    st.session_state.clear()


def _iniciar_sesion(path, *, desarrollo=False):
    clave_widget = 'dev_clave' if desarrollo else 'login_clave'
    clave = st.session_state.get(clave_widget, '')
    st.session_state[clave_widget] = ''
    if time.monotonic() < st.session_state.get('acceso_esperar_hasta', 0):
        st.session_state['acceso_error'] = 'Espera 30 segundos antes de volver a intentar.'
        return
    cuenta = None
    if desarrollo:
        cuentas = _cuentas_de_desarrollo(path)
        cuenta = cuentas.get(st.session_state.get('dev_usuario')) if cuentas is not None else None
        if cuenta is None:
            st.session_state['acceso_error'] = 'Selecciona una cuenta de prueba disponible.'
            return
    nombre_usuario = cuenta['nombre_usuario'] if cuenta else st.session_state.get('login_usuario', '')
    identidad = autenticar(nombre_usuario, clave, path=path)
    if identidad and cuenta and (identidad['id'], identidad['rol']) != (cuenta['id'], cuenta['rol']):
        identidad = None
    if identidad is None:
        intentos = st.session_state.get('acceso_intentos', 0) + 1
        st.session_state['acceso_intentos'] = intentos
        if intentos >= 5:
            st.session_state['acceso_esperar_hasta'] = time.monotonic() + 30
            st.session_state['acceso_intentos'] = 0
        st.session_state['acceso_error'] = 'Usuario o contraseña incorrectos.'
        return
    cambiar_identidad = st.session_state.get('usuario_id') not in (None, identidad['id'])
    _cerrar_sesion()
    st.session_state['usuario_id'] = identidad['id']
    st.session_state['usuario_rol'] = identidad['rol']
    if cambiar_identidad:
        st.session_state['acceso_nuevo_inicio'] = True


def _cuentas_de_desarrollo(path):
    flag = os.environ.get(FLAG)
    if flag != '1' or not permitido(path, flag=flag, bind=st.get_option('server.address'),
                                    url=st.context.url, headers=st.context.headers,
                                    ip=st.context.ip_address):
        return None
    try:
        return {cuenta['id']: cuenta for cuenta in cuentas_designadas(path)}
    except (OSError, ValueError, sqlite3.Error):
        return None


def _selector_local(path, cuentas, usuario=None):
    if cuentas is None:
        return
    st.badge('Developer Mode · Solo local', icon=':material/construction:', color='orange')
    if not cuentas:
        st.caption('No hay cuentas designadas. Consulta la preparación local en el README.')
        return
    with formulario('dev_acceso', width='stretch'):
        st.selectbox('Cuenta de prueba', cuentas, index=None, placeholder='Selecciona una cuenta', key='dev_usuario',
                     format_func=lambda uid: f"{ROLES[cuentas[uid]['rol']]} · {cuentas[uid]['nombre_usuario']}")
        st.text_input('Contraseña de la cuenta de prueba', type='password', key='dev_clave', max_chars=128)
        if usuario:
            st.caption('Tu sesión actual solo se reemplaza si las credenciales son válidas.')
        st.form_submit_button('Validar cuenta', on_click=_iniciar_sesion, args=(path,),
                              kwargs={'desarrollo': True}, icon=':material/login:')


def _mostrar_mensajes():
    if mensaje := st.session_state.pop('acceso_error', None):
        aviso('error', mensaje)
    if mensaje := st.session_state.pop('acceso_exito', None):
        aviso('success', mensaje)


def mostrar_cuenta(usuario, path, *, lateral):
    destino = st.sidebar if lateral else st.container(horizontal=True, horizontal_alignment='right', vertical_alignment='center')
    cuentas = _cuentas_de_desarrollo(path)
    with destino:
        if cuentas is not None:
            st.badge('Desarrollo local', color='orange', icon=':material/construction:')
        st.caption(f"Cuenta activa: {texto_plano(usuario['nombre_usuario'])} · {ROLES[usuario['rol']]}")
        with st.popover('Mi perfil', icon=':material/account_circle:'):
            st.text(usuario['nombre'])
            st.caption(f"Usuario: {texto_plano(usuario['nombre_usuario'])} · {ROLES[usuario['rol']]}")
            st.button('Cerrar sesión', on_click=_cerrar_sesion, key='cerrar_sesion', icon=':material/logout:')
            _selector_local(path, cuentas, usuario)
        _mostrar_mensajes()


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
        rol_anterior = st.session_state.get('usuario_rol')
        if rol_anterior is not None and rol_anterior != usuario['rol']:
            _cerrar_sesion()
            st.session_state['usuario_id'] = usuario_id
            st.session_state['acceso_nuevo_inicio'] = True
        st.session_state['usuario_rol'] = usuario['rol']
        return usuario

    with st.container(horizontal=True, horizontal_alignment='center'):
        with st.container(width=440):
            _mostrar_acceso(path)
    st.stop()


def _mostrar_acceso(path):
    encabezado(MARCA, 'Solicita una reserva o gestiona tus estacionamientos desde tu cuenta.')
    _mostrar_mensajes()
    entrar, crear = st.tabs(['Iniciar sesión', 'Crear cuenta'])
    with entrar:
        with formulario('login', width='stretch'):
            st.text_input('Usuario', key='login_usuario', max_chars=40)
            st.text_input('Contraseña', type='password', key='login_clave', max_chars=128)
            st.form_submit_button('Ingresar', on_click=_iniciar_sesion, args=(path,), type='primary', icon=':material/login:')
    with crear:
        st.write('Crea tu cuenta de propietario o cliente. Cada propietario comienza sin estacionamientos registrados.')
        with formulario('crear_cuenta', width='stretch'):
            st.text_input('Nombre', key='registro_nombre', max_chars=100)
            st.text_input('Nombre de usuario', key='registro_usuario', max_chars=40,
                          help='Entre 3 y 40 caracteres: letras, números, punto, guion o guion bajo.')
            st.selectbox('Tipo de cuenta', ['propietario', 'cliente'], key='registro_rol')
            st.text_input('Contraseña nueva', type='password', key='registro_clave', max_chars=128,
                          help='Entre 12 y 128 caracteres.')
            st.text_input('Repetir contraseña', type='password', key='registro_confirmacion', max_chars=128)
            st.form_submit_button('Crear cuenta', on_click=_registrar, args=(path,), type='primary')
    _selector_local(path, _cuentas_de_desarrollo(path))
