# Gestión Eficiente de Estacionamientos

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

Requiere Python 3.10 o superior. No necesita compilación.
Desde la carpeta del proyecto:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run main.py
```

En Windows, activar el entorno con `.venv\Scripts\activate`.

Para una instalación independiente en Windows con PowerShell, se puede usar
un entorno local separado. Estos comandos no requieren activar scripts ni
cambiar la política de ejecución de PowerShell:

```powershell
py -3.13 -m venv .venv-windows
.\.venv-windows\Scripts\python.exe -m pip install -r requirements.txt
.\.venv-windows\Scripts\python.exe -m streamlit run main.py
```

Para ejecutar las pruebas con ese mismo entorno:

```powershell
.\.venv-windows\Scripts\python.exe -m unittest discover -s tests -v
```

Si se utiliza un editor, seleccionar `.venv-windows\Scripts\python.exe` como
intérprete del proyecto en Windows. Cada integrante debe crear su entorno
en su propio equipo; los entornos virtuales no se comparten mediante Git.

Abrir `http://localhost:8501` en el navegador.

## Acceso y pruebas

Al abrir la aplicación, selecciona **Crear cuenta** y registra una cuenta de propietario o cliente; después inicia sesión. La contraseña debe tener entre 12 y 128 caracteres. El propietario comienza sin estacionamientos. El cliente registra un vehículo y elige **Particular (B2C)** para solicitar sin convenio, o **Corporativa (B2B)** para usar una autorización empresarial vigente. La solicitud no garantiza ni ocupa un espacio hasta la asignación administrativa. La tarifa mostrada es provisional y no se cobran pagos.

```bash
python -m unittest discover -s tests -v
```

La base local se migra de forma versionada al iniciar. Antes de operar sobre una base preexistente, conserva y verifica la copia de respaldo generada por la migración. Las pruebas usan bases temporales y no requieren modificar la base local.

El fixture de demostración de Entrega 2 está aislado y solicita los identificadores de las cuentas existentes:

```powershell
python -m src.demo_entrega2 --help
```

Consulta `docs/guion_demostracion_entrega2.md` antes de cargar datos; usa una ruta SQLite de demostración distinta de la base local de trabajo.

Los datos se guardan localmente en `data/estacionamientos.sqlite3` (o en la ruta
indicada por `ESTACIONAMIENTOS_DB` para la app; la demo acepta `--db`). Git ignora
los archivos SQLite. El CSV histórico se consulta por separado.
Consulta [el modelo de cuentas](docs/usuarios.md) para el contrato de integración.
