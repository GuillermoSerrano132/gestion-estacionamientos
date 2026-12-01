# Objetivo de implementación — Refinamiento previo a la tercera entrega

Completar el refinamiento de UX/UI y herramientas de desarrollo sin alterar las funcionalidades ni las reglas de la segunda entrega del Hito Integrativo. Este documento establece el trabajo posterior; la primera fase solo inventaría, documenta y fija una línea base. Las reglas permanentes están en [AGENTS.md](../AGENTS.md) y el progreso en [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md).

## 1. Developer Mode local

- Deshabilitado por defecto. Activación explícita por configuración del proceso de desarrollo, no por URL ni widget público. Limitar la ejecución a loopback, sin túneles ni proxies, y hacer que una configuración ausente, inválida o no local deje el modo inaccesible. No asumir que un encabezado de la solicitud prueba que el entorno es local. No activar la función en un entorno publicado.
- El selector ofrece solo cuentas de prueba existentes y designadas explícitamente, una por rol como mínimo. Seleccionar una cuenta agiliza la entrada, no concede sesión: usa la autenticación real de esa cuenta y toma el rol de SQLite, nunca de lo seleccionado en la UI. Mantener la revalidación de identidad y las autorizaciones de los servicios. No añadir un bypass utilizable en producción ni usar credenciales en URLs, argumentos visibles, logs o archivos versionados.
- Permitir cliente, propietario y administrador a la vez en tres pestañas de una misma instancia, conectadas a la **misma ruta SQLite de desarrollo**. Aislar identidad, borradores, claves de widgets, selección de página, mensajes y estado de acciones por sesión. Al cambiar de cuenta o cerrar sesión, limpiar el estado de la identidad anterior antes de montar las nuevas vistas; cancelar o rechazar un cambio no autentica otra cuenta. Mostrar cuenta y rol actuales y distinguir visualmente que el modo local está activo.
- Si faltan cuentas designadas, ofrecer aprovisionamiento explícito mediante un canal de confianza fuera del registro público. Usar secretos introducidos por un canal seguro, el servicio de cuentas existente y una base separada de desarrollo. Repetir la operación no duplica cuentas; si el usuario ya existe con rol o designación distinta, informar el conflicto sin sobrescribir usuario, contraseña, rol, perfil ni datos. No crear cuentas al arrancar ni rellenar la base existente con datos ficticios. La CLI de demo actual prepara una base nueva y no equivale a aprovisionar cuentas en una ya preparada.

## 2. Sistema de diseño y arquitectura

Implementar [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md). Centralizar tokens, estilos acotados, layouts y componentes compartidos. Preferir API pública y configuración nativa de Streamlit antes de CSS global o selectores internos. Mantener modo claro y oscuro coherentes, incluyendo navegación y widgets nativos. Resolver y verificar el rango de compatibilidad de Streamlit antes de exigir APIs nuevas. Separar presentación de reglas de negocio; cualquier refactor conserva servicios, contratos, transacciones y permisos vigentes.

## 3. Rediseño completo: inventario de vistas alcanzables

Inventario leído en `main.py`, `src/acceso.py`, `src/ui_cliente_piloto.py`, `src/pages_cliente/`, `src/ui_propietario.py` y `src/ui_administrador.py` en `4ee8516`. Confirmarlo contra el código al empezar la implementación. Las filas describen pantallas/secciones, no nuevas URLs.

