# Estado — Entrega 3, opción A

Fecha del registro: 1 de diciembre de 2026. Trabajo aislado en `.worktrees/entrega3-dashboard`, rama `entrega3/dashboard-opcion-a`, basado en `4ee8516601a519847eae6a2d24b07075f7b212b7`. El checkout principal y el trabajo UX/UI del otro agente permanecen separados; no se editaron archivos de navegación, autenticación ni diseño global, ni se hizo merge/push.

## Implementación

- `docs/DELIVERY_3.md`: criterios, fórmulas definitivas, fuentes, limitaciones y ejecución.
- `src/dashboard_analitico.py`: consultas SQLite sin caché, recorte/unión de intervalos, autorización de administración/propietario, filtros y gráficos nativos. Reconsulta cada 30 s con `st.fragment(run_every=...)` (Streamlit local 1.67.0).
- `scripts/generar_historial_entrega3.py`: base nueva exclusivamente, semilla y fecha de corte parametrizables, servicios de negocio para liberación, solicitud, asignación, cancelación y contingencias; identidades y vehículos ficticios.
- `scripts/dashboard_independiente.py`: login y revalidación de cuenta con los servicios existentes, lista sólo las opciones autorizadas, salida y vista separada de `main.py`. Detecta y advierte cuando la base está marcada sintética.
- `tests/test_dashboard_analitico.py`: fórmulas, filtros/alcances, denominadores cero, historial faltante, efecto antes/después de liberar/bloquear y AppTest de login/renderizado/rotulado sintético.

## Fórmulas y fuentes verificadas

1. Utilización de capacidad reservada = horas asignadas válidas / horas ofrecidas × 100. Asignación válida: `asignaciones_reserva` asociada a una reserva `vigente` o `finalizada`; el extremo considera `fin_reasignacion`. Intervalos recortados al período y unidos por estacionamiento/día para no duplicar solapes. Oferta: estado más reciente `liberar`/`bloquear` por bloque de 30 min desde `historial`, registrado antes del cierre del período. La disponibilidad actual sin historial no se toma como evidencia retrospectiva. Modalidad sólo filtra el numerador, nunca la capacidad ofertada. No mide presencia física.
2. Ingresos estimados = suma de montos de reservas no canceladas cuyo inicio programado cae en el rango y con solicitud B2C/B2B identificable; reserva legacy sin modalidad/fuente se excluye. Es valor provisional CLP, no pago.
3. Duración promedio programada de reservas finalizadas cuyo inicio cae en el rango = promedio `termino-inicio`, en horas; no se presenta como permanencia efectiva.
4. Cancelación de cohorte = solicitudes canceladas / solicitudes creadas dentro del mismo rango (`creada_en`) × 100.
5. Contingencias = eventos `reasignacion_por_recuperacion_propietario` y `cancelacion_por_recuperacion_propietario` del período, con el espacio actual dentro del alcance autorizado.

La oferta se puede reconstruir cuando existe historial de `liberar`/`bloquear` producido por el servicio de propietario. Si hay filas de `disponibilidad` en el período sin un evento de historial que las cubra, el KPI de utilización queda explícitamente no disponible; no se infieren bloques ofrecidos de datos actuales. Reservas y horarios se recortan al rango. Un denominador cero se representa como no disponible.

## Verificaciones ejecutadas

- `/Users/chubi/gestion-estacionamientos/.venv/bin/python -B -m unittest tests.test_dashboard_analitico -v`: 6 pruebas aprobadas, incluyendo AppTest con login real contra SQLite temporal y los tres gráficos visibles.
- `/Users/chubi/gestion-estacionamientos/.venv/bin/python -B -m unittest discover -s tests -q`: **124 pruebas aprobadas**, 21.644 s. Sólo avisos habituales de Streamlit `missing ScriptRunContext` al ejecutar AppTest en modo bare; resultado final `OK`.
- `git diff --check`: aprobado. `scripts.generar_historial_entrega3 --help`: ejecutado; opciones `--db`, `--as-of`, `--seed`.
- Generación real dos veces con `--as-of 2026-11-30 --seed 3082026`, en archivos independientes de scratch. En ambas: 90 días (1 sep–29 nov 2026), 90 solicitudes B2C, 90 B2B, 169 reservas finalizadas, 2 canceladas por contingencia y 11 solicitudes canceladas; 2 reasignaciones y 2 cancelaciones de contingencia. Ambas bases: `PRAGMA integrity_check=ok`, cero fallos FK y cero pares de asignaciones superpuestas de reservas activas/finalizadas.
- Una generación adicional con el código final autenticó correctamente `demo3_admin` con la contraseña aleatoria devuelta por el generador. La contraseña sólo se imprime al ejecutar; no está fija ni versionada.
- Métricas idénticas en las dos generaciones: utilización reservada 3,9157% (169/4316 h), ingresos estimados CLP 338.000, duración programada finalizada 1 h, cancelación 6,1111% (11/180), 4 eventos de contingencia. Series de ingresos y capacidad contienen 90 fechas; estados: 169 finalizadas y 2 canceladas.
- Prueba antes/después con SQLite temporal: antes 1 h ofrecida / 0,5 h asignada = 50%; liberar 1 h válida cambia oferta a 2 h, utilización a 25% y el dato del día en el gráfico de capacidad de 0 a 1; bloquear luego vuelve a 1 h de oferta y a 0 en ese día. Cada lectura consulta SQLite de nuevo.
- Ninguna prueba apuntó a la base original. No se versionó ninguna base SQLite.

## Ejecución

```sh
.venv/bin/python -m scripts.generar_historial_entrega3 --db /ruta/nueva/demo-entrega3.sqlite3 --as-of 2026-12-01 --seed 3082026
ESTACIONAMIENTOS_DB=/ruta/nueva/demo-entrega3.sqlite3 .venv/bin/python -m streamlit run scripts/dashboard_independiente.py
```

El generador exige un destino inexistente y muestra credenciales ficticias para `demo3_admin`/`demo3_owner`. La app acepta sólo administrador/propietario autenticado y muestra una advertencia visible de base sintética. Streamlit ya trae pandas en el entorno; no se agregó dependencia al proyecto.

## Pendiente explícito

La integración definitiva de la vista en las rutas de administrador y propietario sigue pendiente para una fase coordinada con el otro agente: importar `dashboard` en las vistas autorizadas y pasar la identidad revalidada, la ruta SQLite y el perfil propietario real. Se mantuvo `main.py`, navegación, autenticación y componentes globales intactos a petición del usuario. La interfaz independiente se ejercitó con AppTest; no se hizo una revisión visual manual en navegador/tamaños de pantalla ni el recorrido integrado entre roles.
