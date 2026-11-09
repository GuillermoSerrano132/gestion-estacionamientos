# Evaluación UI: streamlit-shadcn-ui 1.5.0

Fecha: 8 de noviembre de 2026. Evaluación en entorno temporal; no se añadió dependencia a `requirements.txt`.

## Dependencias observadas

- Entorno del repositorio: Python 3.14.6, Streamlit 1.67.0 y Starlette 1.10.0.
- `requirements.txt` declara `streamlit>=1.49,<2`, que por sí solo permite resolver Streamlit anterior al mínimo exigido por shadcn-ui 1.x.
- PyPI metadata y la distribución 1.5.0 exigen Python >=3.10 y `streamlit>=1.60`. El README del paquete dice que la combinación verificada para cambios 1.5.0 es Streamlit 1.60.0 + Starlette 1.3.1, y advierte que Starlette 1.10.0 tuvo fallas intermitentes al servir assets de componentes. Otras combinaciones requieren validación propia.

## Pruebas realizadas

1. `pip install --dry-run streamlit-shadcn-ui==1.5.0` contra el entorno del proyecto: pip confirmó que Streamlit 1.67.0 satisface la dependencia; entorno sin conflictos declarados, pero conserva Starlette 1.10.0, combinación que el propio proyecto upstream advierte como potencialmente inestable.
2. Instalación aislada en venv de Python 3.14.6 con Streamlit 1.60.0, Starlette 1.3.1 y shadcn-ui 1.5.0: instalación/import de paquete y acceso a API V2 (`select`, `button`, `date_picker`) completados.
3. Instalación aislada con Streamlit 1.67.0 + shadcn-ui 1.5.0: import exitoso. Inspección de API mostró cambio de kwarg (por ejemplo `metric_card(label=..., value=...)`, no `title/content`); corregida la llamada del probe de prueba.
4. Prueba AppTest de un componente controlado: timeout porque AppTest no produjo el evento frontend del componente custom. Smoke server en navegador local respondió HTTP 200 y health `ok`, pero el navegador de prueba no estableció una sesión Streamlit/render observable (DOM del contenido vacío); no se pudo demostrar interacción, rerun y persistencia stateful del componente en un navegador real verificado.
5. Se examinó compatibilidad: shadcn-ui 1.5.0 usa Streamlit Components V2; los widgets trigger no pueden colocarse en `st.form` y su documentación señala cambios incompatibles respecto a la API antigua. Las pantallas actuales emplean formularios nativos para confirmar operaciones de negocio.

## Decisión de integración

No integrar 1.5.0 en esta entrega: el importabilidad no prueba que selecciones, botones/diálogos, callbacks ni estado sobrevivieran reruns; la API también exigiría rediseñar formularios submit (la librería prohíbe trigger components en forms). Cambiar la dependencia Streamlit mínima rompería ambientes que satisfacen el actual `>=1.49`. El mayor beneficio esperado no justifica sustituir controles funcionales sin demostrar el flujo extremo a extremo. Se conserva UI nativa de Streamlit, sin CDN/servicios externos. Para una integración posterior, elevar y fijar Streamlit/Starlette, crear página de aceptación real de select/date picker/dialog, verificar eventos y reruns por navegador, y migrar un control cada vez con fallback.

## UI efectivamente mejorada

`src/ui_administrador.py` presenta al inicio un resumen operativo real calculado desde servicios autorizados: solicitudes B2B+B2C por asignar, autorizaciones externas pendientes y convenios en estado vigente. No es solo decoración: orienta el primer paso administrativo y deriva cifras de los mismos registros que alimentan las pantallas de trabajo. Prueba UI en `tests/test_acceso.py` verifica etiquetas; AppTest sigue sin poder probar frontend de shadcn, por eso el resumen usa controles nativos.

La interfaz de propietario y cliente sigue usando formularios/tabs nativos ya probados. No se proclama una renovación de navegación completa; las otras mejoras visuales propuestas para una siguiente iteración requerirían evaluación de usabilidad con usuarios y pruebas UI específicas.
