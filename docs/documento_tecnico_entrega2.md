# Documento técnico — Entrega 2

Proyecto: Gestión eficiente de estacionamientos residenciales con reservas particulares B2C y convenios B2B
Versión académica: rama `entrega2-academica`

Versión para evaluación: `docs/documento_tecnico_entrega2.pdf` (máximo cuatro páginas). Esta fuente describe el mismo sistema.

## 1. Alcance y arquitectura

El prototipo conserva estacionamientos de propiedad individual en un edificio residencial. Ofrece reservas particulares B2C sin convenio y reservas corporativas B2B mediante convenios temporales. Para B2B, la empresa confirma conductor y vehículo por un canal externo; el administrador registra esa confirmación. La administración del edificio valida el acceso por separado. No hay cuentas de empresa, pagos reales, sensores ni control de barreras físicas.

La aplicación usa Python y Streamlit. `main.py` aplica acceso por rol. Las operaciones de dominio son funciones modulares en `src/propietario.py`, `src/propietario_b2b.py`, `src/cliente.py`, `src/administrador_convenios.py`, `src/administrador_reservas.py` y `src/administrador_particular.py`; no existe una jerarquía de clases de dominio obligatoria. `src/database.py` implementa conexión y migraciones SQLite, y `src/equidad.py` ordena candidatos para asignación B2C/B2B. La UI activa está en `src/ui_propietario.py`, `src/ui_cliente_piloto.py` + `src/pages_cliente/` y `src/ui_administrador.py`. Las interfaces legadas `src/ui_cliente.py` y `src/ui_cliente_particular.py` se conservan por compatibilidad, pero no son el flujo principal de `main.py`.

## 2. Seis funcionalidades

| Rol | Obligatoria | Propia de la especialización |
|---|---|---|
| Propietario | Liberar y bloquear bloques de 30 minutos; ante reserva afectada, intenta reubicar o cancela con historial. | Registrar estacionamiento propio con identificador único, ubicación y tipo; el alta no libera horas. |
| Cliente | Solicitar reserva particular, cancelar solicitud o reserva confirmada; la solicitud no ocupa plaza hasta asignarse. | Registrar y modificar conductores y vehículos de su cuenta; el vehículo activo se exige para solicitar. |
| Administrador | Asignar solicitudes particulares y corporativas; reasignar reservas corporativas por contingencia, conservando período y trazabilidad. | Validar manualmente el acceso particular o corporativo contra reserva vigente, horario e identidad/patente; registrar admisión o denegación. |

Las tres funciones propias anteriores modifican datos o registran una decisión. Son elecciones plausibles a partir de los ejemplos de la pauta de Entrega 1 (registro del propietario, identificación del cliente y administración de acceso), NO equivalencias certificadas con el informe del equipo, que no está disponible en este repositorio. La reasignación administrativa implementada es corporativa; la recuperación de una reserva particular por bloqueo la ejecuta el servicio del propietario, no una pantalla administrativa de reasignación B2C.

En B2C se solicita sin convenio y se asigna por el mismo ranking. B2B es una ampliación diferenciadora, no una funcionalidad acreditada por el informe original: propietario activa participación voluntaria; cliente solicita autorización de conductor/vehículo y reserva por convenio; administración gestiona empresas, convenios, cupo, estados y confirmación externa. La autorización activa, referenciada y vigente se exige al asignar B2B. El acceso del edificio es otra decisión manual: no acciona una barrera.

## 3. Reglas de negocio y contingencias

- Los períodos usan hora local sin zona, intervalos semiabiertos `[inicio, término)` y bloques completos de 30 minutos.
- B2B requiere adhesión corporativa activa; B2C no. Ambas modalidades exigen disponibilidad liberada durante todo el período y ausencia de reservas superpuestas.
- El propietario conserva prioridad: bloquear retira disponibilidad. La contingencia busca destino compatible y, en B2B, participante; sin alternativa cancela. La devolución contable del flujo legado no se extrapola a cancelación B2C, cuya liquidación queda pendiente de verificación. No hay movimiento real de dinero.
- La equidad considera utilización relativa por propietario en ventana móvil de 30 días, utilizando segmentos históricos de asignación y oferta registrada; períodos de observación insuficiente usan un orden determinista de minutos observables, antigüedad de asignación e identificador.
- El cupo configurado en cada convenio limita reservas concurrentes de ese convenio. No se activa como regla general del edificio el parámetro 28 ni el umbral histórico 75 %.
- Tarifa de referencia $1.000/bloque y reparto 65/15/20 son estimaciones no cobrables, no confirmadas por el informe original; no hay pagos. La liquidación de cancelaciones del cliente queda pendiente de cotejo.
- La empresa contratante es responsable comercial de sus reservas. El prototipo no presume acuerdos de pago distintos.

## 4. Datos, persistencia y seguridad

SQLite almacena usuarios, propietarios, estacionamientos, disponibilidad, reservas, empresas, convenios, participación, conductores, vehículos, autorizaciones, solicitudes B2B y particulares, asignaciones históricas, validaciones de acceso, eventos operacionales, oferta histórica, idempotencia y devoluciones existentes. La migración B2C aditiva (versión 2) crea `solicitudes_particulares`, agrega `reservas.solicitud_particular_id` y una tabla separada de validación de acceso particular. La modalidad queda explícita en la solicitud particular; las reservas históricas sin solicitud vinculada permanecen sin clasificación. En B2B `reservas.solicitud_id` es nullable por compatibilidad con registros anteriores y tiene índice único parcial. El texto legado `reservas.cliente` no se usa para deducir empresa o identidad.

Las migraciones son aditivas, versionadas y transaccionales; la inicialización crea una copia SQLite antes de migrar una base existente. Las mutaciones de dominio, idempotencia y auditoría se escriben en una misma transacción. Los servicios validan el rol y derivan la cuenta propietaria/cliente desde la sesión autenticada. Las consultas SQL usan parámetros; los datos de formularios se validan antes de mutar.

Las claves idempotentes repiten el resultado previo ante el mismo actor, operación y carga; una clave reutilizada con otra carga se rechaza. Los eventos conservan actor, instante, transición y motivo/detalle mínimo. No se borran reservas ni segmentos anteriores al reasignar.

## 5. Verificación y preparación para demo

La suite `unittest` cubre servicios, migraciones, AppTest de los tres roles, permisos, contingencias, no solapamiento, idempotencia, auditoría y reapertura de SQLite. Los casos 22/28 y 35/28 prueban escenarios, no un límite global. `src/demo_entrega2.py` prepara tres espacios en base aislada: dos B2B con solicitudes pendientes y una reserva vigente para acceso, y uno B2C con vehículo para solicitar y asignar en vivo. La CLI exige un archivo nuevo mediante creación exclusiva; el cargador rechaza roles incorrectos e identificadores ya usados. Ver guion para seis operaciones y una invalidez.

## 6. Relación con Entrega 1 y límites de evidencia

`Primera Entrega.pdf` sí está disponible localmente, pero contiene instrucciones, no el informe final/maqueta del equipo. La pauta pide prioridad del propietario, mecanismo de oferta, datos históricos y funciones por actor; no acredita cuáles tres funciones propias eligió el grupo. `Propuesta_Entrega_2_Simplificada_Estacionamientos.pdf` y la rúbrica confirman las seis operaciones y RN01–RN05. Se debe cotejar el informe original antes de afirmar equivalencia académica, tarifa, reparto, política 75 %, capacidad 28 o reglas económicas de cancelación. El CSV histórico no determina disponibilidad operativa. El B2B es una ampliación posterior y no reemplaza el recorrido particular evaluable.
