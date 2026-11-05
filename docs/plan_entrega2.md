# Auditoría inicial y plan de cierre — Entrega 2

Fecha de revisión: 5 de noviembre de 2026. Revisión basada en el repositorio local, la pauta simplificada y la rúbrica de la Entrega 2. No se asigna un puntaje: falta ejecutar una demostración integrada y están pendientes dos módulos completos.

Nota de vigencia: este documento conserva el diagnóstico anterior a la aprobación del contrato y a la implementación. No representa el estado actual; consultar `docs/informe_cierre_entrega2.md` para pruebas, cobertura y brechas vigentes.

## Diagnóstico ejecutivo

El proyecto ya tiene una base funcional y verificable para el propietario: registro de estacionamientos, liberación/bloqueo por bloques de 30 minutos, autenticación, persistencia SQLite, historial y contingencia de reubicación o cancelación con devolución registrada. La interfaz identifica correctamente a las cuentas de cliente y administrador, pero todavía muestra que sus módulos están pendientes.

Por tanto, el estado actual es **avance parcial**, no una Entrega 2 integrada. Las seis funcionalidades requeridas no están completas: faltan las dos operaciones propias del cliente y las dos del administrador, además de reservar/cancelar como cliente y asignar/reasignar como administrador. El repositorio tampoco contiene todavía el documento técnico de máximo cuatro páginas ni datos de demostración que recorran las seis operaciones.

## Estado frente a la rúbrica

| Criterio | Evidencia actual | Brecha para nivel sobresaliente |
|---|---|---|
| Funcionalidades obligatorias — 30 | Propietario: liberar/bloquear y gestionar contingencia. Cliente y administrador: módulo pendiente en `main.py`. | Implementar reserva/cancelación y asignación/reasignación con validaciones y estados actualizados. |
| Funcionalidades propias — 15 | Propietario: registrar estacionamiento, operación real, validada y persistida. Cliente: extensión propuesta. Administrador: registrar/resolver incidencias propuesto. | Implementar y demostrar extensión e incidencias; justificar su relación con el modelo original. |
| Reglas, validaciones y contingencias — 15 | Hay intervalos de 30 minutos, prioridad del propietario, compatibilidad por tipo al reubicar, prevención de conflicto en destinos y devolución al cancelar. | Aplicar disponibilidad completa y no superposición en la reserva y reasignación; definir y hacer cumplir al menos dos reglas propias acordadas. |
| Persistencia e historial — 15 | SQLite guarda espacios, disponibilidad, reservas, historial y devoluciones; los bloqueos son transaccionales. | Registrar creación, cancelación/liberación, extensión, asignación, reasignación e incidencia con instante, período, actor y motivo; vincular reserva a una cuenta de cliente. |
| Diseño y calidad — 10 | Separación entre interfaz, acceso, persistencia y lógica del propietario; pruebas existentes para propietario/cuentas. | Mantener el contrato compartido al integrar módulos, evitar SQL de negocio directo en la interfaz y revisar conflictos de estado. |
| Documento técnico — 10 | No se encontró el documento de Entrega 2 en el repositorio. | Crear documento de hasta cuatro páginas consistente con el sistema final. |
| Demostración y defensa — 5 | Hay una carga de demo del escenario de bloqueo, reubicación y devolución del propietario. | Preparar y ejecutar el flujo de los seis casos y una operación inválida/contingencia. |

## Diferenciador recomendado: continuidad de reserva

La propuesta puede destacar por **proteger la continuidad de una reserva cuando el propietario recupera su espacio**. Es coherente con la prioridad del propietario ya definida y con la operación que el código implementa: buscar un espacio compatible que cubra el período restante y, si no existe, cancelar sin borrar el registro y dejar constancia de una devolución proporcional.

Esto permite defender una propuesta basada en confianza y gestión de contingencias, sin cambiar de mercado ni competir por una especialización arbitraria en estacionamientos de lujo. Conviene presentarlo como el principio que articula las funciones, no como una séptima pantalla.

Para que la innovación se vea en toda la entrega:

