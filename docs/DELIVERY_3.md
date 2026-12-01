# Entrega 3 — Opción A: dashboard dinámico operacional y económico

## Objetivo y límites
Dashboard analítico de Gestión de Estacionamientos con Python, Streamlit y SQLite. Mantiene las funcionalidades, permisos y modalidades existentes; no registra pagos ni presenta el monto de referencia como cobro. **Informes → Analítica** está disponible únicamente para administrador y propietario autenticados. Los datos sintéticos se generan en una base nueva, independiente y rotulada.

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

Filtros de rango, modalidad B2C/B2B/todas y estacionamiento. El administrador ve todos los estacionamientos; el propietario ve únicamente los de su perfil autenticado. La cancelación por cohorte con filtro de espacio o propietario sólo incluye solicitudes atribuibles a una reserva de ese ámbito, no solicitudes que nunca tuvieron un espacio. El fragmento revalida la sesión y reconsulta SQLite sin caché cada 30 segundos en uso normal y cada 5 segundos únicamente con Developer Mode local habilitado sobre la base sintética. Al cambiar de cuenta no se transfieren los filtros.

## Historial sintético

`python -m scripts.generar_historial_entrega3 --db RUTA_NUEVA.sqlite3 --as-of AAAA-MM-DD --seed 3082026` exige un destino inexistente. Crea tres cuentas designadas, dos estacionamientos y 90 días de historial B2C/B2B. La oferta es diurna (08:00–19:00 hábil y 09:00–17:00 los fines de semana), con menor demanda los fines de semana, horarios variables y duraciones de 0,5 a 4 horas según la modalidad. La semilla y la fecha de corte (hoy por defecto, excluido del historial) determinan el escenario, no el resultado de los KPI. La CLI pide y confirma por terminal, sin eco, una contraseña exclusivamente para las tres cuentas ficticias. Los servicios existentes validan liberaciones, solicitudes, asignaciones, cancelaciones y contingencias. El cierre a completado/finalizado sólo cambia estados permitidos en la base sintética.

Nunca usar esa opción sobre una base operativa: el comando se niega a sobrescribir cualquier archivo existente. Marcar visualmente en exposición que la base, las cuentas, vehículos, operaciones e importes son ficticios.

## Preparación y demostración local

Desde la raíz, usa una sola ruta nueva para ambos comandos:

```sh
.venv/bin/python -m scripts.generar_historial_entrega3 --db data/entrega3_demo.sqlite3 --seed 3082026
ESTACIONAMIENTOS_DB=data/entrega3_demo.sqlite3 ESTACIONAMIENTOS_DESARROLLO=1 \
  .venv/bin/python -m streamlit run main.py --server.address 127.0.0.1 --server.port 8502
```

Abre `http://127.0.0.1:8502` en tres pestañas y valida `demo3_admin`, `demo3_owner` y `demo3_cliente` en **Developer Mode · Solo local**. En la pestaña de administración abre **Analítica** y deja el período incluyendo días con reservas históricas y el de mañana. En la de propietario, confirma la liberación de un intervalo mañana en D3-A. Sin recargar la vista de administración, la oferta debe subir en el gráfico de capacidad y la utilización debe bajar si el rango tiene horas asignadas. Los ingresos, las reservas por estado y los demás KPI no cambian al liberar oferta sin crear ni cancelar reservas.

## Arquitectura

- `src/dashboard_analitico.py`: consultas parametrizadas de sólo lectura, unión/recorte de intervalos, ámbito de permisos, KPI, series y vista Streamlit aislada.
- `main.py` conserva la sesión y el cambio de identidad; las vistas de propietario y administrador montan el dashboard con la identidad autenticada. El rol y el vínculo propietario no provienen de filtros ni de la URL.
- `scripts/dashboard_independiente.py` se conserva como entrada opcional a 30 s, con autenticación normal y la misma vista. Para usarla en vez de `main.py`, define `ESTACIONAMIENTOS_DB` con la base sintética y ejecuta `streamlit run scripts/dashboard_independiente.py` en el entorno local.
- No se añade dependencia directa; los gráficos usan componentes nativos Streamlit y pandas, que ya es dependencia de Streamlit en el entorno instalado.
