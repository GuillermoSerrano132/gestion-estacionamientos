# Cuentas, roles e integración

La aplicación es un prototipo académico local con tres roles: propietario, cliente y administrador. `main.py` valida el rol y delega en las interfaces activas: cliente (`src/ui_cliente_piloto.py` y `src/pages_cliente/`), administrador (`src/ui_administrador.py`) y propietario (`src/ui_propietario.py`). `src/ui_cliente.py` y `src/ui_cliente_particular.py` son interfaces anteriores conservadas, no las rutas del cliente en el menú actual.

## Acceso y cuentas

- Desde registro público se crean cuentas de propietario o cliente; no se puede registrar públicamente un administrador.
- El aprovisionamiento interno `crear_usuario(...)` también permite crear usuarios administrador y solo debe invocarlo código de confianza o fixtures de prueba. No es una operación pública de la app.
- `registrar_cuenta(...)` permite únicamente propietario/cliente y crea identidad y perfil de propietario en una transacción.
- El nombre de usuario se normaliza a minúsculas, sin espacios en extremos; acepta 3–40 caracteres ASCII alfanuméricos, punto, guion y guion bajo.
- Contraseñas de 12–128 caracteres se guardan como PBKDF2-HMAC-SHA256 con 600.000 iteraciones y sal aleatoria de 16 bytes por cuenta. No se guardan contraseñas en texto plano.
- `autenticar(...)` devuelve identidad/rol sin hash. `obtener_usuario(...)` revalida el rol y el perfil vinculado al consultar la sesión.
- El propietario recién creado no recibe automáticamente espacios de otra cuenta. Un perfil de propietario sin vínculo de usuario no da acceso autenticado.

## Funciones habilitadas por rol

### Propietario

Registra sus estacionamientos, decide participación voluntaria B2B por espacio y gestiona períodos liberados/bloqueados. La interfaz consulta solo los espacios ligados al perfil autenticado. Una operación de bloqueo verifica reservas vigentes y sigue contingencia implementada de reubicación o cancelación/devolución contable; la interfaz advierte que no procesa pagos.

### Cliente

Selecciona B2C particular (sin convenio) o B2B corporativo. Administra sus propios vehículos y conductores, solicita y consulta autorizaciones externas B2B, solicita/cancela solicitudes pendientes y libera/cancela reservas confirmadas conforme a las reglas implementadas. La solicitud permanece pendiente hasta asignación administrativa; no se afirma que esté confirmada ni que exista cobro.

Si no tiene vehículo, el paso 2 de “Reservar” permite agregar una patente sin salir del asistente. Alternativamente, “Vehículos y conductores” permite registrar/actualizar ambos activos. El vehículo pertenece a la cuenta y registrarlo no cambia una solicitud particular a B2B.

### Administrador

Gestiona empresas y convenios; vigencia, cupos, condiciones y estados; registra evidencia/referencia de autorización empresarial recibida fuera del sistema; asigna solicitudes B2C/B2B, reasigna reservas corporativas y registra validaciones manuales de acceso. Los servicios vuelven a validar el rol, convenio, autorización, disponibilidad, cupo y conflicto: ocultar controles en Streamlit no es la frontera de autorización.

## Seguridad y alcance

Las operaciones mutadoras principales validan identidad/rol dentro de los servicios y persisten cambios con transacciones. El administrador es aprovisionado por un canal interno; la selección de rol de registro público no permite elevar permisos. La confirmación empresarial es un registro de una confirmación externa, no una decisión de la empresa dentro de la app ni una integración automática.

La sesión mantiene el ID de cuenta en `st.session_state`; la base SQLite guarda las cuentas y operaciones, pero el prototipo no implementa cookies de sesión persistente, recuperación de contraseña ni protección global contra intentos automatizados. Es una aplicación local de demostración, no un despliegue de producción ni una protección frente al acceso directo al archivo SQLite.

La base predeterminada es `data/estacionamientos.sqlite3`; `ESTACIONAMIENTOS_DB` permite usar otra ruta. La CLI de demo exige una ruta `--db` inexistente, distinta de la base predeterminada, y no modifica archivos SQLite preexistentes. El CSV histórico está separado de la disponibilidad operativa actual.

## Pruebas

Ejecutar desde la raíz:

    .venv/bin/python -m unittest discover -s tests -v

`tests/test_acceso.py` ejercita registro, inicio/cierre de sesión, aislamiento por cuenta, separación de roles y operaciones UI; pruebas de servicios verifican permisos y persistencia de los flujos B2B/B2C. Las bases de prueba son temporales.
