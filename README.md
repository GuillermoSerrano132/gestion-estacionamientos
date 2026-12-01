# Gestión Eficiente de Estacionamientos

Proyecto universitario en Python y Streamlit para gestionar el uso temporal de estacionamientos particulares de un edificio residencial. El propietario ofrece horarios, el cliente solicita una reserva y el administrador asigna un espacio disponible.

La aplicación admite reservas **particulares (B2C)** sin convenio y **corporativas (B2B)** mediante convenios con empresas. Una solicitud no confirma un espacio: debe ser asignada por administración. No se realizan pagos reales ni se abren barreras físicas.

## Por dónde empezar

1. Para evaluar esta entrega, instala las dependencias según la sección 1 y sigue directamente la **sección 11**, con sus cuentas y datos preparados.
2. La sección 7 contiene las pruebas y sus resultados.
3. Las secciones 2 a 6 explican el uso general, la creación de otras demostraciones y el registro desde cero.

Los comandos se ejecutan en una terminal, desde la carpeta del proyecto, no dentro del navegador ni del intérprete interactivo de Python. La página se abre en **http://localhost:8501**.

**Para evaluar la Entrega 2:** sigue la [sección 11: datos, recorrido y resultados esperados](#11-guía-para-evaluar-la-entrega-2). La [sección 7](#7-ejecutar-las-pruebas) contiene los comandos y la evidencia de las pruebas automáticas.

## 1. Instalación

Necesitas Python. Git solo es necesario para clonar el repositorio; si recibiste el ZIP, extráelo y abre una terminal en la carpeta que contiene `main.py` y este README. El código requiere Python 3.11 o superior y Streamlit 1.67 o superior dentro de la serie 1.x; la configuración de Windows comprobada utiliza **Python 3.13**. Las dependencias se instalan desde `requirements.txt`.

Cada integrante crea su propio entorno virtual: no copies un entorno de macOS a Windows ni lo subas a GitHub.

### Windows con PowerShell

Si todavía no tienes el repositorio:

```powershell
git clone https://github.com/GuillermoSerrano132/gestion-estacionamientos.git
cd gestion-estacionamientos
```

Si ya lo tienes, abre PowerShell en esa carpeta. Para la primera instalación:

```powershell
py -3.13 -m venv .venv-windows
.\.venv-windows\Scripts\python.exe -m pip install -r requirements.txt
```

Si `py -3.13` no encuentra Python, instala Python 3.13 para Windows antes de continuar. En el editor, selecciona `.venv-windows\Scripts\python.exe` como intérprete del proyecto. Los comandos usan ese ejecutable directamente: no hace falta activar el entorno ni cambiar la política de ejecución de PowerShell.

### macOS con Terminal

Si todavía no tienes el repositorio:

```bash
git clone https://github.com/GuillermoSerrano132/gestion-estacionamientos.git
cd gestion-estacionamientos
```

Si ya lo tienes, abre Terminal en esa carpeta. Para la primera instalación:

```bash
python3 --version
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
```

Comprueba que `python3` sea 3.11 o superior. En el editor, selecciona `.venv/bin/python` como intérprete. No necesitas activar el entorno para usar estos comandos.

## 2. Abrir y cerrar la página

Para abrir la aplicación:

**Windows:**

```powershell
.\.venv-windows\Scripts\python.exe -m streamlit run main.py
```

**macOS:**

```bash
./.venv/bin/python -m streamlit run main.py
```

Abre **http://localhost:8501** si el navegador no se abre automáticamente. Mantén la terminal abierta mientras usas la página. Para detener el servidor, presiona **Ctrl + C** en la terminal.

No tienes que reinstalar dependencias ni crear el entorno cada vez. Por defecto se utiliza `data/estacionamientos.sqlite3`. Si seleccionaste otra base en esa terminal, seguirá utilizándose hasta cambiar la variable indicada en la sección 6.

## 3. Demostración con datos ficticios

La demostración permite explorar los tres roles sin registrar todo desde cero. Usa un archivo separado de la base habitual. **La página y los botones son los mismos; solo cambia el archivo de datos que utiliza la aplicación.**

### Preparar los datos una sola vez

Detén primero el servidor con **Ctrl + C**, si está funcionando.

**Windows:**

```powershell
.\.venv-windows\Scripts\python.exe -m src.demo_entrega2 --db data/practica.sqlite3
```

**macOS:**

```bash
./.venv/bin/python -m src.demo_entrega2 --db data/practica.sqlite3
```

El programa pide usuario y nombre para cada rol. Presiona **Enter** para aceptar los valores sugeridos. Si una cuenta no existe, pide una contraseña y su confirmación. Debe tener entre **12 y 128 caracteres** y no se ve mientras la escribes. No hay contraseñas predeterminadas. Si una cuenta ya existe con el rol correcto, la reutiliza y conserva su contraseña.

| Rol | Usuario sugerido | Qué encontrará |
| --- | --- | --- |
| Administrador | `demo_admin` | Empresa, convenio, autorizaciones y solicitudes para gestionar. |
| Cliente | `demo_cliente` | Conductor, vehículo y solicitudes de reserva. |
| Propietario | `demo_propietario` | Dos estacionamientos con participación corporativa activa. |

La carga genera:

- Estacionamientos `DEMO-B2B-01` y `DEMO-B2B-02`, de tipo Estándar, en el Sector demostrativo.
- Empresa `Empresa Demo Entrega 2` y `Convenio demostrativo`, con cupo de 10 reservas simultáneas.
- `Conductor Demo`, vehículo con patente `DEMO123` y autorización empresarial simulada con referencia `DEMO-EXT-001`.
- Disponibilidad en ambos espacios y dos solicitudes pendientes para **mañana de 10:00 a 11:00**, calculado al generar los datos.
- Una reserva en `DEMO-B2B-02` para probar ingreso. Su período comienza en el bloque actual y termina dos horas después del inicio de ese bloque.

Las dos solicitudes pendientes del generador comparten conductor y vehículo como datos preparados. Para crear solicitudes independientes simultáneas desde la interfaz, registra vehículos distintos: la aplicación rechaza solicitudes superpuestas para el mismo vehículo.

### Abrir la página con esos datos

Ejecuta las dos líneas de tu sistema en la misma terminal:

**Windows:**

```powershell
$env:ESTACIONAMIENTOS_DB = "data/practica.sqlite3"
.\.venv-windows\Scripts\python.exe -m streamlit run main.py
```

**macOS:**

```bash
export ESTACIONAMIENTOS_DB="data/practica.sqlite3"
./.venv/bin/python -m streamlit run main.py
```

Abre **http://localhost:8501** e inicia sesión con el usuario y contraseña elegidos. Usa **Cerrar sesión** para cambiar de rol.

Para reabrir la demo, repite solo los comandos de apertura. Si intentas generarla de nuevo sobre la misma base, el programa se detiene para evitar duplicar los datos. Para una práctica nueva, usa otro archivo tanto en `--db` como en `ESTACIONAMIENTOS_DB`, por ejemplo `data/practica2.sqlite3`.

Las reservas conservan sus fechas originales: reabrir la página al día siguiente no cambia sus horarios. La validación de ingreso exige que la reserva esté dentro de su período vigente.

## 4. Cuentas propias y administrador

### Propietario y cliente

En **Crear cuenta**, selecciona `propietario` o `cliente`, completa los datos y entra desde **Iniciar sesión**. El usuario admite de 3 a 40 caracteres: letras sin tildes, números, puntos, guiones y guiones bajos. La contraseña debe tener entre 12 y 128 caracteres.

Cada cuenta tiene un solo rol. Las nuevas cuentas comienzan sin espacios ni vehículos propios. Para una presentación puedes usar `propietario_clase` y `cliente_clase`.

### Crear un administrador sin cargar la demo

El registro público no permite elegir administrador. Puedes crearlo mediante la función interna del proyecto desde la terminal. Esto **solo crea la cuenta**, sin cargar espacios, empresas ni reservas.

Detén Streamlit. Los siguientes comandos seleccionan una base separada para la clase y crean allí `admin_clase`:

**Windows:**

```powershell
$env:ESTACIONAMIENTOS_DB = "data/clase.sqlite3"
.\.venv-windows\Scripts\python.exe -c "import os; from pathlib import Path; from getpass import getpass; from src.database import DEFAULT_DB, inicializar; from src.usuarios import crear_usuario; p=Path(os.environ.get('ESTACIONAMIENTOS_DB', DEFAULT_DB)); inicializar(p); crear_usuario('Administrador clase', 'admin_clase', getpass('Elige una clave de al menos 12 caracteres: '), 'administrador', path=p); print('Administrador creado')"
```

**macOS:**

```bash
export ESTACIONAMIENTOS_DB="data/clase.sqlite3"
./.venv/bin/python -c "import os; from pathlib import Path; from getpass import getpass; from src.database import DEFAULT_DB, inicializar; from src.usuarios import crear_usuario; p=Path(os.environ.get('ESTACIONAMIENTOS_DB', DEFAULT_DB)); inicializar(p); crear_usuario('Administrador clase', 'admin_clase', getpass('Elige una clave de al menos 12 caracteres: '), 'administrador', path=p); print('Administrador creado')"
```

Escribe y guarda la contraseña; no aparecerá mientras la escribes. Ejecuta la creación una sola vez. Si el usuario ya existe, el sistema lo rechaza sin reemplazar su contraseña.

Después abre Streamlit con el comando de la sección 2, **en la misma terminal**, para conservar la selección de `data/clase.sqlite3`. Crea propietario y cliente desde la página. Las tres cuentas deben estar en la misma base para interactuar.

Si quieres crear el administrador en tu base habitual, utiliza `data/estacionamientos.sqlite3` en lugar de `data/clase.sqlite3` en la línea que selecciona la base.

## 5. Qué hacer en la página

### Propietario

| Pestaña | Operación |
| --- | --- |
| Registrar estacionamiento | Crear un espacio con identificador, ubicación y tipo. |
| Participación corporativa | Activar o desactivar su participación B2B y registrar condiciones. |
| Liberar / bloquear | Ofrecer períodos para reservas o bloquearlos para uso del propietario. |
| Historial | Consultar operaciones, reubicaciones y cancelaciones. |

Registrar un espacio o activar participación corporativa **no libera horarios**. Debes habilitarlos en **Liberar / bloquear**. Usa períodos futuros en bloques de 30 minutos, por ejemplo mañana de 12:00 a 13:00. Un bloqueo sobre una reserva vigente intenta reubicarla; sin alternativa compatible, la cancela con el registro correspondiente.

### Cliente

Elige **Particular (B2C)** para solicitar sin empresa ni convenio. Selecciona vehículo, fecha, hora y duración. Puedes consultar solicitudes y cancelar una solicitud pendiente o una reserva confirmada.

Para agregar un vehículo, la pantalla actual ofrece el registro en **Corporativa (B2B) → Conductores y vehículos → Agregar vehículo**. Después vuelve a **Particular (B2C)**: registrar allí la patente no obliga a usar un convenio.

En **Corporativa (B2B)** encontrarás:

- **Conductores y vehículos:** registrar y actualizar los datos propios.
- **Autorizaciones de empresa:** solicitar autorización para un convenio y consultar el resultado registrado por administración.
- **Solicitudes y reservas:** solicitar con autorización activa, cancelar una solicitud o cancelar/liberar una reserva.

Solicitar no confirma un espacio. Administración debe asignarlo. El cliente no puede aprobar su propia autorización ni utilizar conductores o vehículos de otra cuenta.

### Administrador

| Pestaña | Operación |
| --- | --- |
| Empresas y convenios | Crear empresas y convenios; activar, suspender o cancelar según su estado. |
| Autorizaciones externas | Registrar aprobación o rechazo recibido de la empresa, referencia y vigencia. |
| Asignaciones y acceso | Asignar solicitudes B2C/B2B, reasignar reservas corporativas y validar ingresos. |

La empresa no tiene cuenta en la aplicación. Su confirmación se recibe fuera del sistema y el administrador la registra. En una práctica, identifica la referencia como ficticia. La autorización debe cubrir el período completo de la reserva.

La reasignación manual de esta pantalla se aplica a reservas corporativas. Para validar ingreso, la reserva debe estar vigente en ese momento. Se comprueban conductor y patente en B2B, y patente en B2C. La decisión queda registrada; no abre una barrera.

### Recorrido desde cero para ensayar

1. **Propietario:** registra dos espacios, activa su participación corporativa y libera mañana de 12:00 a 13:00 en ambos.
2. **Administrador:** registra una empresa, crea un convenio que cubra mañana y actívalo con **Aplicar cambio de estado**.
3. **Cliente:** registra conductor y vehículo y solicita autorización para ese convenio.
4. **Administrador:** registra la respuesta empresarial simulada y una vigencia que cubra el horario de mañana.
5. **Cliente:** solicita la reserva corporativa para mañana de 12:00 a 13:00.
6. **Administrador:** en **Asignaciones y acceso**, selecciona la solicitud y pulsa **Buscar espacio y asignar**. Después prueba reasignarla al segundo espacio, indicando un motivo.
7. **Cliente:** revisa la confirmación y prueba cancelar la reserva.
8. Detén y abre Streamlit con la misma base: las cuentas y operaciones deben conservarse.

Para B2C, basta con liberar un espacio, registrar un vehículo y solicitar como particular. Administración confirma desde **Solicitudes particulares (B2C) → Buscar espacio y asignar reserva particular**. No requiere convenio ni autorización empresarial.

## 6. Dónde se guardan los datos

| Archivo o carpeta | Contenido |
| --- | --- |
| `data/estacionamientos.sqlite3` | Base habitual. Se crea al iniciar si no existe y no seleccionaste otra ruta. |
| `data/practica.sqlite3` | Base ficticia, si la generaste siguiendo esta guía. |
| `data/clase.sqlite3` | Base separada para registrar el recorrido de clase, si la creaste. |
| `data/dataset_estacionamientos.csv` | Historial de 50 espacios durante cuatro semanas laborales, en 720 intervalos de 30 minutos. `1` significa libre y `0` ocupado. No registra automáticamente esos espacios ni habilita horarios en la página. |
| `tests/` | Código que crea bases temporales para las pruebas automáticas y las elimina al terminar. Esos datos no son la demo de la página. |

SQLite conserva cuentas, espacios, vehículos, solicitudes, reservas e historial **aunque cierres el navegador, detengas el servidor o apagues el equipo**. Puede ser necesario iniciar sesión nuevamente, pero los registros permanecen. Si abres otra base, verás otras cuentas y datos.

`ESTACIONAMIENTOS_DB` selecciona la base de la página. `--db` selecciona dónde el generador prepara sus datos. Para ver la demostración, ambas rutas deben coincidir. Las rutas relativas se interpretan desde la carpeta donde ejecutas los comandos.

Cada computadora tiene sus propios archivos SQLite. `.gitignore` evita agregarlos accidentalmente a GitHub; el código y el CSV histórico sí se comparten. No copies un entorno virtual para compartir datos.

### Volver a la base habitual

Detén el servidor con **Ctrl + C** y ejecuta:

**Windows:**

```powershell
Remove-Item Env:ESTACIONAMIENTOS_DB -ErrorAction SilentlyContinue
.\.venv-windows\Scripts\python.exe -m streamlit run main.py
```

**macOS:**

```bash
unset ESTACIONAMIENTOS_DB
./.venv/bin/python -m streamlit run main.py
```

Estos comandos dejan de seleccionar la base alternativa; no borran sus archivos. En una terminal nueva, establece de nuevo `ESTACIONAMIENTOS_DB` si quieres usar la base de práctica o clase.

La inicialización aplica migraciones versionadas. Antes de la migración corporativa inicial de una base existente, se genera una copia `*.pre-migration-1.sqlite3`. Conserva respaldos antes de migrar datos importantes; el programa no genera una copia nueva en cada inicio.

## 7. Ejecutar las pruebas

**Windows:**

```powershell
.\.venv-windows\Scripts\python.exe -m unittest discover -s tests -v
.\.venv-windows\Scripts\python.exe -m compileall -q main.py src tests
.\.venv-windows\Scripts\python.exe -m pip check
```

**macOS:**

```bash
./.venv/bin/python -m unittest discover -s tests -v
./.venv/bin/python -m compileall -q main.py src tests
./.venv/bin/python -m pip check
```

La suite debe terminar con `OK`. `compileall` puede terminar sin imprimir nada: significa que no encontró errores de sintaxis. `pip check` revisa la compatibilidad de las dependencias instaladas.

Verificación del **10 de noviembre de 2026** en Windows, con Python 3.13.7 y Streamlit 1.67.0:

| Comprobación | Resultado observado |
| --- | --- |
| `unittest discover -s tests -v` | **102 pruebas aprobadas**, resultado `OK`. Incluyen servicios y pantallas mediante Streamlit AppTest. |
| `compileall -q main.py src tests` | Sin errores de sintaxis. |
| `pip check` | `No broken requirements found.` |
| Base preparada para revisión | Integridad SQLite `ok`, sin errores de claves foráneas; autenticación correcta de las tres cuentas de prueba. |
| Recorrido completo de la sección 11 con Streamlit AppTest | **10 pasos aprobados** sobre una copia temporal: formularios de los tres roles, solicitudes B2B/B2C, autorización, convenio, asignación, reasignación, cancelación, acceso, contingencias y persistencia. |
| Validación de acceso en esa copia | Patente correcta: `allowed`; patente incorrecta: `denied`, motivo `patente_no_coincide`. |
| Conservación de la preparación | La base original conservó su huella SHA-256 después de las comprobaciones; repetir el generador sobre el mismo archivo fue rechazado sin modificarlo. |

Las pruebas automáticas cubren permisos por rol, pertenencia de vehículos y espacios, disponibilidad completa, superposiciones, convenios y autorizaciones, idempotencia, reversión ante fallos, historial, migraciones y recuperación de datos al reabrir SQLite. El ensayo completo de la sección 11 se realizó mediante los formularios de Streamlit AppTest, sobre una copia de la base preparada, y consultando sus resultados persistidos. La verificación del 7 de noviembre también incluyó el arranque del servidor. Estos resultados no sustituyen ejecutar las pruebas en el entorno de quien evalúa ni la demostración funcional en vivo.

Para repetir el ensayo completo sin modificar la base de entrega:

```powershell
.\.venv-windows\Scripts\python.exe preparacion_entrega/verificar_recorrido.py
```

En macOS, usar `./.venv/bin/python preparacion_entrega/verificar_recorrido.py`. El resultado esperado es `10 pasos aprobados`. Si las fechas ya pasaron, generar una preparación nueva según la sección 11 y seleccionarla con `--db preparacion_entrega/nueva_revision.sqlite3`. El [registro del ensayo](preparacion_entrega/resultado_recorrido.txt) acompaña el paquete.

Los escenarios de 22 solicitudes con 28 plazas y de 35 con 28 son pruebas de capacidad, no un límite general de 28 espacios de la aplicación.

## 8. Problemas frecuentes

| Situación | Qué revisar |
| --- | --- |
| `No module named streamlit` | Instala y ejecuta con el mismo Python del entorno indicado en esta guía. |
| No se encuentra `main.py` o el ejecutable del entorno | Abre la terminal en la raíz de `gestion-estacionamientos` y comprueba que completaste la instalación. |
| PowerShell bloquea activar el entorno | Usa directamente `.\.venv-windows\Scripts\python.exe`; esta guía no requiere activación. |
| El puerto 8501 está ocupado | Detén el servidor anterior con Ctrl + C, o agrega `--server.port=8502` al comando y abre `http://localhost:8502`. |
| No aparece mi cuenta o mi contraseña no funciona | Comprueba qué base seleccionaste. Las cuentas de práctica y habituales pueden estar en archivos diferentes. |
| Ya existen los datos demo | Abre esa base sin regenerarla o prepara otra con un nombre nuevo. |
| No puedo solicitar como particular porque no tengo vehículo | Regístralo en **Corporativa (B2B) → Conductores y vehículos** y vuelve a Particular. |
| La solicitud sigue pendiente | Administración debe asignarla y debe existir un espacio liberado durante todo el período. En B2B revisa también participación, convenio, autorización y cupo. |
| Se rechaza el ingreso | Revisa que la reserva esté vigente ahora y que coincidan los datos del conductor y vehículo según la modalidad. |
| Aparece `missing ScriptRunContext` en AppTest | Es un aviso esperado en las pruebas de Streamlit. Revisa que unittest termine con `OK`; un traceback o `FAILED` sí requiere atención. |

## 9. Estructura y documentación

| Ruta | Uso |
| --- | --- |
| `main.py` | Entrada de Streamlit y distribución por rol. |
| `src/` | Servicios de negocio, cuentas, persistencia, interfaces y generadores de prueba. |
| `tests/` | Pruebas automatizadas de servicios y pantallas. |
| `data/` | CSV histórico y bases SQLite locales. |
| `docs/` | Informe técnico oficial de la Entrega 2. |
| `preparacion_entrega/` | Base ficticia de evaluación, cuentas, resumen y pruebas del recorrido. |

El [informe técnico de la Entrega 2](docs/Informe_Tecnico_Entrega_2.docx) es el documento oficial para evaluación. El ZIP contiene este informe final; los borradores y antecedentes internos de desarrollo quedan fuera del paquete. Las instrucciones y el recorrido funcional vigentes están en este README.

El prototipo no aplica como filtros generales el umbral histórico del 75 % ni el máximo de 28 plazas de la propuesta inicial. Tampoco implementa pagos reales, extensión de reservas, penalizaciones automáticas ni dashboard. Las funciones B2B amplían el planteamiento original; el informe técnico describe la relación y los límites de esta versión.

## 10. Equipo y trabajo compartido

- Guillermo Serrano: arquitectura, base de datos e integración.
- Benjamín Zamora: funcionalidades del propietario.
- Vicente Peña: funcionalidades del cliente.
- Nicolás Portilla: funcionalidades del administrador.

Cada integrante trabaja en su rama y revisa los cambios antes de incorporarlos a `main`. Se comparte el código que crea las tablas y los datos ficticios; cada integrante conserva su propio entorno y base local. Tras recibir cambios, instala las dependencias si cambió `requirements.txt` y ejecuta las pruebas antes de la presentación.

## 11. Guía para evaluar la Entrega 2

### Archivos y datos de evaluación

Leer primero el [informe técnico de la Entrega 2](docs/Informe_Tecnico_Entrega_2.docx). Describe las seis funcionalidades, arquitectura, reglas, datos y límites implementados. Su paginación se comprobó en Microsoft Word el 10 de noviembre de 2026: **cuatro páginas**, revisadas visualmente. Para comprobar las operaciones, ejecutar el siguiente recorrido con la base ficticia preparada y consultar la [guía de datos y cuentas](preparacion_entrega/datos_entrega.md) y el [resumen de solicitudes y reservas](preparacion_entrega/datos_entrega.csv).

La preparación contiene tres estacionamientos (`DEMO-B2B-01`, `DEMO-B2B-02` y `DEMO-B2C-01`), dos vehículos (`DEMO123` y `PART123`), un conductor, una empresa, un convenio y una autorización empresarial simulada. Hay solicitudes pendientes, confirmadas y canceladas en ambas modalidades, tres reservas confirmadas en total y registros de disponibilidad, asignación y cancelación. Las contraseñas siguientes son públicas y exclusivas de estos datos académicos ficticios:

| Rol | Usuario | Contraseña de prueba |
| --- | --- | --- |
| Administrador | `demo_admin` | `DemoAdmin2026!` |
| Cliente | `demo_cliente` | `DemoCliente2026!` |
| Propietario | `demo_propietario` | `DemoPropietario2026!` |

Después de instalar las dependencias según la sección 1, detener cualquier servidor anterior y abrir la preparación desde la raíz del proyecto:

**Windows:**

```powershell
$env:ESTACIONAMIENTOS_DB = "preparacion_entrega/datos_entrega.sqlite3"
.\.venv-windows\Scripts\python.exe -m streamlit run main.py
```

**macOS:**

```bash
export ESTACIONAMIENTOS_DB="preparacion_entrega/datos_entrega.sqlite3"
./.venv/bin/python -m streamlit run main.py
```

Abrir **http://localhost:8501**. Usar **Cerrar sesión** para cambiar de rol. Si no existen las cuentas anteriores, comprobar que el archivo seleccionado sea la preparación correcta.

**Fechas:** la copia inicial se generó el 10 de noviembre de 2026 y sus reservas futuras son para el 11 de noviembre. La reserva de ingreso inmediato tiene un período de dos horas indicado en la guía. Las fechas no cambian al reiniciar: para evaluar otro día o repetir el recorrido sin cambios previos, generar una nueva preparación:

**Windows:**

```powershell
.\.venv-windows\Scripts\python.exe preparacion_entrega/preparar_datos.py --db preparacion_entrega/nueva_revision.sqlite3
$env:ESTACIONAMIENTOS_DB = "preparacion_entrega/nueva_revision.sqlite3"
.\.venv-windows\Scripts\python.exe -m streamlit run main.py
```

**macOS:**

```bash
./.venv/bin/python preparacion_entrega/preparar_datos.py --db preparacion_entrega/nueva_revision.sqlite3
export ESTACIONAMIENTOS_DB="preparacion_entrega/nueva_revision.sqlite3"
./.venv/bin/python -m streamlit run main.py
```

El generador conserva las mismas cuentas y calcula los horarios futuros para el día siguiente. Crea también un `.md` con las fechas, cuentas e identificadores y un `.csv` con los estados iniciales. No reemplaza archivos existentes: para otra ejecución, usar un nombre nuevo. El CSV es una fotografía de la preparación; los cambios posteriores se consultan en la aplicación y SQLite.

### Recorrido y resultados esperados

Seguir este orden sobre una preparación nueva. Usar la fecha futura indicada en su guía. Las acciones modifican esa copia y permiten evaluar las seis funcionalidades mediante operaciones reales.

| Paso y criterio | Acción que debe ejecutarse | Resultado que debe observarse |
| --- | --- | --- |
| 1. Propietario: liberar y bloquear | En **Liberar / bloquear**, liberar mañana de 15:00 a 16:00 en `DEMO-B2B-01`; bloquear de 15:30 a 16:00 y volver a liberar ese tramo. | Los bloques cambian entre disponible y bloqueado, y las operaciones aparecen en **Historial**. |
| 2. Propietario: función propia | En **Participación corporativa**, desactivar y volver a activar `DEMO-B2B-01`. | Cambia la participación B2B y queda registrada; los horarios y reservas existentes se conservan. |
| 3. Cliente: función propia | En **Corporativa (B2B) → Conductores y vehículos**, agregar otro conductor y otro vehículo, por ejemplo `REV123`. En **Autorizaciones de empresa**, solicitar autorización para ese par y el convenio demostrativo. | Los nuevos datos pertenecen a la cuenta y la autorización queda pendiente; el cliente no puede aprobarla. |
| 4. Administrador: función propia y autorización | En **Empresas y convenios**, crear una empresa distinta y un convenio en borrador, luego activarlo. En **Autorizaciones externas**, aprobar la solicitud del paso 3 con referencia ficticia y vigencia que cubra mañana. Conservar el convenio demostrativo original. | La nueva empresa y el convenio quedan guardados; la autorización pasa a activa con su referencia y vigencia. |
| 5. Cliente: solicitar reserva | Crear una solicitud B2B para el nuevo conductor y vehículo de mañana de 15:00 a 16:00. En **Particular (B2C)**, crear otra solicitud para `PART123` en ese horario. | Ambas quedan pendientes de asignación. La particular no exige convenio; ninguna solicitud ocupa por sí sola una plaza. |
| 6. Administrador: asignar y reasignar | En **Asignaciones y acceso**, asignar la solicitud B2B preparada de 10:00 a 11:00. Reasignar esa reserva al otro espacio B2B indicando un motivo. Asignar también la solicitud particular preparada de 12:00 a 13:00. | Se crean reservas confirmadas. La reasignación conserva horario y monto y registra origen, destino y motivo; no hay superposición de espacios. |
| 7. Cliente: cancelar/liberar | Revisar las confirmaciones y cancelar la reserva particular preparada de 13:00 a 14:00, indicando un motivo. Cancelar también una de las solicitudes pendientes creadas en el paso 5. | Los estados cambian a cancelados y los registros permanecen; no se procesa un pago ni una devolución real. |
| 8. Acceso e intento inválido | Antes de que venza la reserva inmediata, usar su ID y conductor indicados en la guía para validar `DEMO123`. Repetir con patente incorrecta. | El acceso correcto es admitido y el incorrecto rechazado con motivo. La aplicación registra ambas decisiones. |
| 9. Contingencia y prioridad del propietario | Bloquear de 10:00 a 11:00 el espacio que contiene la reserva B2B del paso 6. Revisar su nueva ubicación y bloquear después ese otro espacio en el mismo período. | Primero se reubica al espacio compatible disponible. Después, al no quedar alternativa, se cancela la reserva y se conserva la trazabilidad de la contingencia. |
| 10. Persistencia | Detener Streamlit con Ctrl+C y volver a abrirlo seleccionando la misma base. | Cuentas, convenio creado, autorizaciones, cambios de estado, asignaciones e historial se conservan. |

La reserva inmediata del paso 8 debe estar vigente a la hora de probarla. Si la revisión se prolonga, realizar ese paso al principio o generar una nueva preparación.

### Qué evidencia corresponde a cada aspecto evaluado

- **Funcionalidades obligatorias:** operaciones de propietario, cliente y administrador de los pasos 1, 5, 6 y 7.
- **Funciones propias:** participación corporativa, gestión de conductores/vehículos/autorizaciones y empresas/convenios de los pasos 2 a 4.
- **Validaciones y contingencias:** acceso rechazado y recuperación del espacio por su propietario, pasos 8 y 9; pruebas automáticas para permisos, conflictos y concurrencia.
- **Persistencia e historial:** tablas de la aplicación antes y después del reinicio, paso 10, junto con la base SQLite resultante.
- **Diseño y calidad:** separación entre `main.py`, interfaces, servicios y `src/database.py`; comandos y resultados de la sección 7.
- **Documento y defensa:** informe técnico y explicación de las decisiones mientras se ejecutan las operaciones. Las pruebas automáticas acompañan la demostración en vivo.

Los apartados 4 y 5 del informe técnico explican la ampliación B2B y las diferencias respecto de la primera entrega, incluidos el umbral histórico del 75 % y el máximo general de 28 cupos que esta versión no implementa. Esa explicación permite evaluar el alcance declarado; no representa una aprobación de esos cambios por parte de la docente.

**Al preparar el ZIP:** incluir el código, `requirements.txt`, este README, las pruebas, el CSV histórico, el informe técnico y la carpeta `preparacion_entrega/` con el generador, la base ficticia y su guía y resumen. Las bases SQLite están ignoradas por Git: comprobar expresamente que el ZIP incluya la base de evaluación. Excluir entornos virtuales, cachés, `.git` y bases personales.

## 12. Entrega 3: experiencia por rol, Developer Mode y Analítica

Desarrollado en la rama `entrega3-academica`. El detalle del dashboard (opción A) está en [docs/DELIVERY_3.md](docs/DELIVERY_3.md) y su verificación en [docs/DELIVERY_3_STATUS.md](docs/DELIVERY_3_STATUS.md).
### Experiencia académica por rol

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

### Developer Mode (solo local)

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
