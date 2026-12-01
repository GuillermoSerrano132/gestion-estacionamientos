# Estado — Entrega 3, opción A

## Integración en `entrega3-academica`

- Se integraron `855a71e063cea0cf3d7eab667ec3a3db99a5738e` (UX/UI y Developer Mode) y `ada47842dc859804df48437e60dc26daf6f139d2` (Analítica) conservando ambas historias. Los demás worktrees no se modificaron.
- **Informes → Analítica** reutiliza navegación, temas nativos, tarjetas de KPI y estados vacíos de la aplicación. Conserva los cinco KPI, los tres gráficos y los tres filtros. Consulta SQLite en solo lectura, sin caché y con una instantánea por cálculo. Revalida la identidad y el alcance incluso en las ejecuciones parciales del fragmento; el propietario ve sólo sus espacios. El refresco es de 30 s normalmente y 5 s con Developer Mode habilitado en la base sintética local.
- Dos bases independientes generadas con corte del 30 de noviembre de 2026 y semilla `3082026` dieron los mismos KPI y series. La oferta diurna, menor demanda de fin de semana y duraciones variables de 0,5–4 h produjeron **15,49 % de utilización** (282/1.820 h) y **1,91 h de duración promedio**. Se contaron 148 reservas finalizadas, 2 canceladas y 4 contingencias en el KPI. Los resultados son de ese escenario; no se cambiaron las fórmulas ni se fijaron los resultados. Las tres cuentas designadas autenticaron correctamente. `integrity_check`: `ok`; sin errores de clave foránea ni asignaciones activas/finalizadas solapadas.
- En Chrome 158, con base desechable y tres pestañas, el propietario liberó D3-A el 1 de diciembre de 2026 de 09:00 a 10:00. Sin interactuar con la pestaña de administración, su KPI de utilización cambió de **12,50 % a 12,12 %** (oferta de 32 a 33 h) y el gráfico de capacidad recibió el dato nuevo de 1 h ofrecida para ese día. El cambio se observó en unos 5 s desde la confirmación y se conservaron los filtros. Se comprobó el cambio de cuenta sin repetir contraseña y que los filtros no pasaran al nuevo rol. Se revisó Analítica de ambos roles a 1440 px en claro y oscuro, con los tres gráficos y etiquetas de KPI completas.
- En esa misma prueba, al retirar la designación del administrador en la base desechable, el siguiente refresco devolvió la pestaña al login y desmontó los gráficos sin afectar a las otras sesiones. Capturas: `~/.hermes/cache/scratch/estacionamientos-evidencia/entrega3-integracion/`.
- La regresión final pasó **139 pruebas**, incluidas tres pruebas locales de reinicio que no se versionan. Se verificaron `pip check` y los SHA-256 de las cinco SQLite originales y ambos archivos locales de reinicio. Sin dependencias nuevas ni push.

### Preparación y arranque

```sh
.venv/bin/python -m scripts.generar_historial_entrega3 --db data/entrega3_demo.sqlite3 --seed 3082026
ESTACIONAMIENTOS_DB=data/entrega3_demo.sqlite3 ESTACIONAMIENTOS_DESARROLLO=1 \
  .venv/bin/python -m streamlit run main.py --server.address 127.0.0.1 --server.port 8502
```

Usa una ruta nueva y elige en terminal una contraseña exclusiva para las tres cuentas ficticias (`demo3_admin`, `demo3_owner`, `demo3_cliente`). Una prueba en pseudoterminal verificó la entrada sin eco, los permisos privados del archivo SQLite y el acceso de los tres roles. Las copias de validación no se versionan. Véase [el recorrido de demostración](DELIVERY_3.md#preparación-y-demostración-local).

### Limitaciones

- El historial sintético no representa demanda observada. La utilización mide capacidad asignada, no ocupación física. Los montos no son pagos. Los períodos sin historial suficiente se indican como no disponibles para utilización; el propietario no recibe la parte de la cohorte de cancelaciones sin vínculo a sus espacios.
- El temporizador funciona mientras Analítica está abierta y conectada. Los navegadores pueden retrasar temporizadores de pestañas en segundo plano. Developer Mode debe permanecer en loopback, sin proxy ni túnel. No se repitió la auditoría completa de vistas ni se probó carga concurrente a escala.

## Registro de la implementación aislada (`ada4784`)

Trabajo inicial en `.worktrees/entrega3-dashboard`, rama `entrega3/dashboard-opcion-a`, basado en `4ee8516601a519847eae6a2d24b07075f7b212b7`. Los comandos y resultados siguientes describen esa fase histórica.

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

En `ada4784`, el generador exigía destino inexistente y mostraba credenciales ficticias para `demo3_admin`/`demo3_owner`. La app sólo aceptaba administrador/propietario autenticado y marcaba la base sintética. Streamlit ya traía pandas; no se agregó dependencia al proyecto.
