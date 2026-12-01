# Gestión de Estacionamientos

Proyecto universitario colaborativo desarrollado en Python.

## Objetivo

Desarrollar un sistema para gestionar un estacionamiento,
según los requisitos del trabajo universitario.

## Organización del proyecto

- src/: código del programa y conexión con la base de datos.
- docs/: documentación, diagramas y diseño de la base de datos.
- tests/: pruebas del programa.

## Equipo y responsabilidades

- Guillermo Serrano: Arquitectura, base de datos común e integración de las partes.
- Benjamin Zamora: Propietario: liberar/bloquear estacionamiento y una funcionalidad propia.
- Vicente Peña: Cliente: reservar/cancelar o liberar una reserva y una funcionalidad propia.
- Nicolas Portilla: Administrador: asignar/reasignar estacionamientos y una funcionalidad propia.

## Cómo trabajaremos

- Compartiremos el código mediante este repositorio.
- Cada integrante trabajará en su propia rama.
- Revisaremos los cambios antes de incorporarlos a la rama main.
- Compartiremos los scripts que crean la base de datos.
- Cada integrante tendrá su propia base de datos local para pruebas.
- Los archivos de bases de datos locales no se subirán a GitHub.

## Estado actual

La aplicación incluye módulos por rol para propietario, cliente y administrador. El cliente dispone de solicitudes B2C particulares sin convenio y de un flujo B2B con convenio y autorización externa registrada por administración. Las solicitudes quedan pendientes de asignación hasta que administración confirma un estacionamiento elegible. La verificación de acceso al edificio es independiente de la autorización empresarial.

Consulta el [historial de cambios](CHANGELOG.md) para ver los avances por fecha
y el [alcance de la entrega](docs/alcance.md) para las reglas y los acuerdos de integración.

Las cuentas nuevas de cliente no requieren información empresarial. El rol administrador no se puede crear desde el registro público; debe aprovisionarse por un canal interno.

## Cómo ejecutar el proyecto

Requiere Python 3.11 o superior y Streamlit 1.67 o superior dentro de la serie 1.x. No necesita compilación.
Desde la carpeta del proyecto:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run main.py
```

En Windows, activar el entorno con `.venv\Scripts\activate`.
Abrir `http://localhost:8501` en el navegador.

## Acceso y pruebas

Al abrir la aplicación, selecciona **Crear cuenta** y registra una cuenta de propietario o cliente; después inicia sesión. La contraseña debe tener entre 12 y 128 caracteres. El propietario comienza sin estacionamientos. El cliente entra en **Reservar** y elige **Particular** para solicitar sin convenio, o **Por convenio empresarial** si tiene una autorización activa. La solicitud no garantiza ni ocupa un espacio hasta la asignación administrativa. La tarifa del servicio es provisional: el piloto no muestra precio y no se cobran pagos.

```bash
python -m unittest discover -s tests -v
```

La base local se migra de forma versionada al iniciar. Antes de operar sobre una base preexistente, conserva y verifica la copia de respaldo generada por la migración. Las pruebas usan bases temporales y no requieren modificar la base local.

El fixture de Entrega 2 exige una base nueva: solicita nombres de usuario y contraseñas por terminal para crear tres cuentas (incluida la administrativa interna). Rechaza archivos SQLite existentes y la ruta operativa predeterminada. El comando siguiente muestra opciones, sin crear datos:

```bash
python -m src.demo_entrega2 --help
```

Consulta `docs/guion_demostracion_entrega2.md` antes de cargar datos; usa una ruta SQLite de demostración distinta de la base local de trabajo.

Los datos se guardan localmente en `data/estacionamientos.sqlite3` (o en la ruta
indicada por `ESTACIONAMIENTOS_DB` para la app; la demo acepta `--db`). Git ignora
los archivos SQLite. El CSV histórico se consulta por separado.
Consulta el [modelo de cuentas](docs/usuarios.md) para el contrato de integración.

## Experiencia académica por rol

La cuenta cliente abre una navegación propia: Inicio, Reservar, Mis reservas,
Vehículos y conductores y Convenios empresariales. Reservar guía por modalidad,
fecha/vehículo, revisión y envío. Particular no requiere convenio; el modo
empresarial exige autorización externa activa para el conductor y vehículo.
La solicitud queda **pendiente de asignación** hasta que administración asigne
un espacio; no hay cobro ni tarifa verificada que mostrar en la interfaz.
El propietario prioriza registro, disponibilidad, reservas e historial; su participación
corporativa está al final. Administración muestra solicitudes particulares primero,
asignación y validación de acceso antes de las páginas de convenios B2B.

