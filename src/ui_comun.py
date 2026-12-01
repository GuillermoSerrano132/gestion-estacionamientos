"""Componentes de presentación nativos, sin acceso a datos ni permisos."""
import re
from typing import Literal

import streamlit as st

MARCA = 'Gestión de Estacionamientos'
ROLES = {'cliente': 'Cliente', 'propietario': 'Propietario', 'administrador': 'Administrador'}
ESTADOS = {
    'pending_assignment': ('Pendiente de asignación', 'orange'),
    'confirmed': ('Confirmada', 'green'), 'cancelled': ('Cancelada', 'gray'),
    'completed': ('Finalizada', 'gray'), 'rejected': ('Rechazada', 'red'),
    'pending': ('Pendiente de confirmación empresarial', 'orange'),
    'active': ('Activa', 'green'), 'revoked': ('Revocada', 'red'), 'expired': ('Vencida', 'gray'),
    'activo': ('Activo', 'green'), 'activa': ('Activa', 'green'),
    'inactivo': ('Inactivo', 'gray'), 'inactiva': ('Inactiva', 'gray'),
    'borrador': ('Borrador', 'gray'), 'vigente': ('Vigente', 'green'),
    'suspendido': ('Suspendido', 'orange'), 'suspendida': ('Suspendida', 'orange'),
    'cancelado': ('Cancelado', 'gray'), 'cancelada': ('Cancelada', 'gray'),
    'finalizada': ('Finalizada', 'gray'), 'allowed': ('Autorizado', 'green'),
    'denied': ('Denegado', 'red'), 'disponible': ('Disponible', 'green'),
    'bloqueado': ('Bloqueado', 'red'), 'reservado': ('Reservado', 'blue'),
    'sin declarar': ('Sin declarar', 'gray'),
}


def texto_plano(valor):
    """Preserva texto de datos al interpolarlo en Markdown sin enlaces ni HTML."""
    return re.sub(r'([\\`*_{}\[\]()<>#+!|~:])', r'\\\1', ' '.join(str(valor).splitlines()))


def encabezado(titulo, descripcion=None, *, contexto=None):
    if contexto:
        st.caption(contexto)
    st.title(titulo, anchor=False)
    if descripcion:
        st.markdown(descripcion)


def navegacion_lateral(rol, paginas, iconos, *, key):
    st.sidebar.caption(MARCA)
    st.sidebar.markdown(f'**{ROLES[rol]} · Gestión**')
    return st.sidebar.radio('Navegación', paginas, key=key, label_visibility='collapsed',
                            format_func=lambda p: f':material/{iconos[p]}: {p}') or paginas[0]


def formulario(key, *, width: int | Literal['stretch'] = 640):
    return st.form(key, width=width)


def tarjeta(*, width: int | Literal['stretch', 'content'] = 'stretch'):
    return st.container(border=True, width=width)


def paso(actual, nombres):
    st.markdown(f'**Paso {actual} de {len(nombres)}** · {nombres[actual - 1]}')
    st.progress(actual / len(nombres))


def aviso(nivel, texto):
    emitir, icono = {
        'info': (st.info, 'info'), 'success': (st.success, 'check_circle'),
        'warning': (st.warning, 'warning'), 'error': (st.error, 'error'),
    }[nivel]
    emitir(texto, icon=f':material/{icono}:')


def vacio(texto):
    st.info(texto, icon=':material/inbox:')


def metricas(pares):
    with st.grid(min_column_width=175):
        for etiqueta, valor in pares:
            st.metric(etiqueta, '—' if valor is None else valor, border=True)


def estado_texto(codigo):
    return ESTADOS.get(str(codigo).lower(), ('Estado en revisión', 'gray'))[0]


def etiqueta(texto):
    color = next((color for titulo, color in ESTADOS.values() if titulo == texto), 'gray')
    return f':{color}-background[{texto_plano(texto)}]'


def tabla(filas, *, vacio_texto='No hay registros para mostrar.'):
    if filas:
        st.dataframe(filas, hide_index=True, width='stretch')
    else:
        vacio(vacio_texto)


def filtrar_estado(filas, estado, *, key):
    """Filtro visual optativo; recibe el texto de estado ya resuelto por la vista."""
    opciones = tuple(dict.fromkeys(estado(fila) for fila in filas))
    if len(opciones) < 2:
        return filas
    elegido = st.selectbox('Filtrar por estado', ('Todos', *opciones), key=key, width=280)
    return filas if elegido == 'Todos' else [fila for fila in filas if estado(fila) == elegido]


def actualizar(key):
    if st.button('Actualizar estados', key=key, type='tertiary', icon=':material/refresh:'):
        st.rerun()
