# Gestión Eficiente de Estacionamientos

Proyecto universitario en Python y Streamlit para gestionar el uso temporal de estacionamientos particulares de un edificio residencial. El propietario ofrece horarios, el cliente solicita una reserva y el administrador asigna un espacio disponible.

La aplicación admite reservas **particulares (B2C)** sin convenio y **corporativas (B2B)** mediante convenios con empresas. Una solicitud no confirma un espacio: debe ser asignada por administración. No se realizan pagos reales ni se abren barreras físicas.

## Por dónde empezar

1. Sigue la instalación de tu sistema operativo.
2. Para explorar con ejemplos y cuentas de los tres roles, prepara la demostración de la sección 3.
3. Para registrar todo desde cero, crea tus cuentas según la sección 4.
4. Sigue el recorrido por los roles de la sección 5.

Los comandos se ejecutan en una terminal, desde la carpeta del proyecto, no dentro del navegador ni del intérprete interactivo de Python. La página se abre en **http://localhost:8501**.

## 1. Instalación

Necesitas Git y Python. El código requiere Python 3.10 o superior; la configuración de Windows comprobada utiliza **Python 3.13**. Las dependencias se instalan desde `requirements.txt`.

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

Comprueba que `python3` sea 3.10 o superior. En el editor, selecciona `.venv/bin/python` como intérprete. No necesitas activar el entorno para usar estos comandos.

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

Verificación del 7 de noviembre de 2026 en Windows: **102 pruebas aprobadas**, con Python 3.13.7 y Streamlit 1.67.0. También se comprobó el arranque del servidor, integridad SQLite y ausencia de errores de claves foráneas en una base temporal. Esto no sustituye ejecutar las pruebas en el entorno de cada integrante.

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
| `docs/` | Informe técnico, pautas y documentación de trabajo. |

- [Informe técnico de la Entrega 2](docs/Informe_Tecnico_Entrega_2.docx): documento Word preparado para revisión y entrega.
- [Informe de la Entrega 1](docs/InformeGestionFINAL.pdf): propuesta original y análisis histórico.
- [Pauta de la Entrega 2](docs/Propuesta_Entrega_2_Simplificada_Estacionamientos%20%281%29.pdf) y [rúbrica](docs/Rubrica_Segunda_Entrega_Estacionamientos%20%281%29.xlsx).
- [Contrato técnico](docs/contrato_tecnico_entrega2.md): entidades, interfaces y decisiones del modelo B2C/B2B; también conserva antecedentes y pendientes de su elaboración.
- [Documento técnico en Markdown](docs/documento_tecnico_entrega2.md), [cierre técnico](docs/informe_cierre_entrega2.md) y [guion de demostración](docs/guion_demostracion_entrega2.md): material de apoyo. Las menciones al informe original como ausente quedaron desactualizadas después de incorporarlo. El guion contiene comandos de macOS; usa los de este README en PowerShell.
- [Alcance inicial](docs/alcance.md), [plan inicial](docs/plan_entrega2.md) y [cuentas e integración](docs/usuarios.md): antecedentes de etapas anteriores. Sus referencias a módulos pendientes no describen todas las pantallas actuales.
- [Historial de cambios](CHANGELOG.md).

El prototipo no aplica como filtros generales el umbral histórico del 75 % ni el máximo de 28 plazas de la propuesta inicial. Tampoco implementa pagos reales, extensión de reservas, penalizaciones automáticas ni dashboard. Las funciones B2B amplían el planteamiento original; el informe técnico describe la relación y los límites de esta versión.

## 10. Equipo y trabajo compartido

- Guillermo Serrano: arquitectura, base de datos e integración.
- Benjamín Zamora: funcionalidades del propietario.
- Vicente Peña: funcionalidades del cliente.
- Nicolás Portilla: funcionalidades del administrador.

Cada integrante trabaja en su rama y revisa los cambios antes de incorporarlos a `main`. Se comparte el código que crea las tablas y los datos ficticios; cada integrante conserva su propio entorno y base local. Tras recibir cambios, instala las dependencias si cambió `requirements.txt` y ejecuta las pruebas antes de la presentación.
