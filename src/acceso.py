"""Pantallas de acceso y sesión de Streamlit para el prototipo local."""

import os
import sqlite3
import time

import streamlit as st

from src.usuarios import UsuarioError, autenticar, obtener_usuario, registrar_cuenta
from src.modo_desarrollo import FLAG, cuentas_designadas, permitido
from src.ui_comun import MARCA, ROLES, aviso, encabezado, formulario, texto_plano


def _cerrar_sesion():
    generacion = st.session_state.get('acceso_generacion', 0) + 1
    # Son límites de esta pestaña, no datos de una cuenta ni permisos reutilizables.
    limites = {key: st.session_state[key] for key in ('acceso_intentos', 'acceso_esperar_hasta')
               if key in st.session_state}
    st.session_state.clear()
    st.session_state.update(limites)
    st.session_state['acceso_generacion'] = generacion


def _activar(identidad, *, autorizadas=None, local=False):
    _cerrar_sesion()
    st.session_state['usuario_id'] = identidad['id']
    st.session_state['usuario_rol'] = identidad['rol']
    st.session_state['acceso_nuevo_inicio'] = True
    if local:
        st.session_state['acceso_local'] = True
        st.session_state['dev_autorizadas'] = autorizadas


def _esperar():
    if time.monotonic() < st.session_state.get('acceso_esperar_hasta', 0):
        st.session_state['acceso_error'] = 'Espera 30 segundos antes de volver a intentar.'
        return True
    return False


def _credencial_incorrecta():
    intentos = st.session_state.get('acceso_intentos', 0) + 1
    if intentos >= 5:
        st.session_state['acceso_esperar_hasta'] = time.monotonic() + 30
        intentos = 0
    st.session_state['acceso_intentos'] = intentos
    st.session_state['acceso_error'] = 'Usuario o contraseña incorrectos.'


def _reiniciar_intentos():
    st.session_state.pop('acceso_intentos', None)
    st.session_state.pop('acceso_esperar_hasta', None)


def _iniciar_sesion(path):
    clave = st.session_state.get('login_clave', '')
    st.session_state['login_clave'] = ''
    if not _esperar():
        identidad = autenticar(st.session_state.get('login_usuario', ''), clave, path=path)
        if identidad is None:
            _credencial_incorrecta()
        else:
            _reiniciar_intentos()
            _activar(identidad)


def cuentas_de_desarrollo(path):
    flag = os.environ.get(FLAG)
    if flag != '1' or not permitido(path, flag=flag, bind=st.get_option('server.address'),
                                    url=st.context.url, headers=st.context.headers,
                                    ip=st.context.ip_address):
        return None
    try:
        return {cuenta['id']: cuenta for cuenta in cuentas_designadas(path, con_revision=True)}
    except (OSError, ValueError, sqlite3.Error):
        return None


def _autorizadas(cuentas):
    return {uid: revision for uid, revision in st.session_state.get('dev_autorizadas', {}).items()
            if uid in cuentas and revision == cuentas[uid]['revision']}


def _cambiar_local(path, uid, generacion, clave_key=None):
    if generacion != st.session_state.get('acceso_generacion', 0):
        return
    clave = st.session_state.get(clave_key, '') if clave_key else None
    if clave_key:
        st.session_state[clave_key] = ''
    cuentas = cuentas_de_desarrollo(path) or {}
    cuenta = cuentas.get(uid)
    autorizadas = _autorizadas(cuentas)
    st.session_state['dev_autorizadas'] = autorizadas
    if cuenta and uid in autorizadas:
        _activar(cuenta, autorizadas=autorizadas, local=True)
        return
    if cuenta is None or clave is None:
        st.session_state['acceso_error'] = 'Esta cuenta ya no está validada. Selecciónala e ingresa su contraseña.'
        return
    if _esperar():
        return
    identidad = autenticar(cuenta['nombre_usuario'], clave, path=path)
    vigente = (cuentas_de_desarrollo(path) or {}).get(uid) if identidad else None
    if (not identidad or not vigente or cuenta['revision'] != vigente['revision']
            or (identidad['id'], identidad['rol']) != (uid, vigente['rol'])):
        _credencial_incorrecta()
        return
    autorizadas[uid] = vigente['revision']
    _reiniciar_intentos()
    _activar(vigente, autorizadas=autorizadas, local=True)


