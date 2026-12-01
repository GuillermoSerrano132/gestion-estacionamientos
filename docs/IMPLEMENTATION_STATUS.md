# Estado de implementación

El [objetivo](IMPLEMENTATION_GOAL.md) y el [sistema de diseño](DESIGN_SYSTEM.md) definen el alcance. Trabajo local en `refactor/ui-ux`, sin push ni merge.

## Segunda iteración · 30 de noviembre de 2026

- En `6d69606`, al pasar de «Reservar» a administración seguía visible la barra de cliente. Ahora cada cambio de identidad descarta el estado de la cuenta anterior, vuelve al inicio del rol y vuelve a montar la navegación y los paneles de cuenta. El tema nativo se conserva al alternar.
- Developer Mode valida cada cuenta una vez por pestaña. Antes de reutilizarla contrasta su designación, rol, vínculo de propietario cuando corresponde y revisión de credencial con SQLite. No conserva contraseñas; el cierre de sesión revoca las autorizaciones de la pestaña. El modo sigue deshabilitado por defecto y limitado a loopback con una base preparada.
- La cabecera del cliente reúne navegación y perfil; el inicio destaca la reserva, las próximas confirmadas y los accesos rápidos. Gestión usa botones laterales con iconos y estado activo, tarjetas de tareas e indicadores con etiquetas de varias líneas. Se mantuvieron los temas nativos, los servicios y las dependencias. No se tocó el dashboard académico.
- Chrome 158 con SQLite desechable: cambios consecutivos entre los tres roles desde vistas no iniciales sin navegación, formularios ni borradores residuales; tres pestañas independientes, revocación al salir y acceso sin Developer Mode en el arranque estándar. Se revisaron los tres inicios en ambos temas a 1440 px y en oscuro a 390 px, con los menús móviles de gestión abiertos. No se detectaron etiquetas truncadas ni desbordamiento global en esas comprobaciones. Capturas locales: `~/.hermes/cache/scratch/estacionamientos-evidencia/iteracion-2/`.
- Ocho pruebas focalizadas de Developer Mode y **130 pruebas de regresión aprobadas** (incluidas tres pruebas locales de reinicio no versionadas), con `ESTACIONAMIENTOS_DB=/dev/null .venv/bin/python -B -m unittest discover -s tests -q` para la regresión. Se verificaron los SHA-256 de las cinco SQLite locales y ambos archivos locales de reinicio. No se repitió la matriz de 126 combinaciones ni se amplió la cobertura a otros navegadores o lectores de pantalla.

## Primera iteración · 30 de noviembre de 2026

Cambios desde `4ee8516`, cerrados en `6d69606`.

### Implementado

