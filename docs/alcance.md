# Alcance de la Entrega 2

## Estado del documento

Propuesta inicial para revisar y acordar con el grupo. Las tres funcionalidades obligatorias provienen de la pauta de la Entrega 2. Las tres adicionales son una selección propuesta a partir de la Entrega 1; todavía no están aprobadas por el equipo ni implementadas.

## Objetivo

Desarrollar en Python un prototipo funcional de Gestión Eficiente de Estacionamientos. Se propone utilizar un menú en consola y SQLite para guardar los datos entre ejecuciones. Esta elección técnica está pendiente de acuerdo del equipo.

## Seis funcionalidades

| Usuario | Tipo | Funcionalidad |
| --- | --- | --- |
| Propietario | Obligatoria | Liberar y bloquear su estacionamiento por período. |
| Propietario | Adicional propuesta | Registrar un estacionamiento. |
| Cliente | Obligatoria | Reservar y liberar anticipadamente o cancelar una reserva. |
| Cliente | Adicional propuesta | Extender una reserva. |
| Administrador | Obligatoria | Asignar y reasignar estacionamientos. |
| Administrador | Adicional propuesta | Registrar y resolver incidencias. |

### 1. Propietario: liberar y bloquear

- Declarar los períodos en que su estacionamiento estará disponible.
- Bloquear períodos cuando necesite utilizarlo.
- Comprobar si existen reservas vigentes antes de efectuar el bloqueo.
- Si existe una reserva, aplicar la contingencia acordada: priorizar la reubicación y, si no hay alternativa, registrar la cancelación y el reembolso que corresponda. No borrar la reserva ni su historial.

### 2. Propietario: registrar un estacionamiento

- Registrar un identificador de estacionamiento y vincularlo con su propietario.
- Rechazar identificadores duplicados y datos obligatorios incompletos.
- El registro no habilita automáticamente horarios para reservas.
- Base en la Entrega 1: registro de estacionamientos dentro de las funcionalidades del propietario.

### 3. Cliente: reservar y liberar/cancelar

- Solicitar una reserva indicando inicio y término, en bloques de 30 minutos.
- Comprobar disponibilidad durante todo el período y evitar superposiciones.
- Calcular el precio antes de confirmar.
- Permitir cancelar o liberar anticipadamente según las condiciones que acuerde el grupo.
- Actualizar la disponibilidad y conservar el historial de la operación.

### 4. Cliente: extender una reserva

- Solicitar tiempo adicional para una reserva vigente.
- Verificar que el período adicional esté habilitado y no tenga bloqueos ni reservas incompatibles.
- Aplicar las reglas de disponibilidad pertinentes y recalcular el precio.
- Si no se cumplen las condiciones, rechazar la extensión conservando la reserva original.
- Base en la Entrega 1: regla de extensión condicionada a disponibilidad y prioridad del propietario.

### 5. Administrador: asignar y reasignar

- Asociar una reserva a un estacionamiento compatible y disponible.
- Reasignarla frente a una contingencia, verificando todo el período requerido.
- Evitar superposiciones y conservar la asignación anterior si la nueva operación falla.
- Registrar el cambio de estacionamiento, su fecha y hora, y el motivo.

### 6. Administrador: registrar y resolver incidencias

- Registrar una incidencia vinculada a una reserva o estacionamiento, con motivo y fecha y hora.
- Se propone manejar estados abierta y resuelta.
- Resolverla dejando constancia de la medida adoptada y del momento de resolución.
- Su alcance propio es gestionar el registro y seguimiento de la incidencia. Si requiere reasignación, utilizar la funcionalidad anterior en lugar de duplicarla.
- Base en la Entrega 1: gestión de incidencias por retrasos, uso de un espacio incorrecto o conflictos de disponibilidad.

## Reparto propuesto del trabajo

| Responsable | Responsabilidades |
| --- | --- |
| Guillermo | Arquitectura, diseño de la base de datos, acceso común a los datos e integración. |
| Compañero por definir | Funcionalidades del propietario. |
| Compañero por definir | Funcionalidades del cliente. |
| Compañero por definir | Funcionalidades del administrador. |
| Todos | Acordar reglas e interfaces, probar su parte y participar en pruebas integradas, documentación y demostración. |

Antes de programar por separado, acordaremos qué datos recibe y devuelve cada operación y cómo accede a la base de datos común.

## Reglas de la Entrega 1 que orientan el prototipo

- Participación voluntaria y prioridad del propietario.
- Reservas por bloques de 30 minutos.
- Precio de referencia de $1.000 por bloque, configurable.
- Disponibilidad histórica mínima del 75% para el mismo día y horario, sin sustituir la comprobación de disponibilidad actual.
- Máximo inicial de 28 cupos simultáneos, priorizando la disponibilidad histórica.
- Ante una contingencia, intentar reubicar y, si no es posible, devolver el monto correspondiente.
- Tolerancia inicial propuesta de 10 minutos para retrasos.
- Reparto de ingresos de referencia: 65% propietario, 15% administración y 20% plataforma.

Estos parámetros proceden de la propuesta inicial. No constituyen funcionalidades adicionales por sí mismos. El equipo debe delimitar cuáles implementará en este prototipo, manteniendo coherencia con la Entrega 1 y cumpliendo el mínimo de dos reglas propias exigido por la pauta.

## Datos y trazabilidad

- Guardar los datos y recuperarlos al volver a ejecutar el programa.
- Conservar reservas y cambios relevantes: creación, cancelación, liberación y reasignación, con fechas y horas. Registrar también extensiones e incidencias implementadas.
- Conservar estacionamiento, propietario, cliente, inicio, término, estado y valor cuando corresponda.
- Mantener información suficiente para el dashboard de la Entrega 3; no construirlo en esta etapa.
- Compartir en Git el código que crea las tablas y genera los datos de prueba. Cada integrante utilizará su propia base de datos local.
- Preparar los archivos de datos para la entrega final, aunque las bases de datos locales estén excluidas del repositorio mediante .gitignore.

## Acuerdos pendientes antes de implementar

1. Aprobar las tres funcionalidades adicionales y asignar responsables.
2. Confirmar consola y SQLite como herramientas del prototipo.
3. Precisar condiciones de cancelación, liberación anticipada y cálculo de devoluciones.
4. Definir compatibilidad entre estacionamientos y el procedimiento completo de contingencia.
5. Delimitar la aplicación del filtro histórico, el límite de cupos y las demás reglas propias.
6. Acordar tablas, estados válidos y entradas y salidas de las operaciones compartidas.

## Fuera del alcance inicial

No se implementarán pagos reales, integración con barreras de acceso, servicios web ni dashboard. Los reembolsos se representarán como registros del prototipo, sin movimientos reales de dinero.

## Evidencias para la entrega

- Código fuente y datos suficientes para demostrar el sistema.
- Documento técnico de hasta cuatro páginas según la pauta.
- Demostración ejecutable de las seis funcionalidades y al menos una contingencia u operación inválida.

## Referencias

- Entrega 1: InformeGestionFINAL y requisitos_y_funcionalidades_2.md, incluidos en Primer_Entregable.zip.
- Pauta: Propuesta_Entrega_2_Simplificada_Estacionamientos.pdf.
