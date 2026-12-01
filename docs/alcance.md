# Alcance y estado de la Entrega 2

## Estado y fuentes

Esta nota describe el estado implementado, no una propuesta pendiente. Se contrastó la pauta simplificada de Entrega 2 (`Propuesta_Entrega_2_Simplificada_Estacionamientos.pdf`, 5 páginas) y la pauta de Entrega 1 disponible (`Primera Entrega.pdf`, 9 páginas). Este último PDF contiene instrucciones de la actividad, no el informe final del equipo. El archivo `Primer_Entregable.zip` y el informe/maqueta citados no están en el checkout; por ello la equivalencia de las funciones propias actuales y las cifras económicas no se declaran verificadas contra la primera entrega.

La pauta de Entrega 2 pide seis funcionalidades (una obligatoria y una propia por cada rol), persistencia, datos estructurados e historial de cambios, RN01–RN05, documento de hasta cuatro páginas y demostración ejecutable. Las funciones propias deben ser operaciones/reglas coherentes con el modelo de negocio de Entrega 1, no solo consultas.

## Seis funcionalidades implementadas

| Rol | Obligatoria | Propia desarrollada en la versión actual |
|---|---|---|
| Propietario | Liberar/bloquear su estacionamiento en períodos; un bloqueo con reserva vigente sigue la contingencia. | Registrar un estacionamiento propio con identificador único, ubicación y tipo, sin liberar horario automáticamente.
| Cliente | Solicitar reserva particular y cancelar solicitud/reserva según estado; la confirmación espera asignación. | Registrar y actualizar sus vehículos y conductores; las solicitudes requieren vehículo activo.
| Administrador | Asignar solicitud B2C/B2B y reasignar una reserva corporativa por contingencia, conservando historial. | Validar manualmente acceso de reserva B2C/B2B, registrar admisión o rechazo con motivo y actor.

El B2B es una ampliación adicional conservada: participación voluntaria del propietario, autorizaciones solicitadas por cliente y convenios/empresas gestionados por administración. Aplica autorización externa activa, cupo concurrente y disponibilidad completa; B2C no requiere nada de ello. Las tres funciones propias académicas son operativas, pero su equivalencia con la propuesta realmente entregada en Hito 1 queda pendiente del informe original. La reasignación administrativa actual es solo B2B; en B2C la contingencia del propietario sí puede reubicar. No se debe afirmar que el administrador reasigna B2C desde su pantalla.

Extensión de reservas e incidencias fueron opciones en el documento de alcance histórico, pero no se implementaron en esta versión ni se afirma que fueran las adicionales aprobadas por el equipo en la primera entrega.

## Reglas operativas y técnicas

- Períodos locales, intervalos semiabiertos `[inicio, término)` y bloques completos de 30 minutos.
- Solo se asignan estacionamientos liberados durante el período completo, compatibles y sin asignación vigente solapada.
- Un vehículo no puede tener solicitudes pendientes o reservas vigentes solapadas, cruzando B2B y B2C.
- El propietario conserva prioridad: al bloquear, se intenta reubicar en espacio compatible y disponible todo el período restante; en B2B se exige participación voluntaria. Sin alternativa, se registra cancelación y consecuencia contable existente. No se realizan pagos.
- Los servicios comprueban permisos por rol y pertenencia, además de las validaciones en UI. Una operación falla sin mutación parcial.
- Las operaciones críticas usan SQLite con transacción de escritura, claves foráneas, eventos/idempotencia según la operación. Migraciones versionadas agregan tablas/relaciones y crean respaldo antes de modificar una base preexistente.
- La solicitud permanece `pending_assignment` hasta que administración elige un espacio elegible. El sistema registra la confirmación de acceso manual; no detecta por sensores entradas, salidas, retrasos ni daños.
- El ranking de equidad distribuye oportunidades entre propietarios dentro del conjunto de candidatos elegibles, según oferta/uso histórico observable y desempates deterministas. No garantiza igualdad de ingresos ni anula prioridades o restricciones.

## Cifras económicas e históricas: nivel de certeza

| Cifra/regla | Estado verificable |
|---|---|
| $1.000 por bloque de 30 minutos | Está en `src/cliente.py` como tarifa de referencia y en metadata de estimación. No se cobra. La pauta pide justificar tarifa; no fija $1.000. Falta verificar el informe real del equipo.
| Reparto 65% propietario, 15% administración, 20% plataforma | Está registrado como referencia porcentual en el código; no hay pagos ni liquidación real. La pauta solicita que el grupo proponga porcentajes pero no establece estos valores. No llamarlo ingreso neto recibido ni darlo por aprobado sin el informe original.
| 75% disponibilidad histórica | No opera como filtro de reservas actual. La pauta dice que el grupo debe definir una política histórica, pero no fija 75%. La cifra en antecedentes/documentos del proyecto requiere validación contra informe y cálculo original.
| 28 cupos | No se activa un límite global del edificio. Los casos 22/28 y 35/28 son fixtures de capacidad; los convenios aplican el cupo configurado propio. La pauta no prescribe 28.
| Análisis de 50 estacionamientos y 15.289 bloques | No se afirma como demanda real observada. El CSV es referencia histórica separada, no habilita espacios ni representa solicitudes comerciales vendidas. La cifra y metodología deben cotejarse con el análisis original si se usan en defensa.

La falta del informe original impide certificar tarifa, porcentajes, pagador, significado contractual de los parámetros históricos, política de cancelación de cliente y equivalencia de las tres funciones propias. La tarifa y distribución se exponen como referencias provisionales no cobrables. En bloqueos del propietario se conservan las reglas de contingencia ya implementadas; en cancelaciones del cliente no se inventa una regla de pago ni se mueve dinero.

## Persistencia, evidencia y alcance restante

`src/database.py` gestiona el esquema. Tablas relevantes incluyen usuarios, propietarios, estacionamientos, disponibilidad, empresas, convenios, participación corporativa, conductores, vehículos, autorizaciones, solicitudes B2B/B2C, reservas, asignaciones, validaciones, eventos e idempotencia. La base predeterminada es `data/estacionamientos.sqlite3`; se puede aislar mediante `ESTACIONAMIENTOS_DB`. La demo `src/demo_entrega2.py` requiere cuentas de los tres roles y crea datos ficticios en una base separada.

La suite automatizada se ejecuta con:

    .venv/bin/python -m unittest discover -s tests -q

La trazabilidad requisito→módulo→prueba está en `docs/matriz_trazabilidad_entrega2.md`; preguntas de defensa en `docs/banco_defensa_entrega2.md`; pasos de demo en `docs/guion_demostracion_entrega2.md`. El documento técnico final en PDF se entrega como `docs/documento_tecnico_entrega2.pdf` y debe mantenerse en máximo cuatro páginas.

Pendientes académicos: incorporar el informe/ZIP de Hito 1 para cerrar trazabilidad de funciones propias y datos económicos; ejecutar en vivo el guion con base limpia (seis funciones, contingencia/invalidez y reinicio); acordar con el equipo/docencia las reglas económicas e históricas antes de presentarlas como decisiones aprobadas. Fuera del alcance: pagos reales, sensores/barreras, detección automática, reputación/sanciones y dashboard analítico de Entrega 3.