- Developer Mode requiere `ESTACIONAMIENTOS_DESARROLLO=1`, servidor enlazado a loopback y SQLite separada preparada expresamente. El selector solo muestra cuentas designadas aún válidas; exige su contraseña y usa el rol de la base. Login, cambio de cuenta y cierre no comparten estado entre pestañas. La CLI de [preparación](../README.md#developer-mode-solo-local) no incorpora contraseñas en argumentos y aprovisiona de forma idempotente sin modificar cuentas existentes.
- Se actualizaron login/registro y las vistas cliente, propietario y administración. Cliente usa navegación superior; gestión, navegación lateral contraíble. Ambos temas se eligen en el menú nativo. `src/ui_comun.py` comparte encabezados, formularios, tarjetas, pasos, mensajes, estados, métricas, tablas y filtros. La cuadrícula de disponibilidad abarca 24 horas y permite acotar el tramo sin cambiar los datos.
- Requisito mínimo Streamlit 1.67 y Python 3.11. No se agregaron dependencias de aplicación, pagos, servicios externos ni indicadores nuevos del dashboard académico. Sin cambios en el esquema de la base operativa; la tabla de designación existe solo en bases preparadas para desarrollo.

### Evidencia de implementación

| Criterio | Comprobación realizada |
|---|---|
| Base y trabajo local | SHA-256 idénticos antes y después para la base operativa, los dos respaldos y `scripts/reiniciar_demo.py`/`tests/test_reinicio_demo.py`. No se arrancó la app contra esa base; todas las sesiones de QA usaron SQLite desechable. |
| Pruebas | `ESTACIONAMIENTOS_DB=/dev/null .venv/bin/python -B -m unittest discover -s tests -q`: **128 aprobadas** (25,492 s), incluidas 3 pruebas locales preexistentes que no se incorporan al commit. Se añadieron 7 pruebas sobre activación, aprovisionamiento, autenticación, sesiones y conservación del borrador. Se reutilizó este resultado al cerrar porque no cambió el código. Siguen las advertencias no bloqueantes de AppTest en modo `bare` y `ResourceWarning` observadas en la línea base. `pip check` y `git diff --check` sin errores. |
| Modo local y seguridad | Chrome con arranque normal y con activación local: no hay selector por defecto, los parámetros URL no lo habilitan y una ruta directa de cliente sin sesión muestra acceso. Tres pestañas reales conservaron sus cuentas y páginas al rechazar un cambio de identidad, cambiar de cuenta con contraseña correcta y cerrar sesión en otra pestaña. La CLI se probó en pseudoterminal sin eco y rechaza entrada redirigida sin crear base. |
| Flujos B2C y B2B | Chrome: cliente solicitó B2C, administración asignó, cliente actualizó, confirmó el estado y canceló; la cancelación de la reserva quedó en SQLite. Otro recorrido comprobó solicitud de autorización B2B, confirmación por administración y nueva solicitud de reserva B2B pendiente. La validación de acceso en Chrome registró admisión y denegación en SQLite. |
| Propietario | Chrome: alta de espacio, liberación, bloqueo con confirmación e historial persistido. AppTest y pruebas de servicios cubrieron la cuadrícula, intervalos que cruzan medianoche, reubicación/cancelación por contingencia, pertenencia e independencia entre participación B2B y oferta. |
| Selección manual de horario | Prueba focalizada en Chrome 158.0.8127.38 con SQLite desechable: en el paso 2 se cambió de 09:00 a 14:00 con el teclado en el control visible «Hora de inicio». El paso 3 mostró 14:00 como hora de inicio, sin excepciones ni envío de la solicitud. No se repitieron los recorridos ni la matriz visual ya verificados. |
| Revisión visual | Python 3.14.6, Streamlit 1.67.0, Chrome 158.0.8127.38 y Playwright aislado en el directorio temporal (no en `requirements.txt`). Se renderizaron y capturaron 21 vistas/estados de entrada × 2 temas × 3 anchos (1440, 768 y 390 px): 126 combinaciones, sin excepciones de Streamlit ni desbordamiento horizontal global al estabilizarse el layout. Se inspeccionaron la matriz móvil oscura y capturas representativas a tamaño de lectura. Se ejercitó el selector nativo en ambas direcciones y un recorrido inicial por teclado. La evidencia visual local está en `~/.hermes/cache/scratch/estacionamientos-evidencia/`. |

### Límites de la verificación

- No se auditó exhaustivamente WCAG con lector de pantalla, teclado en todos los controles o cada estado visual de cada widget; tampoco se probó con Safari/Firefox ni dispositivos físicos. Los controles propios están en español; algunos rótulos del framework (por ejemplo `Light`, `Dark` y `more`) se conservan para no duplicar su interfaz.
- El servidor de desarrollo no debe exponerse mediante proxy, túnel ni reenvío. No se puede detectar un intermediario local que oculte su presencia. Incluso con el selector habilitado, la contraseña de la cuenta sigue siendo obligatoria.

## Línea base anterior al refactor

| Área | Hallazgo |
|---|---|
| Git | Rama `entrega2-academica`, HEAD `4ee8516`, alineada con la referencia local `origin/entrega2-academica` sin consultar el remoto. Sin cambios versionados preparados ni pendientes. Trabajo local no rastreado: `scripts/reiniciar_demo.py` y `tests/test_reinicio_demo.py`. No se invocó la CLI de reinicio. |
| Estructura | `main.py` inicia SQLite y enruta; `src/` contiene acceso, servicios y vistas; `src/pages_cliente/` contiene rutas del piloto; `data/` aloja SQLite local y el CSV histórico separado; `tests/`, `scripts/` y `docs/` contienen pruebas, utilidades y evidencia académica. |
| Entorno | `requirements.txt`: `streamlit>=1.49,<2`, única dependencia directa de ejecución. Local: Python 3.14.6, Streamlit 1.67.0, SQLite 3.53.2 y pandas 3.1.1 instalado como dependencia indirecta. `requirements-docs.txt`: ReportLab opcional para el PDF. Pruebas con `unittest` y `streamlit.testing.v1.AppTest`, no pytest. |
| Acceso y roles | `src/acceso.py` autentica y mantiene `usuario_id` en `st.session_state`; limpia el estado al iniciar/cerrar y reconsulta la cuenta en cada ejecución. `src/usuarios.py` usa PBKDF2-HMAC-SHA256 con sal; registro público solo de cliente/propietario, administrador por aprovisionamiento interno. Las rutas de cliente revalidan rol y los servicios aplican permisos y pertenencia. No se encontró Developer Mode en el código de entrada/roles. |
| Vistas | Acceso/registro, 5 páginas cliente, 6 vistas propietario y 8 administrador; inventario y elementos críticos en el [objetivo](IMPLEMENTATION_GOAL.md#3-rediseño-completo-inventario-de-vistas-alcanzables). Cliente usa `st.navigation` lateral y los otros roles usan radio lateral. Widgets nativos: formularios, columnas, métricas, alertas, asistente de pasos y dataframes (incluida la cuadrícula horaria de propietario). `.streamlit/config.toml` define un tema personalizado claro, no un par de temas propios. |
| Persistencia | `data/estacionamientos.sqlite3` o ruta de `ESTACIONAMIENTOS_DB`. `src/database.py` agrupa esquema, conexiones con claves foráneas y migraciones 1 (B2B) y 2 (B2C). `inicializar()` abre transacción de escritura e incluye inserciones de perfiles heredados si faltan: no se ejecutó sobre la base de trabajo. Consulta de solo lectura: migraciones 1 y 2 aplicadas; una cuenta por rol, sin inspeccionar credenciales ni comprobar que sean cuentas de prueba. |
| Documentación | No se encontró `.hermes.md` ni otro archivo de instrucciones de agente aplicable al checkout. [AGENTS.md](../AGENTS.md) centraliza reglas y remite al [README](../README.md), [alcance](alcance.md), [contrato](contrato_tecnico_entrega2.md), [cuentas](usuarios.md), [trazabilidad](matriz_trazabilidad_entrega2.md) y [guion](guion_demostracion_entrega2.md), sin sustituir la documentación académica. |

### Verificaciones de la fase documental

- `ESTACIONAMIENTOS_DB=/dev/null .venv/bin/python -B -m unittest discover -s tests -q`: **121 pruebas aprobadas** en 23,291 s (118 versionadas, 3 de la prueba local de reinicio). Las pruebas de integración usan SQLite temporal; `/dev/null` evita que un uso accidental de la variable apunte a la base de trabajo. La salida incluyó advertencias no bloqueantes de `missing ScriptRunContext` y `ResourceWarning` por conexiones SQLite no cerradas; no se investigaron ni modificaron en esta fase.
- SQLite local en modo `mode=ro`: `PRAGMA integrity_check` devolvió `ok`; `PRAGMA foreign_key_check` devolvió 0 incidencias. SHA-256 antes/después de la inspección y suite: iguales para la base, los dos respaldos locales y ambos archivos no rastreados preexistentes.
- `.venv/bin/python -B -m src.demo_entrega2 --help`: mostró opciones sin cargar datos. Se revisó el diff Git y no se usó `pull`, `reset` ni eliminación de archivos del checkout.
- Se comprobaron los 25 enlaces internos y se cotejaron las 19 vistas autenticadas del inventario con las listas `PAGINAS` del código. Para los pares de tokens propuestos, el contraste mínimo calculado fue 6,38:1 en texto y 3,58:1 en foco o bordes funcionales sobre las superficies previstas. Estos resultados no sustituyen la revisión de los controles renderizados.