Para probar sin alterar tu base local, ejecuta desde la raíz:

```bash
ESTACIONAMIENTOS_DB=/ruta/a/tu/piloto.sqlite3 .venv/bin/python -m streamlit run main.py --server.port 8502
```

Abre `http://localhost:8502`, crea una cuenta cliente, inicia sesión y entra en
Reservar. Puedes agregar una patente en el paso 2 sin perder el horario.
Después del envío, consulta Mis reservas. Los cambios de esta sesión se reflejan
con `st.rerun()` y una nueva lectura SQLite; si administración opera desde otra
sesión, pulsa **Actualizar estados**. No se usa recarga completa del navegador
ni caché de solicitudes. Administrador y propietario tienen navegación lateral de
gestión; el cliente, navegación superior. **Mi perfil** muestra la cuenta y permite
cerrar sesión. El menú `⋮` de Streamlit permite elegir el tema claro, oscuro o del sistema.
La implementación usa componentes nativos de Streamlit; la evaluación aislada
de Ant Design no agrega dependencias al proyecto. Ejecuta las pruebas con
`.venv/bin/python -m unittest discover -s tests -q`.

## Developer Mode (solo local)

No está habilitado en la ejecución normal. Empieza con una ruta nueva, distinta
de la base operativa y de sus respaldos. Desde la raíz, ejecuta una vez por rol:

```bash
python -m scripts.preparar_desarrollo --db data/desarrollo_ui.sqlite3 --rol cliente --usuario qa.cliente --nombre 'Cliente de prueba'
python -m scripts.preparar_desarrollo --db data/desarrollo_ui.sqlite3 --rol propietario --usuario qa.propietario --nombre 'Propietario de prueba'
python -m scripts.preparar_desarrollo --db data/desarrollo_ui.sqlite3 --rol administrador --usuario qa.admin --nombre 'Administrador de prueba'
```

El comando pide la contraseña en la terminal sin mostrarla. Repetir la misma
designación no cambia la cuenta ni su contraseña. Una base existente que no se
haya preparado con esta utilidad se rechaza. Si solo quieres preparar la base
vacía, indica únicamente `--db`.

```bash
ESTACIONAMIENTOS_DESARROLLO=1 ESTACIONAMIENTOS_DB=data/desarrollo_ui.sqlite3 \
  python -m streamlit run main.py --server.address 127.0.0.1 --server.port 8502
```

Abre `http://127.0.0.1:8502` en tres pestañas y autentica una cuenta por rol
desde **Developer Mode · Solo local**. En una sesión abierta, el selector está
en **Desarrollo local**. Usa **Validar cuenta** con la contraseña real la primera
vez; después, **Cambiar de cuenta** vuelve a una cuenta validada en esa pestaña
sin pedir la contraseña. Cambiar de cuenta abre el inicio del rol y descarta los
borradores de la cuenta anterior. **Mi perfil → Cerrar sesión** revoca todas las
validaciones de esa pestaña. Las tres comparten SQLite, no la sesión ni los permisos
temporales. No actives este modo en producción ni
publiques el puerto mediante un proxy, túnel o reenvío; la aplicación no puede
detectar un intermediario local que elimine sus cabeceras.

La [matriz de trazabilidad](docs/matriz_trazabilidad_entrega2.md), el
[banco de defensa](docs/banco_defensa_entrega2.md) y la
[evaluación UI/shadcn](docs/evaluacion_ui_shadcn.md) registran evidencias y límites.
El documento técnico final (2 páginas A4, límite de 4) está en
`docs/documento_tecnico_entrega2.pdf`; su fuente está en el Markdown homónimo.
El PDF se regenera con `python -m pip install -r requirements-docs.txt` y
`python scripts/generar_documento_tecnico.py` (herramienta opcional; no es
dependencia de ejecución de la app).
Para la defensa reproducible consultar `docs/guion_demostracion_entrega2.md`:
el fixture prepara espacio/vehículo particular, solicitudes B2B separadas y
una reserva vigente; nunca usar la base de trabajo. El informe final del equipo
de Entrega 1 no está incluido; `Primera Entrega.pdf` es sólo la pauta local.