| Rol / vista | Operaciones y estados que se deben conservar |
|---|---|
| Acceso · Iniciar sesión | Ingreso, credenciales inválidas, espera tras intentos fallidos, salida y sesión inválida. |
| Acceso · Crear cuenta | Alta de cliente o propietario, campos y confirmación de clave, éxito y errores; sin alta pública de administrador. |
| Cliente · Inicio | Resumen de solicitudes pendientes y reservas confirmadas vigentes; siguiente paso y explicación de la asignación. |
| Cliente · Reservar | Cuatro pasos: modalidad → fecha y vehículo → revisar solicitud → enviar solicitud. B2C sin convenio; B2B con autorización externa activa y activos elegibles. Alta de vehículo en el paso 2, volver sin perder el borrador, validación y envío. |
| Cliente · Mis reservas | Solicitudes y reservas B2C/B2B, estados, actualización desde SQLite, cancelación según estado y liberación anticipada donde ya está habilitada. |
| Cliente · Vehículos y conductores | Registro, actualización y estado de activos propios. |
| Cliente · Convenios empresariales | Convenios disponibles, solicitud de autorización por conductor/vehículo y consulta de resultados. |
| Propietario · Inicio | Métricas actuales y accesos rápidos para liberar o bloquear. |
| Propietario · Mis estacionamientos | Registro y consulta de espacios propios, sin disponibilidad automática. |
| Propietario · Gestionar disponibilidad | Asistente de cuatro pasos para liberar/bloquear, confirmación de bloqueo, contingencias, períodos que cruzan medianoche y cuadrícula horaria por fecha. |
| Propietario · Mis reservas | Reservas vigentes de sus espacios y estado vacío. |
| Propietario · Historial | Acciones, períodos, espacio/destino y detalle. |
| Propietario · Participación corporativa | Estado y condiciones por espacio; activar/desactivar sin liberar horarios. |
| Administrador · Resumen | Métricas operativas existentes y acceso a solicitudes y asignaciones. |
| Administrador · Solicitudes particulares | Cola B2C, estado, cliente, horario y paso a asignación. |
| Administrador · Asignaciones | Asignación B2C/B2B con candidatos elegibles y flujo de cuatro pasos; reasignación por contingencia solo B2B en esta pantalla, con motivo y trazabilidad. |
| Administrador · Validar acceso | Validación manual B2C y B2B, admisión o denegación y registro; no sustituye la autorización empresarial. |
| Administrador · Historial | Eventos de operación y sus detalles. |
| Administrador · Solicitudes corporativas · B2B | Cola, cliente/empresa, modalidad, horario y estado. |
| Administrador · Empresas y convenios · B2B | Alta de empresa, borrador de convenio, vigencia, cupos, condiciones y cambios de estado. |
| Administrador · Autorizaciones · B2B | Revisar pendientes y registrar confirmación o rechazo externo con evidencia. |

`src/ui_cliente.py` y `src/ui_cliente_particular.py` son interfaces anteriores, no alcanzables desde el menú actual; no rediseñarlas como si fueran pantallas activas ni borrarlas como parte del objetivo. En todas las vistas revisar formularios, mensajes, estados vacíos, títulos, navegación, filtrado y las visualizaciones de disponibilidad. No cambiar una regla para facilitar el diseño: la solicitud no ocupa plaza hasta asignación, la disponibilidad se calcula en intervalos y los servicios siguen comprobando elegibilidad, pertenencia, vigencia, cupo y conflictos según modalidad. No presentar tarifas provisionales como precios cobrados ni añadir pagos.

## 4. Preparación de tercera entrega

Dejar disponibles componentes de métricas, filtros y visualizaciones alimentados por las vistas existentes. No incorporar indicadores, cálculos, tablas de datos ni requisitos del dashboard académico de la tercera entrega que todavía no se han entregado. Conservar las métricas operativas que ya existen.

## 5. Criterios de aceptación y evidencia

| Verificación | Evidencia exigida |
|---|---|
| Preservación | Ejecutar pruebas y recorridos sobre una base temporal o separada; comprobar que la base de trabajo y sus respaldos no cambian (hashes antes/después). Conservar cambios locales. |
| Regresión automatizada | Suite completa `unittest` sin debilitar pruebas. Agregar pruebas para activación ausente/inválida/no local, autenticación real, roles y pertenencia, acceso directo sin permiso, revalidación de cuenta, limpieza durante cambio y cierre de sesión, aislamiento y aprovisionamiento idempotente sin sobrescrituras. AppTest no reemplaza la prueba de pestañas reales. |
| Cliente → administrador → cliente | En la misma base de pruebas: solicitar B2C, comprobar estado pendiente, asignar con cuenta administrativa y volver a cliente; al actualizar, ver la confirmación y ejecutar la cancelación válida. Probar también autorización empresarial, solicitud B2B y validación de acceso según el [guion](guion_demostracion_entrega2.md), incluyendo una denegación. |
| Propietario | Registrar, liberar, bloquear, comprobar cuadrícula e historial, verificar contingencia cuando hay reserva e independencia de la participación B2B respecto a la disponibilidad. |
| Tres pestañas, una base | Con los tres roles abiertos a la vez, cambiar o cerrar una sesión sin cambiar las otras; no reaparecen borradores ni mensajes ajenos. Comprobar que una escritura legítima es visible en las demás al actualizar. Confirmar que el arranque estándar no muestra ni habilita el selector. |
| Revisión en navegador | Recorrer todas las vistas inventariadas en claro y oscuro; comprobar escritorio, tablet y móvil, teclado, foco, navegación, errores, estados vacíos y datos densos. Revisar que no haya errores de ejecución, pérdida de funcionalidad, duplicados ni regresiones; registrar evidencias por vista/tema. |

Registrar en [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) fecha, versión, comando o escenario ejecutado y resultado. Para lo que no se pueda automatizar o realizar realmente, anotar el motivo, el impacto y la comprobación manual pendiente; no marcarlo como aprobado.
