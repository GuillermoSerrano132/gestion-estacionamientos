# Alcance de la Entrega 2

## Estado del documento

Las tres funcionalidades obligatorias provienen de la pauta de la Entrega 2. Para el módulo de Benjamin Zamora se acordaron e implementaron las dos funcionalidades del propietario, Streamlit, SQLite local, acceso mediante cuentas (integrado posteriormente) y la contingencia con reubicación o cancelación y devolución. Las adicionales de cliente y administrador siguen siendo propuestas pendientes de acuerdo e implementación por el equipo.

## Objetivo

Desarrollar en Python un prototipo funcional de Gestión Eficiente de Estacionamientos. El módulo del propietario utiliza Streamlit como interfaz y SQLite para guardar los datos entre ejecuciones. La integración de las partes restantes debe coordinarse con el equipo.

## Seis funcionalidades

| Usuario | Tipo | Funcionalidad |
| --- | --- | --- |
| Propietario | Obligatoria | Liberar y bloquear su estacionamiento por período. |
| Propietario | Adicional implementada | Registrar un estacionamiento. |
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
| Benjamin Zamora | Las dos funcionalidades del propietario y sus validaciones. |
| Compañero por definir | Funcionalidades del cliente. |
| Compañero por definir | Funcionalidades del administrador. |
| Todos | Acordar reglas e interfaces, probar su parte y participar en pruebas integradas, documentación y demostración. |

Antes de integrar las otras partes, revisar con Guillermo y el equipo el siguiente contrato de datos y operaciones ya utilizado por el módulo del propietario.

### Contrato del módulo del propietario

- `src/database.py`: `inicializar(path)` crea las tablas; `conexion(path, escritura=True)` abre una transacción con claves foráneas activas, serializa las escrituras y revierte ante excepciones. La interfaz usa `data/estacionamientos.sqlite3` por defecto y acepta `ESTACIONAMIENTOS_DB`.
- `registrar_estacionamiento(propietario_id, identificador, ubicacion, tipo, *, path=...)`: devuelve el identificador normalizado; no habilita bloques.
- `cambiar_disponibilidad(propietario_id, identificador, inicio, termino, accion, *, path=...)`: recibe fechas `datetime` locales y acción `liberar` o `bloquear`. Devuelve `reubicadas` (reserva y destino), `canceladas` (reserva y devolución) y `reembolso_total`.
- Ambos rechazan operaciones inválidas mediante `ValidacionError`, sin cambios parciales. El argumento opcional `ahora` permite verificar fechas de manera determinista.
- Tablas: `usuarios`, `propietarios`, `estacionamientos`, `disponibilidad`, `reservas`, `historial` y `reembolsos`. El esquema completo se comparte como código en `src/database.py`, no como un archivo SQLite versionado.
- `estacionamientos`: identificador único sin distinción de mayúsculas, propietario, ubicación, tipo y fecha de creación. Tipos del prototipo: Estándar y Accesible.
- `disponibilidad`: clave `(estacionamiento_id, inicio)`, un registro por bloque de 30 minutos, con `disponible` 0 o 1. Ausencia de registro significa no habilitado. Las operaciones del propietario no modifican bloques que ya comenzaron.
- `reservas`: cliente, estacionamiento, inicio, término, estado y monto entero en CLP. Estados compartidos actuales: `vigente`, `cancelada`, `finalizada`. Las fechas persistidas deben usar ISO local `YYYY-MM-DDTHH:MM:SS`, sin zona, y los intervalos son `[inicio, término)`.
- Al integrar al cliente, su operación debe validar alineación de 30 minutos, disponibilidad completa y ausencia de reservas `vigente` superpuestas dentro de la misma transacción de escritura. La escritura SQL directa no ofrece esas validaciones de negocio.
- Un bloqueo procesa reservas vigentes superpuestas. Busca destinos del mismo tipo, ordenados por identificador, habilitados en todo el período restante y sin reservas incompatibles. Para una reserva en curso incluye el bloque actual; no exige disponibilidad pasada ni cambia su horario o monto.
- Si no hay destino, cancela inmediatamente sin borrar la reserva. Registra una devolución única: total antes del inicio; proporcional a los segundos restantes si comenzó, redondeada al peso más cercano, mitades hacia arriba. No realiza pagos.
- Bloqueo y contingencia son atómicos. `historial` conserva origen, destino, reserva, período afectado, motivo y fecha; `reembolsos` conserva reserva, fecha, monto y motivo. Una reserva cancelada no genera otra devolución al repetir un bloqueo.
- `src/demo.py` genera datos ficticios opcionales para probar reubicación y cancelación. No implementa la funcionalidad del cliente ni reemplaza la asignación manual del administrador.
- La interfaz exige iniciar sesión y obtiene el propietario de la cuenta autenticada. El registro público admite propietario o cliente, nunca administrador. Las operaciones existentes siguen validando la pertenencia del estacionamiento. Ver `docs/usuarios.md` para el alcance de sesiones y cuentas.
- El CSV trasladado desde Hito Evaluativo se conserva como histórico de referencia (`1` libre, `0` ocupado); no se importa a las tablas operativas. El filtro histórico y el límite de reservas siguen pendientes de la integración del cliente.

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

1. Aprobar las funcionalidades adicionales del cliente y administrador y confirmar responsables.
2. Coordinar la integración de sus interfaces con Streamlit y SQLite.
3. Precisar condiciones de cancelación y liberación anticipada solicitadas por el cliente. La devolución por bloqueo del propietario ya está definida arriba.
4. Revisar con el equipo la compatibilidad por tipo utilizada en la contingencia y su integración con la asignación del administrador.
5. Delimitar la aplicación del filtro histórico, el límite de cupos y las demás reglas propias.
6. Revisar el contrato de tablas, estados y operaciones del propietario antes de integrar los otros módulos.

## Fuera del alcance inicial

No se implementarán pagos reales, integración con barreras de acceso, servicios web ni dashboard. Los reembolsos se representarán como registros del prototipo, sin movimientos reales de dinero.

## Evidencias para la entrega

- Código fuente y datos suficientes para demostrar el sistema.
- Documento técnico de hasta cuatro páginas según la pauta.
- Demostración ejecutable de las seis funcionalidades y al menos una contingencia u operación inválida.

## Referencias

- Entrega 1: InformeGestionFINAL y requisitos_y_funcionalidades_2.md, incluidos en Primer_Entregable.zip.
- Pauta: Propuesta_Entrega_2_Simplificada_Estacionamientos.pdf.
