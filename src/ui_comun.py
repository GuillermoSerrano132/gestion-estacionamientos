"""Componentes de presentación nativos, sin acceso a datos ni permisos."""
from datetime import datetime
from html import escape
from pathlib import Path
import re
from typing import Literal
from urllib.parse import quote
import uuid

import streamlit as st

MARCA = 'Gestión de Estacionamientos'
ROLES = {'cliente': 'Cliente', 'propietario': 'Propietario', 'administrador': 'Administrador'}
_ICONOS = {
    'parking': 'M3 7V4h3m12 0h3v3M21 17v3h-3M6 20H3v-3M9 17V7h4a3 3 0 0 1 0 6H9',
    'calendar': 'M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Zm-2 5h18M8 3v4m8-4v4m-7 8 2 2 4-4',
    'clock': 'M12 8v4l3 2m6-2a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z',
    'inbox': 'M3 12 6 5h12l3 7m-18 0h5l2 3h4l2-3h5m-18 0v6a1 1 0 0 0 1 1h16a1 1 0 0 0 1-1v-6',
    'shield': 'm12 3 8 3v5c0 4-4 8-8 10-4-2-8-6-8-10V6l8-3Zm-3 9 2 2 4-4',
    'building': 'M3 21h18M6 21V7l6-3v17m0-13h6v13M9 9v1m0 4v1m6-4v1m0 4v1',
    'attention': 'M12 8v5m0 3v.1M3 18l8-14a1 1 0 0 1 2 0l8 14a1 1 0 0 1-1 2H4a1 1 0 0 1-1-2Z',
}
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


def fecha_corta(valor):
    """Formatea una fecha ISO para la UI; si no es válida, la muestra tal cual o '—'."""
    try:
        return datetime.fromisoformat(valor).strftime("%d/%m/%Y · %H:%M")
    except (TypeError, ValueError):
        return valor or "—"


def texto_plano(valor):
    """Preserva texto de datos al interpolarlo en Markdown sin enlaces ni HTML."""
    return re.sub(r'([\\`*_{}\[\]()<>#+!|~:])', r'\\\1', ' '.join(str(valor).splitlines()))


def estilos_producto():
    st.html(Path(__file__).with_name('producto.css'))


def _glifo(icono):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="black" '
           f'stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"><path d="{_ICONOS[icono]}"/></svg>')
    # El recurso se compone solo con trazos internos; nunca incorpora entrada de usuario.
    return f'<span class="ge-glifo" aria-hidden="true" style="--ge-glifo:url(data:image/svg+xml,{quote(svg, safe="")})"></span>'


def barra_marca(espacio, usuario):
    st.html(f'<div class="ge-marca"><span class="ge-sello">{_glifo("parking")}</span>'
            f'<div><strong>{MARCA}</strong><small>{escape(espacio)} · {escape(usuario)}</small></div></div>',
            width='content')


def bienvenida_cliente(nombre):
    st.html(f'<div class="ge-bienvenida-copy"><div><span class="ge-supra">Tu próxima parada</span>'
            f'<h1>Hola, {escape(nombre)}</h1><p>Solicita un estacionamiento en pocos pasos '
            f'y consulta aquí cuándo queda confirmado.</p></div><span class="ge-sello">{_glifo("parking")}</span></div>')


def resumen_reserva(vehiculo, horario, espacio, modalidad):
    st.html(f'<article class="ge-reserva"><div class="ge-tarjeta-icono"><span class="ge-icono">'
            f'{_glifo("calendar")}</span><div><strong>{escape(vehiculo)} · {escape(modalidad)}</strong>'
            f'<small>{escape(horario)} · {escape(espacio)}</small></div></div>'
            '<span class="ge-estado">Confirmada</span></article>')


def encabezado(titulo, descripcion=None, *, contexto=None):
    if contexto:
        st.caption(contexto)
    st.title(titulo, anchor=False)
    if descripcion:
        st.markdown(descripcion)


def navegacion_lateral(paginas, iconos, *, key):
    pagina = st.session_state.get(key, paginas[0])
    with st.sidebar.container(key='menu_gestion', gap='xxsmall'):
        for i, nombre in enumerate(paginas):
            if i == 0 or nombre in ('Participación corporativa', 'Solicitudes corporativas · B2B', 'Analítica'):
                grupo = 'Operación' if i == 0 else 'Informes' if nombre == 'Analítica' else 'Empresas y convenios'
                st.html(f'<p class="ge-seccion-nav">{grupo}</p>')
            activo = pagina == nombre
            st.button(nombre, key=f'{key}_pagina_{i}', width='stretch', wrap=True,
                      icon=f':material/{iconos[nombre]}:', type='primary' if activo else 'tertiary',
                      help='Página actual' if activo else None, on_click=_elegir_pagina, args=(key, nombre))
    return pagina


def _elegir_pagina(key, nombre):
    st.session_state[key] = nombre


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
    st.html(f'<div class="ge-vacio"><span class="ge-icono">{_glifo("inbox")}</span><p>{escape(texto)}</p></div>')


def metricas(indicadores, *, aria_label='Indicadores operativos'):
    elementos = ''.join(
        f'<div class="ge-metrica"><span class="ge-icono">{_glifo(icono)}</span>'
        f'<dt>{escape(titulo)}</dt><dd>{escape(str(valor) if valor is not None else "—")}</dd></div>'
        for titulo, valor, icono in indicadores
    )
    st.html(f'<dl class="ge-metricas" aria-label="{escape(aria_label)}">{elementos}</dl>')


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


def cambiar_paso(clave, paso):
    """Fija el paso de un asistente guardado en session_state[clave] y vuelve a ejecutar."""
    st.session_state[clave] = paso
    st.rerun()


def clave_idempotencia(espacio, firma):
    """Devuelve la clave estable de una firma y el diccionario session_state[espacio] que la guarda.

    La vista debe retirar la firma del diccionario tras una escritura correcta."""
    claves = st.session_state.setdefault(espacio, {})
    return claves.setdefault(firma, uuid.uuid4().hex), claves


def actualizar(key):
    if st.button('Actualizar estados', key=key, type='tertiary', icon=':material/refresh:'):
        st.rerun()
