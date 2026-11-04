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

Las funcionalidades del propietario están implementadas y conectadas a cuentas con registro, inicio y cierre de sesión. Cliente y administrador tienen acceso identificado; sus módulos siguen pendientes.

Consulta el [historial de cambios](CHANGELOG.md) para ver los avances por fecha
y el [alcance de la entrega](docs/alcance.md) para las reglas y los acuerdos de integración.

## TODO

- [x] Integrar cuentas con el módulo propietario: cada cuenta nueva de propietario tiene un perfil vinculado y puede registrar varios estacionamientos.
- [ ] Coordinar la integración de cliente y administrador. Los perfiles antiguos sin cuenta se conservan; cualquier transferencia debe hacerse explícitamente tras verificar su pertenencia.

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
Abrir `http://localhost:8501` en el navegador.

## Acceso y pruebas

Al abrir la aplicación, selecciona **Crear cuenta**, registra un propietario y
luego inicia sesión. La contraseña debe tener entre 12 y 128 caracteres.
La cuenta comienza sin estacionamientos. No se permite crear administradores
mediante el registro público. Cerrar sesión limpia los formularios y resultados.

```powershell
python -m unittest discover -s tests -v
```

Demo opcional: después de crear tu cuenta, detén Streamlit y ejecuta lo siguiente,
sustituyendo `tu_usuario` por tu nombre de acceso. La contraseña se solicita sin
mostrarla ni incluirla en el comando.

```powershell
python -m src.demo --usuario tu_usuario
python -m streamlit run main.py
```

Inicia sesión con esa cuenta y bloquea DEMO-01 para la fecha indicada por la
terminal de 09:00 a 11:00. Una reserva se reubica en DEMO-02 y la otra se cancela
con devolución registrada de $2.000. Si esos espacios ya existen, el comando
rechaza la carga sin sobrescribirlos.

Los datos se guardan localmente en `data/estacionamientos.sqlite3` (o en la ruta
indicada por `ESTACIONAMIENTOS_DB` para la app; la demo acepta `--db`). Git ignora
los archivos SQLite. El CSV histórico se consulta por separado.
Consulta [el modelo de cuentas](docs/usuarios.md) para el contrato de integración.
