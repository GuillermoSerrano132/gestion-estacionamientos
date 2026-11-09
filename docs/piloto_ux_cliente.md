# Piloto UX cliente — evaluación técnica

Fecha: 8 de noviembre de 2026. Entorno probado: Python 3.14.6, Streamlit 1.67.0.

## Fuentes consultadas

- https://github.com/nicedouble/StreamlitAntdComponents
- https://docs.streamlit.io/develop/api-reference/navigation/st.navigation
- https://docs.streamlit.io/develop/api-reference/execution-flow/st.fragment
- https://docs.streamlit.io/develop/api-reference/execution-flow/st.rerun
- https://docs.streamlit.io/develop/concepts/multipage-apps/overview
- https://docs.streamlit.io/develop/concepts/multipage-apps/page-and-navigation
- https://docs.streamlit.io/develop/concepts/design

La navegación oficial con `st.Page` y `st.navigation` permite ofrecer un conjunto de páginas propio del rol cliente; cada página vuelve a validar la identidad. `st.rerun()` vuelve a ejecutar la página tras una escritura, así que las listas se consultan nuevamente. `st.fragment` se evaluó pero no se utiliza: las páginas son pequeñas y necesitan refrescar también mensajes y navegación fuera de un fragmento. Para cambios desde otra sesión se ofrece «Actualizar estados»; no se afirma actualización espontánea sin evento de la sesión.

## Prueba aislada de Ant Design

`streamlit-antd-components==0.3.2` se instaló con `pip --target` en `/Users/chubi/.hermes/cache/scratch/antd-pilot`, sin cambiar `.venv`, `requirements.txt` ni la aplicación. El import desde el Python de `.venv` funcionó con `PYTHONPATH` apuntando a esa carpeta. Un servidor independiente en el puerto 8503 renderizó `sac.menu`, `sac.steps`, `sac.alert`, `sac.segmented` y `sac.tags`. En navegador real, el menú cambió de Inicio a Reservar, el selector de pasos pasó a Fecha y vehículo y el control segmentado pasó de Particular a Por convenio; la alerta y ambas etiquetas se visualizaron dentro de sus componentes iframe. Esto demuestra compatibilidad básica en este entorno, pero no demuestra estabilidad de estado dentro del flujo autenticado ni accesibilidad completa. Por ello el piloto principal usa componentes nativos y no agrega la dependencia.

## Decisiones y límites

- El modo particular y el modo por convenio comparten un asistente de cuatro pasos y una lista de reservas. El convenio requiere una autorización previamente confirmada externamente.
- El servicio registra una tarifa provisional pendiente de verificación; el piloto no muestra un precio estimado ni altera su cálculo o persistencia.
- Las solicitudes pendientes no se presentan como reservas confirmadas. La asignación se ejecuta únicamente en el módulo administrativo existente.
- El modo claro se define en `.streamlit/config.toml`; por ser configuración global, también afecta el tema de las páginas de otros roles, sin modificar su estructura ni sus operaciones.
- AppTest cubre envío, autorización empresarial, cancelación, actualización externa y asignación administrativa; un navegador real comprobó el acceso al servidor y el tema claro. No se automatizó un login en el navegador real, ya que no se ingresan contraseñas con la herramienta de navegador.
