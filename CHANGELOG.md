# Historial de cambios

Registro de los avances integrados al proyecto. Las fechas corresponden a su
incorporación a `main`. Para futuros cambios, agregar la entrada más reciente
al principio e indicar qué se implementó, qué queda pendiente y el PR o commit.

## 2026-10-25

### Cuentas y acceso por rol — PR #2

Commit de implementación: `d602c5b`. Commit de integración: `c882088`.

- Se incorporaron registro de cuentas, inicio y cierre de sesión en Streamlit.
- El registro público permite crear propietarios y clientes; la creación de
  administradores queda reservada al aprovisionamiento interno.
- Cada cuenta nueva de propietario recibe un perfil vinculado y puede registrar
  varios estacionamientos. La interfaz utiliza la identidad autenticada para
  acceder al módulo del propietario.
- Las contraseñas se guardan mediante PBKDF2-HMAC-SHA256 con sal aleatoria.
- La inicialización de SQLite agrega el vínculo `propietarios.usuario_id` a las
  bases anteriores y conserva los perfiles existentes sin asignarlos
  automáticamente a cuentas nuevas.
- Se adaptó la demo para cargar datos en una cuenta de propietario autenticada
  y se agregaron pruebas de cuentas, acceso y flujos de la interfaz.

Contrato y limitaciones: [Cuentas e integración](docs/usuarios.md).

### Módulo propietario con Streamlit y SQLite — PR #1

Commit de implementación: `71f3fad`. Commit de integración: `f728312`.

- Se implementó la interfaz del propietario para registrar estacionamientos y
  liberar o bloquear disponibilidad por bloques de 30 minutos.
- Se incorporó persistencia local en SQLite para propietarios, estacionamientos,
  disponibilidad, reservas, historial y reembolsos. El esquema se comparte en
  `src/database.py`; cada integrante utiliza su propia base local, ignorada en Git.
- Las operaciones de escritura utilizan transacciones y claves foráneas para
  conservar la consistencia de los datos y revertir operaciones fallidas.
- Al bloquear un período con reservas vigentes, se intenta reubicarlas en
  espacios compatibles y disponibles. Si no hay alternativa, se cancelan y se
  registra la devolución correspondiente, sin efectuar pagos reales.
- Se incorporaron datos de demostración y pruebas del módulo propietario.
- Se conservó el CSV histórico como referencia separada; no habilita
  disponibilidad actual ni se importa a las tablas operativas.

Reglas y contrato compartido: [Alcance de la Entrega 2](docs/alcance.md).

### Pendientes tras estas integraciones

- Vicente Peña: implementar e integrar las funcionalidades del cliente.
- Nicolas Portilla: implementar e integrar las funcionalidades del administrador.
- Coordinar el vínculo de las reservas con las cuentas de cliente:
  `reservas.cliente` todavía es un campo de texto.
- Acordar las funcionalidades adicionales de cliente y administrador y las
  reglas pendientes descritas en [alcance](docs/alcance.md).

Las cuentas de cliente y administrador tienen acceso identificado, pero sus
módulos funcionales todavía están pendientes de integración.