1. **Propietario — recuperación prioritaria:** al bloquear, el dueño recupera el período; el sistema intenta mantener la reserva del cliente en un espacio del mismo tipo y registra origen, destino y motivo. Ya está implementado en `src/propietario.py`.
2. **Cliente — extensión protegida:** permitir extender solo si los bloques adicionales siguen liberados, no están bloqueados y no se superponen con otra reserva. Si falla una condición, conservar intacta la reserva original. Esta es la funcionalidad propia propuesta en `docs/alcance.md`.
3. **Administrador — resolución trazable:** registrar una incidencia y cerrarla con una medida adoptada; si la medida requiere mover una reserva, usar la operación de reasignación para conservar una única fuente de verdad.

La prioridad del propietario y el registro de cambios ya aportan coherencia; falta validar con el equipo cuáles reglas específicas de la Entrega 1 se declararán como las dos reglas propias y se harán cumplir en código. El límite de 28 cupos y el umbral histórico de 75% aparecen en el alcance documentado, pero no deben presentarse como reglas implementadas hasta acordar su interpretación y conectarlas a una operación concreta.

## Plan concreto de implementación

### 1. Acordar contrato e invariantes

- Una reserva usa intervalos `[inicio, término)`, bloques de 30 minutos y estado `vigente`, `cancelada` o `finalizada`.
- Vincular cada reserva a la cuenta del cliente (ID de usuario), no solo al texto `reservas.cliente`; conservar compatibilidad/migración para registros existentes.
- Toda operación que cambie reserva, disponibilidad o historial ocurre en una transacción SQLite.
- Una reserva solo se confirma si todos los bloques del período están habilitados y no existe reserva vigente superpuesta.
- Cancelar/liberar registra quién, cuándo, motivo, estado previo/nuevo y monto devuelto cuando aplique; no borrar reservas.
- Las funciones de administrador deben exigir una identidad con rol administrador en el punto de entrada. El registro público ya impide autoasignarse ese rol.

### 2. Completar funcionalidades por rol

| Rol | Obligatoria | Propia recomendada | Registro mínimo |
|---|---|---|---|
| Propietario | Liberar/bloquear. Hecho. | Registrar estacionamiento. Hecho. | `historial` ya guarda períodos, actor propietario, contingencia y origen/destino. |
| Cliente | Reservar y cancelar/liberar anticipadamente. Pendiente. | Extender reserva. Pendiente. | Reserva ligada a usuario; eventos de creación, cancelación/liberación y extensión; precio y período antes/después. |
| Administrador | Asignar y reasignar. Pendiente. | Registrar y resolver incidencia. Pendiente. | Asignación anterior/nueva, administrador, motivo, fecha; incidencia abierta/resuelta y medida aplicada. |

### 3. Orden de trabajo sugerido

1. **Cliente primero:** implementar la capa de negocio para buscar espacios compatibles, reservar de forma atómica, cancelar/liberar y extender sin alterar la reserva original si la validación falla. Añadir la pantalla Streamlit con operaciones del usuario autenticado.
2. **Administrador:** implementar asignación inicial y reasignación con comprobación de compatibilidad, cobertura y no superposición; agregar registro/resolución de incidencias, reutilizando la reasignación cuando corresponda.
3. **Datos de Entrega 3:** agregar migración del vínculo de cliente y eventos necesarios. Exportar o preparar CSV desde SQLite al cierre; no usar el CSV histórico como disponibilidad vigente.
4. **Documento técnico:** describir arquitectura real, seis funcionalidades, reglas implementadas, tablas/eventos y decisiones de contingencia (máximo cuatro páginas).
5. **Demostración:** preparar un conjunto pequeño y reproducible que cubra liberación/bloqueo, reserva/cancelación, extensión, asignación/reasignación, incidencia y un fallo por conflicto; mostrar persistencia después de reiniciar.

## Cuidado con los datos históricos

`data/dataset_estacionamientos.csv` contiene observaciones históricas de E01–E50, en intervalos de 30 minutos (`1` libre y `0` ocupado). El código las muestra como antecedentes, pero no se usan para decidir disponibilidad actual. Antes de activar el umbral histórico de 75%, el equipo debe decidir si esa muestra representa los espacios del prototipo y cómo tratar períodos sin observaciones. Mientras no se resuelva, no conviene rechazar reservas actuales usando esa serie histórica.

## Criterio de cierre

La entrega está lista cuando las seis operaciones se ejecutan en una misma versión, actualizan estados e historial de manera consistente, sobreviven al reinicio, aplican dos reglas propias acordadas, el documento técnico describe exactamente ese código y la demostración incluye una contingencia o intento inválido. No basta con que existan formularios o funciones aisladas.
