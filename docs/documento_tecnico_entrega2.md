# Documento técnico — Entrega 2

Proyecto: Gestión eficiente de estacionamientos residenciales con reservas particulares B2C y convenios B2B
Versión: 5 de noviembre de 2026

## 1. Alcance y arquitectura

El prototipo conserva estacionamientos de propiedad individual en un edificio residencial. Ofrece reservas particulares B2C sin convenio y reservas corporativas B2B mediante convenios temporales. Para B2B, la empresa confirma conductor y vehículo por un canal externo; el administrador registra esa confirmación. La administración del edificio valida el acceso por separado. No hay cuentas de empresa, pagos reales, sensores ni control de barreras físicas.

La aplicación está desarrollada en Python y Streamlit. `main.py` aplica control de acceso por rol. La lógica del dominio está separada en `src/propietario.py`, `src/propietario_b2b.py`, `src/cliente.py`, `src/administrador_convenios.py`, `src/administrador_reservas.py` y `src/administrador_particular.py`. La persistencia e inicialización versionada están en `src/database.py`; `src/equidad.py` calcula el orden determinista de candidatos compartido por asignaciones B2C/B2B. Las interfaces están en `src/ui_cliente.py`, `src/ui_cliente_particular.py` y `src/ui_administrador.py`.

## 2. Seis funcionalidades

| Rol | Obligatoria | Propia de la especialización |
|---|---|---|
| Propietario | Liberar y bloquear bloques de 30 minutos. El bloqueo tiene prioridad y, ante reservas afectadas, intenta reubicar o cancela dejando trazabilidad. | Activar/desactivar voluntariamente la participación B2B y definir condiciones por estacionamiento. La adhesión no libera horarios ni desplaza reservas. |
| Cliente | Solicitar reserva y cancelar una solicitud o liberar una reserva confirmada. Una solicitud no ocupa estacionamiento hasta ser asignada. | Administrar sus conductores y vehículos; solicitar y consultar la autorización externa asociada al convenio. El cliente no puede aprobarse a sí mismo. |
| Administrador | Asignar solicitudes y reasignar reservas corporativas a otro estacionamiento elegible, conservando período, precio y rastro de origen/destino. | Crear y gestionar empresas y convenios, vigencia, cupo concurrente y condiciones. Suspender un convenio bloquea nuevas solicitudes; no borra reservas existentes. |

En B2B la autorización externa registrada debe estar activa, referenciada y cubrir conductor, vehículo y período. La validación de acceso es una segunda decisión: exige reserva vigente, asignación aplicable y coincidencia de identidad/vehículo. Para B2C se comprueban la reserva vigente y la patente del vehículo registrado. El sistema registra admisión o rechazo manual; no acciona una barrera.

En B2C el cliente registra un vehículo y solicita un intervalo sin convenio ni autorización empresarial. Administración asigna el espacio disponible por el mismo ranking; el acceso se valida manualmente contra la reserva y patente. En B2B se exigen convenio vigente y autorización externa activa para conductor y vehículo.

## 3. Reglas de negocio y contingencias

- Los períodos usan hora local sin zona, intervalos semiabiertos `[inicio, término)` y bloques completos de 30 minutos.
- B2B requiere adhesión corporativa activa; B2C no. Ambas modalidades exigen disponibilidad liberada durante todo el período y ausencia de reservas superpuestas.
- El propietario conserva prioridad absoluta: bloquear retira disponibilidad. Las reservas B2B se intentan mover sólo a otro espacio corporativo voluntario y compatible; sin alternativa, la operación existente registra cancelación y devolución contable, sin mover dinero real.
- La equidad considera utilización relativa por propietario en ventana móvil de 30 días, utilizando segmentos históricos de asignación y oferta registrada; períodos de observación insuficiente usan un orden determinista de minutos observables, antigüedad de asignación e identificador.
- El cupo configurado en cada convenio limita reservas concurrentes de ese convenio. No se activa como regla general del edificio el parámetro 28 ni el umbral histórico 75 %.
- Se conserva la tarifa de referencia de $1.000 por bloque y el reparto 65/15/20 sólo como estimación provisional no cobrable y no confirmada. No se procesan pagos. La liquidación de cancelaciones del cliente queda pendiente de cotejar con el informe original.
- La empresa contratante es responsable comercial de sus reservas. El prototipo no presume acuerdos de pago distintos.

## 4. Datos, persistencia y seguridad

SQLite almacena usuarios, propietarios, estacionamientos, disponibilidad, reservas, empresas, convenios, participación, conductores, vehículos, autorizaciones, solicitudes B2B y particulares, asignaciones históricas, validaciones de acceso, eventos operacionales, oferta histórica, idempotencia y devoluciones existentes. La migración B2C aditiva (versión 2) crea `solicitudes_particulares`, agrega `reservas.solicitud_particular_id` y una tabla separada de validación de acceso particular. La modalidad queda explícita en la solicitud particular; las reservas históricas sin solicitud vinculada permanecen sin clasificación. En B2B `reservas.solicitud_id` es nullable por compatibilidad con registros anteriores y tiene índice único parcial. El texto legado `reservas.cliente` no se usa para deducir empresa o identidad.

Las migraciones son aditivas, versionadas y transaccionales; la inicialización crea una copia SQLite antes de migrar una base existente. Las mutaciones de dominio, idempotencia y auditoría se escriben en una misma transacción. Los servicios validan el rol y derivan la cuenta propietaria/cliente desde la sesión autenticada. Las consultas SQL usan parámetros; los datos de formularios se validan antes de mutar.

Las claves idempotentes repiten el resultado previo ante el mismo actor, operación y carga; una clave reutilizada con otra carga se rechaza. Los eventos conservan actor, instante, transición y motivo/detalle mínimo. No se borran reservas ni segmentos anteriores al reasignar.

## 5. Verificación y preparación para demo

La suite `unittest` cubre servicios, migraciones, UI Streamlit, operaciones inválidas, aislamiento por rol, idempotencia, auditoría y persistencia tras reabrir la base. Incluye pruebas de capacidad con 22 solicitudes/28 espacios y 35 solicitudes/28 espacios; las cifras son escenarios de prueba, no límites de negocio. El fixture `src/demo_entrega2.py` crea datos ficticios en una base aislada, con dos solicitudes pendientes, dos estacionamientos voluntariamente ofrecidos y una reserva vigente para demostrar validación de acceso. Rechaza identidades de rol incorrecto y aborta si detecta identificadores de demo existentes.

## 6. Decisiones todavía pendientes

No se encontró el informe real de la primera entrega; `Primera Entrega.pdf` es la pauta. Antes de consolidar compromisos, el equipo debe cotejar con el informe: tarifa, reparto, reglas económicas de cancelación, significado de 28 y 75 %, equivalencia académica de las funcionalidades propias B2B con lo presentado en la primera entrega, y reglas de llegada/tolerancia/retención de datos. La tarifa, el reparto y la liquidación se mantienen expresamente provisionales; el sistema no realiza pagos.
