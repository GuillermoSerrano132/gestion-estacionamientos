"""Vista Streamlit del dashboard analítico operacional y económico."""
from datetime import date, timedelta
import sqlite3

from src.analitica_datos import (
    DEFINICIONES_KPI,
    _es_sintetica,
    _estacionamientos_visibles,
    _filtro_ambito,
    _horas_union,
    _lectura,
    _tables,
    consultar_dashboard,
)


def _ambito(identidad):
    if identidad and (identidad['rol'] == 'administrador' or
                      (identidad['rol'] == 'propietario' and identidad['propietario_id'] is not None)):
        return identidad['id'], identidad['rol'], identidad['propietario_id']
    return None


def mostrar_analitica(usuario, path):
    """Integra el fragmento sin saltarse la revalidación que hace main.py."""
    import streamlit as st
    from src.acceso import cuentas_de_desarrollo, identidad_actual

    generacion = st.session_state.get('acceso_generacion', 0)
    cuentas = cuentas_de_desarrollo(path)

    def identidad_vigente():
        if st.session_state.get('acceso_generacion', 0) != generacion:
            return None
        vigentes = cuentas_de_desarrollo(path)
        if (vigentes is None) != (cuentas is None):
            return None
        return identidad_actual(path, vigentes)

    dashboard(path, usuario, identidad_vigente, demo_local=cuentas is not None, generacion=generacion)