def _selector_local(path, cuentas):
    if not cuentas:
        st.caption('No hay cuentas designadas. Consulta la preparación local en el README.')
        return
    gen = st.session_state.get('acceso_generacion', 0)
    autorizadas = _autorizadas(cuentas)
    uid = st.selectbox('Cuenta de prueba', tuple(cuentas), index=None, placeholder='Selecciona una cuenta',
                       key=f'dev_usuario_{gen}', format_func=lambda i:
                       f"{ROLES[cuentas[i]['rol']]} · {cuentas[i]['nombre_usuario']}"
                       + (' · validada' if i in autorizadas else ''))
    if uid is None:
        st.caption('Valida cada cuenta una vez por pestaña.')
        return
    if uid == st.session_state.get('usuario_id'):
        st.caption('Esta es la cuenta activa.')
        return
    if uid in autorizadas:
        st.button('Cambiar de cuenta', type='primary', icon=':material/swap_horiz:',
                  key=f'dev_cambiar_{gen}_{uid}', on_click=_cambiar_local, args=(path, uid, gen))
        return
    clave_key = f'dev_clave_{gen}_{uid}'
    with formulario(f'dev_acceso_{gen}_{uid}', width='stretch'):
        st.text_input('Contraseña de la cuenta de prueba', type='password', key=clave_key, max_chars=128)
        st.form_submit_button('Validar cuenta', type='primary', on_click=_cambiar_local,
                              args=(path, uid, gen, clave_key), icon=':material/login:')


def mostrar_mensajes():
    if mensaje := st.session_state.pop('acceso_error', None):
        aviso('error', mensaje)
    if mensaje := st.session_state.pop('acceso_exito', None):
        aviso('success', mensaje)


def mostrar_cuenta(usuario, path, cuentas):
    gen = st.session_state.get('acceso_generacion', 0)
    with st.popover('Mi perfil', icon=':material/account_circle:', key=f'perfil_{gen}'):
        st.text(usuario['nombre'])
        st.caption(f"Cuenta activa: {texto_plano(usuario['nombre_usuario'])} · {ROLES[usuario['rol']]}")
        st.button('Cerrar sesión', on_click=_cerrar_sesion, key='cerrar_sesion', icon=':material/logout:')
    if cuentas is not None:
        with st.popover('Desarrollo local', icon=':material/developer_mode:', key=f'dev_panel_{gen}'):
            st.caption(f"Cuenta activa: {texto_plano(usuario['nombre_usuario'])} · {ROLES[usuario['rol']]}")
            _selector_local(path, cuentas)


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


def identidad_actual(path, cuentas):
    """Revalida la identidad y revoca autorizaciones invalidadas en esta pestaña."""
    usuario_id = st.session_state.get('usuario_id')
    if 'dev_autorizadas' in st.session_state:
        st.session_state['dev_autorizadas'] = _autorizadas(cuentas or {})
    if st.session_state.get('acceso_local') and usuario_id not in st.session_state.get('dev_autorizadas', {}):
        _cerrar_sesion()
        st.session_state['acceso_error'] = 'La sesión de desarrollo ya no es válida. Vuelve a iniciar sesión.'
        return None
    usuario = obtener_usuario(usuario_id, path=path) if usuario_id is not None else None
    if usuario_id is not None and (usuario is None or (
            st.session_state.get('acceso_local') and usuario['rol'] != (cuentas or {})[usuario_id]['rol'])):
        _cerrar_sesion()
        return None
    if usuario is not None:
        rol_anterior = st.session_state.get('usuario_rol')
        if rol_anterior is not None and rol_anterior != usuario['rol']:
            _activar(usuario)
        st.session_state['usuario_rol'] = usuario['rol']
        return usuario

    return None


def mostrar_acceso(path, cuentas):
    with st.container(horizontal=True, horizontal_alignment='center'):
        with st.container(width=440):
            _mostrar_acceso(path, cuentas)


def _mostrar_acceso(path, cuentas):
    encabezado(MARCA, 'Solicita una reserva o gestiona tus estacionamientos desde tu cuenta.')
    mostrar_mensajes()
    if cuentas is not None:
        with st.expander('Developer Mode · Solo local', icon=':material/developer_mode:'):
            _selector_local(path, cuentas)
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
