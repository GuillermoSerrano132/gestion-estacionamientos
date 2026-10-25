# Cuentas e integración

## Uso

La pantalla exige iniciar sesión. Desde **Crear cuenta** se puede registrar un
propietario o cliente. La creación de administradores queda reservada a una
operación interna de confianza; no se ofrece en el formulario público.
Cada cuenta de propietario recibe un perfil propio y comienza sin espacios.
Los perfiles y datos demo anteriores se conservan sin asignarlos automáticamente.

El propietario autenticado puede registrar espacios y gestionar disponibilidad.
Cliente y administrador ven una pantalla de módulo pendiente y no tienen acceso
a las pantallas del propietario. Cerrar sesión limpia los formularios, mensajes
y resultados. Cada ejecución de la pantalla reconsulta la identidad y su rol.

## Contrato

- `crear_usuario(nombre, nombre_usuario, password, rol='propietario', path=...)`:
  aprovisionamiento interno de confianza; devuelve ID. Requiere base inicializada.
- `registrar_cuenta(...)`: registro público, solo propietario o cliente.
- El nombre de acceso se normaliza a minúsculas, sin espacios en los extremos,
  y admite de 3 a 40 caracteres ASCII: letras, números, punto, guion y guion bajo.
- La contraseña admite entre 12 y 128 caracteres, sin recortarla. Se guarda
  PBKDF2-HMAC-SHA256 con 600.000 iteraciones y sal aleatoria de 16 bytes por cuenta.
- Cuenta y perfil propietario se crean en una sola transacción. No se reclaman
  perfiles antiguos ni se atribuyen sus estacionamientos al usuario nuevo.
- `autenticar(nombre_usuario, password, path=...)` devuelve `id`, `nombre`,
  `nombre_usuario`, `rol` y `propietario_id`, o `None` si falla. Nunca devuelve hash.
- `obtener_usuario(usuario_id, path=...)` reconsulta la identidad para la sesión.
  Un propietario sin perfil no puede acceder. Los demás roles no reciben perfil.
- `src/acceso.py` implementa las pantallas; `main.py` obtiene el propietario desde
  la identidad de sesión y conserva las operaciones de `src/propietario.py`.

## Persistencia y alcance

La base predeterminada es `data/estacionamientos.sqlite3`, dentro del proyecto.
Allí se guardan cuentas, huellas de contraseñas, propietarios, estacionamientos,
disponibilidad, reservas, historial y reembolsos. La aplicación admite otra ruta
mediante `ESTACIONAMIENTOS_DB`; la demo permite `--db`. Los SQLite se ignoran en Git.
El CSV histórico permanece separado y no habilita horarios actuales.

La sesión guarda solamente el ID de cuenta como identidad en `st.session_state`,
en memoria del servidor para esa sesión de Streamlit. No se implementa recordar
sesión mediante cookies. Al recargar la conexión puede ser necesario volver a
entrar; las cuentas y operaciones guardadas permanecen en SQLite.

Se mantiene un solo rol por cuenta. Las identidades demo de compatibilidad siguen
en la base, pero no son cuentas y no pueden seleccionarse desde la pantalla.
El campo `reservas.cliente` aún es texto, pendiente de integración del cliente.
La limitación de intentos es por sesión (5 fallos, pausa de 30 segundos), no una
protección global contra intentos automatizados. Este es un prototipo local:
no incluye recuperación de contraseña, verificación de identidad de propietarios
ni administración de cuentas desde la interfaz. Las funciones internas que reciben
IDs son para uso del código de confianza, no son endpoints públicos autorizados.

## Pruebas

`python -m unittest discover -s tests -v` usa bases temporales. Incluye flujos de
Streamlit mediante AppTest: registro, acceso, aislamiento entre cuentas, cierre
de sesión, cambios de rol, bloqueo y contingencia con la demo autenticada.