def dashboard(path, identidad, identidad_vigente, *, demo_local=False, generacion=0):
    """Vista compartida; revalida la cuenta antes de leer en cada actualización."""
    import pandas as pd
    import streamlit as st
    from src.ui_comun import aviso, estado_texto, metricas, tarjeta, vacio

    ambito = _ambito(identidad)
    if ambito is None:
        aviso('error', 'Esta cuenta no tiene acceso a Analítica.')
        return
    _, rol, propietario_id = ambito
    error_consulta = 'No se pudo consultar Analítica. Revisa los filtros y vuelve a intentar.'
    try:
        sintetica = _es_sintetica(path)
    except sqlite3.Error:
        aviso('error', error_consulta)
        return
    refresco_segundos = 5 if demo_local and sintetica else 30

    @st.fragment(run_every=refresco_segundos, key=f'analitica_{generacion}')
    def _vista():
        if _ambito(identidad_vigente()) != ambito:
            st.rerun()
            return
        if sintetica:
            aviso('warning', 'Datos sintéticos de demostración; cuentas, operaciones e importes son ficticios.')
        try:
            visibles = _estacionamientos_visibles(path, rol, propietario_id)
        except sqlite3.Error:
            aviso('error', error_consulta)
            return
        with tarjeta():
            filtros = st.grid(columns=3, min_column_width=200)
            with filtros.cell():
                hoy = date.today()
                date_range = st.date_input('Período', value=(hoy - timedelta(days=30), hoy),
                                           format='DD/MM/YYYY', key='dash_fechas')
            with filtros.cell():
                modalidad = st.selectbox('Modalidad', ('Todas', 'B2C', 'B2B'), key='dash_modalidad')
            with filtros.cell():
                espacio = st.selectbox('Estacionamiento', [None, *visibles],
                                      format_func=lambda valor: 'Todos' if valor is None else valor,
                                      key='dash_estacionamiento')
        if not isinstance(date_range, tuple) or len(date_range) != 2:
            aviso('info', 'Selecciona una fecha inicial y una fecha final.')
            return
        desde, hasta = date_range
        try:
            data = consultar_dashboard(path, desde, hasta, rol=rol, propietario_id=propietario_id,
                                       estacionamiento_id=espacio, modalidad=modalidad)
        except (ValueError, PermissionError, sqlite3.Error):
            aviso('error', error_consulta)
            return
        st.caption('Importes estimados, no pagos reales. «—» indica un valor no disponible. '
                   f'Actualización automática cada {refresco_segundos} segundos.')
        metricas((
            ('Utilización de capacidad reservada (%)', _formato(data['utilizacion_pct']), 'parking'),
            ('Ingresos estimados (CLP)', _formato(data['ingresos_estimados'], 0), 'building'),
            ('Duración promedio programada (h)', _formato(data['duracion_promedio_horas']), 'clock'),
            ('Tasa de cancelación por cohorte (%)', _formato(data['tasa_cancelacion_pct']), 'inbox'),
            ('Contingencias (eventos)', _formato(data['contingencias'], 0), 'attention'),
        ), aria_label='Indicadores analíticos')
        notas = []
        if data['utilizacion_pct'] is None:
            aviso('info', data['utilizacion_limitacion'])
        else:
            notas.append('La utilización mide horas asignadas respecto a las ofrecidas, no presencia física.')
        if rol == 'propietario' or espacio:
            ambito_texto = 'el estacionamiento seleccionado' if espacio else 'tus estacionamientos'
            notas.append(f'La tasa de cancelación solo cuenta solicitudes con reserva en {ambito_texto}.')
        if notas:
            st.caption(' '.join(notas))
        with st.expander('Cómo se calculan los indicadores'):
            st.markdown(DEFINICIONES_KPI)
        with tarjeta():
            st.subheader('Evolución de ingresos estimados', anchor=False)
            if data['ingresos_por_dia']:
                dias = pd.date_range(desde, hasta, freq='D')
                ingresos = pd.DataFrame({'Fecha': dias, 'CLP estimados': [
                    data['ingresos_por_dia'].get(dia.date().isoformat(), 0) for dia in dias]})
                ingresos['Ingresos'] = ingresos['CLP estimados'].map(lambda valor: _formato(valor, 0))
                st.vega_lite_chart(ingresos, {
                    'mark': {'type': 'line', 'point': True},
                    'encoding': {
                        'x': _EJE_FECHA,
                        'y': {'field': 'CLP estimados', 'type': 'quantitative', 'title': 'CLP estimados',
                              'axis': _EJE_ENTERO},
                        'tooltip': [_FECHA_TOOLTIP, {'field': 'Ingresos', 'type': 'nominal',
                                                     'title': 'Ingresos estimados (CLP)'}],
                    },
                }, width='stretch', alt='Ingresos estimados diarios, en pesos chilenos.')
            else:
                vacio('No hay importes atribuibles en el período seleccionado.')
        with tarjeta():
            st.subheader('Capacidad ofrecida y reservada', anchor=False)
            if data['capacidad_por_dia']:
                series = {'Ofrecida (h)': 'Ofrecida', 'Reservada (h)': 'Reservada'}
                if not data['capacidad_cobertura_completa']:
                    st.caption('Oferta histórica incompleta: solo se muestran horas de reserva asignada.')
                    series.pop('Ofrecida (h)')
                capacidad = pd.DataFrame([
                    {'Fecha': dia, 'Serie': nombre,
                     'Horas': data['capacidad_por_dia'].get(dia.date().isoformat(), {}).get(clave) or 0}
                    for dia in pd.date_range(desde, hasta, freq='D') for clave, nombre in series.items()])
                capacidad['Horas (texto)'] = capacidad['Horas'].map(lambda valor: _formato(valor, 1))
                st.vega_lite_chart(capacidad, {
                    'mark': {'type': 'bar'},
                    'encoding': {
                        'x': _EJE_FECHA,
                        'xOffset': {'field': 'Serie'},
                        'y': {'field': 'Horas', 'type': 'quantitative', 'title': 'Horas', 'axis': _EJE_ENTERO},
                        'color': {'field': 'Serie', 'type': 'nominal', 'title': None, 'legend': {'orient': 'top'}},
                        'tooltip': [_FECHA_TOOLTIP, {'field': 'Serie', 'type': 'nominal', 'title': 'Serie'},
                                    {'field': 'Horas (texto)', 'type': 'nominal', 'title': 'Horas'}],
                    },
                }, width='stretch', alt='Horas ofrecidas y reservadas por día.')
            else:
                vacio('No hay eventos de oferta ni asignaciones válidas en el período.')
        with tarjeta():
            st.subheader('Distribución de reservas por estado', anchor=False)
            if data['reservas_por_estado']:
                estados = pd.DataFrame([{'Estado': estado_texto(estado), 'Reservas': cantidad}
                                        for estado, cantidad in data['reservas_por_estado'].items()])
                st.vega_lite_chart(estados, {
                    'mark': {'type': 'bar'},
                    'encoding': {
                        'y': {'field': 'Estado', 'type': 'nominal', 'title': None, 'sort': '-x'},
                        'x': {'field': 'Reservas', 'type': 'quantitative', 'title': 'Reservas', 'axis': _EJE_ENTERO},
                        'tooltip': [{'field': 'Estado', 'type': 'nominal', 'title': 'Estado'},
                                    {'field': 'Reservas', 'type': 'quantitative', 'title': 'Reservas'}],
                    },
                }, width='stretch', height=60 + 40 * len(estados), alt='Cantidad de reservas por estado.')
            else:
                vacio('No hay reservas en el período seleccionado.')
        st.caption('Revisa las cancelaciones y contingencias para decidir dónde ajustar la disponibilidad y las reasignaciones.')
    _vista()


# Fechas en UTC: pandas envía días sin zona horaria y Vega los mostraría con el desfase local.
_EJE_FECHA = {'field': 'Fecha', 'type': 'ordinal', 'timeUnit': 'utcyearmonthdate', 'title': 'Fecha',
              'axis': {'format': '%d/%m', 'labelAngle': 0, 'labelOverlap': 'parity'}}
_FECHA_TOOLTIP = {'field': 'Fecha', 'type': 'ordinal', 'timeUnit': 'utcyearmonthdate', 'title': 'Fecha',
                  'format': '%d/%m/%Y'}
# Vega usa separador de miles inglés; se reemplaza por punto como en las métricas.
_EJE_ENTERO = {'tickMinStep': 1, 'labelExpr': "replace(format(datum.value, ',d'), regexp(',', 'g'), '.')"}


def _formato(valor, decimales=2):
    if valor is None:
        return None
    return f'{valor:,.{decimales}f}'.translate(str.maketrans(',.', '.,'))
