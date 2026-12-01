# Entrega 3 — Opción A: dashboard dinámico operacional y económico

## Objetivo y límites
Dashboard analítico de Gestión de Estacionamientos con Python, Streamlit y SQLite. Mantener las funcionalidades, permisos y modalidades existentes; no registrar pagos ni presentar el monto de referencia como cobro. Datos sintéticos sólo en una base nueva, independiente y rotulada. La vista autónoma requiere autenticación real y sólo admite roles de administración y propietario; la integración en la navegación principal queda desacoplada para no editar archivos gestionados por el otro agente.

## Cinco KPI: definición, fórmula, unidad y fuentes

| KPI | Fórmula y reglas | Unidad | Fuente SQLite |
|---|---|---|---|
| Utilización de capacidad reservada | horas de intervalos de asignación válidos / horas de capacidad ofrecida × 100. Numerador: `asignaciones_reserva` unidas a `reservas` no canceladas (`vigente`/`finalizada`), recortadas al rango y al `fin_reasignacion`; unión de intervalos por espacio/día evita solapamientos. Denominador: reconstrucción por bloque de 30 min desde `historial`: último evento `liberar`/`bloquear` registrado antes del cierre del período determina el estado del espacio/bloque. Se recortan intervalos al período y se deduplican. Denominador global de oferta no recibe filtro de modalidad. Cero oferta = no disponible. | % y horas | `asignaciones_reserva`, `reservas`, `historial`, `estacionamientos` |
| Ingresos estimados | suma de `reservas.monto` con vínculo a solicitud particular o convenio, estado distinto de cancelada, y cuyo inicio programado cae dentro del rango. Sin vínculo identificable, excluida. Monto es estimación provisional; no es dinero cobrado ni liquidación confirmada. | CLP estimados | `reservas`, `solicitudes_particulares`, `solicitudes_reserva` |
| Duración promedio programada finalizada | promedio de `termino - inicio` para reservas `finalizada` cuyo inicio programado cae dentro del rango; es duración programada, no tiempo de presencia física. Sin filas finalizadas = no disponible. | horas | `reservas` |
| Tasa de cancelación por cohorte | solicitudes en estado cancelado / solicitudes creadas durante el mismo rango (`creada_en`) × 100. Denominador cero = no disponible. | % | `solicitudes_particulares`, `solicitudes_reserva` |
| Frecuencia de contingencias | cantidad de eventos válidos de recuperación del propietario (reasignación o cancelación) registrados en el período; ámbito de estacionamiento autorizado. | eventos | `eventos_operacion`, `reservas`, `estacionamientos` |

Período inclusivo por día; los intervalos se recortan al comienzo y final. Filtros por modalidad filtran reservas/solicitudes y horas asignadas, pero nunca el denominador de oferta. Propietario y estacionamiento restringen tanto asignaciones como oferta a los espacios autorizados. Historial legacy sin eventos `liberar`/`bloquear` no permite inferir oferta y no se inventa retrospectivamente.

La tabla `disponibilidad` guarda el estado actual por bloque, no un historial suficiente para períodos ya transcurridos. Por eso la oferta histórica se reconstruye de los eventos `historial` creados por las operaciones de liberar/bloquear. En rangos anteriores a esa evidencia el resultado es parcial: la vista lo identifica, y debe preferirse una base sintética completa para la demostración. El KPI de utilización mide asignación de capacidad, nunca ocupación física.

## Gráficos y filtros

1. Evolución diaria de ingresos estimados atribuibles a reservas no canceladas.
2. Horas diarias ofrecidas frente a horas de asignaciones válidas.
3. Distribución de reservas por estado (incluye canceladas cuando existe una reserva cancelada, por ejemplo una contingencia).

Filtros de rango, modalidad B2C/B2B/todas y estacionamiento. El administrador ve todos los estacionamientos; el propietario ve únicamente los de su perfil autenticado. Actualización periódica cada 30 segundos mediante `st.fragment(run_every=...)`, soportado por Streamlit 1.67.0 verificado; no hay caché de resultados.

## Historial sintético

`python -m scripts.generar_historial_entrega3 --db RUTA_NUEVA.sqlite3 --as-of AAAA-MM-DD --seed 3082026` exige destino inexistente, inicializa una base nueva con cuentas y vehículos ficticios, 90 días, B2C/B2B, solicitudes canceladas, espacios/horarios ofrecidos y bloqueos de propietario que ejercitan las contingencias reales de reasignar/cancelar. La semilla fija y la fecha `--as-of` determinan los datos del historial. Los servicios existentes validan liberación, solicitudes, elegibilidad, asignación, cancelación y contingencias. El cierre de solicitudes históricas a estado completado/finalizado sólo cambia estados ya permitidos por el esquema en la base sintética. La CLI genera una contraseña aleatoria para las cuentas demo y la imprime una vez; sólo aplica a esa base ficticia.

Nunca usar esa opción sobre una base operativa: el comando se niega a sobrescribir cualquier archivo existente. Marcar visualmente en exposición que la base, las cuentas, vehículos, operaciones e importes son ficticios.

## Ejecución independiente y demostración

Desde la raíz, elige una ruta nueva para ambas operaciones:

```sh
.venv/bin/python -m scripts.generar_historial_entrega3 --db /ruta/nueva/demo-entrega3.sqlite3 --as-of 2026-12-01 --seed 3082026
ESTACIONAMIENTOS_DB=/ruta/nueva/demo-entrega3.sqlite3 .venv/bin/python -m streamlit run scripts/dashboard_independiente.py
```

Iniciar sesión con `demo3_admin` o `demo3_owner` y la contraseña aleatoria impresa al generar. Para la demostración antes/después, el test `test_operacion_valida_actualiza_kpi_y_serie_de_capacidad` calcula primero capacidad ofrecida de 1 h y utilización de 50%; ejecuta una liberación válida por servicio de 1 h, vuelve a consultar SQLite y comprueba 2 h y 25%, además del valor diario del gráfico. Luego prueba el bloqueo válido y verifica que la oferta vuelve a 1 h y la serie diaria cambia a 0 para ese espacio/fecha. Es el mismo patrón que la actualización automática sin caché de la vista.

## Arquitectura e integración pendiente

- `src/dashboard_analitico.py`: consultas parametrizadas de sólo lectura, unión/recorte de intervalos, ámbito de permisos, KPI, series y vista Streamlit aislada.
- `scripts/dashboard_independiente.py`: login con `autenticar`, revalidación con `obtener_usuario`, rutas solo para admin/propietario, salida y llamada al dashboard.
- No editar navegación, autenticación ni componentes globales en esta tarea. Integración posterior: desde rutas autorizadas existentes, importar `dashboard` y pasar la ruta SQLite, rol y `propietario_id` de la identidad revalidada. Nunca obtener el rol o pertenencia desde un widget.
- No se añade dependencia directa; los gráficos usan componentes nativos Streamlit y pandas, que ya es dependencia de Streamlit en el entorno instalado.
