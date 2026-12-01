# Gestión Eficiente de Estacionamientos

Proyecto universitario en Python y Streamlit para gestionar el uso temporal de estacionamientos particulares de un edificio residencial. El propietario ofrece horarios, el cliente solicita una reserva y el administrador asigna un espacio disponible.

Admite reservas **particulares (B2C)** sin convenio y **corporativas (B2B)** mediante convenios con empresas. Una solicitud no confirma un espacio: debe ser asignada por administración. No se realizan pagos reales ni se abren barreras físicas.

**Informe final (Entrega 3):** [docs/Informe_Final_Entrega_3.docx](docs/Informe_Final_Entrega_3.docx)

## Contenido

1. [Instalación](#1-instalación)
2. [Ejecutar la aplicación](#2-ejecutar-la-aplicación)
3. [Roles y funciones](#3-roles-y-funciones)
4. [Historial sintético de Entrega 3 y Analítica](#4-historial-sintético-de-entrega-3-y-analítica)
5. [Developer Mode (solo local)](#5-developer-mode-solo-local)
6. [Arquitectura](#6-arquitectura)
7. [Datos y respaldos](#7-datos-y-respaldos)
8. [Pruebas](#8-pruebas)

Los comandos se ejecutan en una terminal, desde la raíz del proyecto. La aplicación se abre en **http://localhost:8501**.

## 1. Instalación

Requiere **Python 3.11 o superior** (comprobado con 3.13). Las dependencias son `streamlit>=1.67,<2` y `pandas>=1.5.3,<4` (ver `requirements.txt`). Cada integrante crea su propio entorno virtual; no lo copies entre sistemas ni lo subas a Git.

**macOS / Linux:**

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
```

**Windows (PowerShell):**

```powershell
py -3.13 -m venv .venv-windows
.\.venv-windows\Scripts\python.exe -m pip install -r requirements.txt
```

No hace falta activar el entorno: los comandos siguientes usan el intérprete del entorno directamente. En Windows, reemplaza `./.venv/bin/python` por `.\.venv-windows\Scripts\python.exe`.

## 2. Ejecutar la aplicación

```bash
./.venv/bin/python -m streamlit run main.py
```

Abre **http://localhost:8501** y usa **Crear cuenta** (propietario o cliente) e **Iniciar sesión**. Detén el servidor con **Ctrl + C**. Por defecto se usa `data/estacionamientos.sqlite3`, que se crea al iniciar. Para usar otra base, define `ESTACIONAMIENTOS_DB`:

```bash
export ESTACIONAMIENTOS_DB="data/practica.sqlite3"      # macOS / Linux
$env:ESTACIONAMIENTOS_DB = "data/practica.sqlite3"      # Windows PowerShell
```

`unset ESTACIONAMIENTOS_DB` (o `Remove-Item Env:ESTACIONAMIENTOS_DB`) vuelve a la base habitual.

### Datos ficticios de demostración (Entrega 2)

```bash
./.venv/bin/python -m src.demo_entrega2 --db data/practica.sqlite3
ESTACIONAMIENTOS_DB=data/practica.sqlite3 ./.venv/bin/python -m streamlit run main.py
```

El comando pide usuario, nombre y una contraseña (12 a 128 caracteres) para cada rol. Carga dos estacionamientos, una empresa con convenio, un conductor con vehículo, solicitudes pendientes y una reserva vigente. No se ejecuta dos veces sobre la misma base.

### Administrador

El registro público no permite elegir administrador. Créalo en la base seleccionada con:

```bash
ESTACIONAMIENTOS_DB=data/clase.sqlite3 ./.venv/bin/python -c "import os; from pathlib import Path; from getpass import getpass; from src.database import DEFAULT_DB, inicializar; from src.usuarios import crear_usuario; p=Path(os.environ.get('ESTACIONAMIENTOS_DB', DEFAULT_DB)); inicializar(p); crear_usuario('Administrador clase', 'admin_clase', getpass('Clave (mín. 12 caracteres): '), 'administrador', path=p); print('Administrador creado')"
```

Las cuentas de los tres roles deben estar en la misma base para interactuar.

## 3. Roles y funciones

| Rol | Qué puede hacer |
| --- | --- |
| **Propietario** | Registrar estacionamientos, liberar o bloquear períodos (bloques de 30 minutos), activar la participación corporativa, consultar reservas e historial y ver la Analítica de sus espacios. Un bloqueo sobre una reserva vigente intenta reubicarla; sin alternativa compatible, la cancela con registro. |
| **Cliente** | Navegación: Inicio, Reservar, Mis reservas, Vehículos y conductores, Convenios empresariales. Reservar guía por modalidad, fecha y vehículo, revisión y envío. Particular no requiere convenio; la modalidad empresarial exige una autorización externa activa. La solicitud queda *pendiente de asignación*. |
| **Administrador** | Asignar solicitudes B2C/B2B, reasignar reservas corporativas, validar ingresos, gestionar empresas, convenios y autorizaciones externas, y ver la Analítica de todos los espacios. |

La empresa no tiene cuenta: su confirmación se recibe fuera del sistema y el administrador la registra. No hay cobro ni tarifa real; los importes del dashboard son estimaciones.

## 4. Historial sintético de Entrega 3 y Analítica

El dashboard de **Analítica** (operacional y económico) está en las vistas de propietario y administrador. Para demostrarlo se genera una base nueva y aislada con 90 días de historial B2C/B2B ficticio, usando los servicios de negocio reales:

```bash
./.venv/bin/python -m scripts.generar_historial_entrega3 --db data/entrega3_demo.sqlite3 --seed 3082026
```

Opciones: `--db` (obligatoria, ruta **inexistente**; el comando nunca sobrescribe archivos), `--as-of AAAA-MM-DD` (fecha de corte, hoy por defecto) y `--seed` (semilla del escenario). La contraseña de las tres cuentas ficticias se pide por terminal, sin eco. Se crean `demo3_admin`, `demo3_owner` y `demo3_cliente`, los espacios `D3-A` y `D3-B` y un caso de reubicación por bloqueo.

Para explorarla con Developer Mode:

```bash
ESTACIONAMIENTOS_DB=data/entrega3_demo.sqlite3 ESTACIONAMIENTOS_DESARROLLO=1 \
  ./.venv/bin/python -m streamlit run main.py --server.address 127.0.0.1 --server.port 8502
```

Abre `http://127.0.0.1:8502`, valida las cuentas en **Developer Mode · Solo local** y entra en **Analítica**. La utilización mide asignación de capacidad, no ocupación física. Nunca uses esta opción sobre una base operativa y marca como ficticios los datos al exponerlos.

`scripts/dashboard_independiente.py` es una entrada opcional que monta solo el dashboard (con autenticación normal) sobre una base independiente: `ESTACIONAMIENTOS_DB=... ./.venv/bin/python -m streamlit run scripts/dashboard_independiente.py`.

## 5. Developer Mode (solo local)

No está habilitado en la ejecución normal. Prepara una base nueva, distinta de la operativa, y designa una cuenta por rol (la contraseña se pide sin eco):

```bash
./.venv/bin/python -m scripts.preparar_desarrollo --db data/desarrollo_ui.sqlite3 --rol cliente --usuario qa.cliente --nombre 'Cliente de prueba'
./.venv/bin/python -m scripts.preparar_desarrollo --db data/desarrollo_ui.sqlite3 --rol propietario --usuario qa.propietario --nombre 'Propietario de prueba'
./.venv/bin/python -m scripts.preparar_desarrollo --db data/desarrollo_ui.sqlite3 --rol administrador --usuario qa.admin --nombre 'Administrador de prueba'

ESTACIONAMIENTOS_DESARROLLO=1 ESTACIONAMIENTOS_DB=data/desarrollo_ui.sqlite3 \
  ./.venv/bin/python -m streamlit run main.py --server.address 127.0.0.1 --server.port 8502
```

Abre tres pestañas, valida una cuenta por rol y cambia entre ellas sin repetir la contraseña. Las pestañas comparten SQLite, no la sesión ni los permisos. **No actives este modo en producción ni publiques el puerto** mediante proxy, túnel o reenvío.

## 6. Arquitectura

```text
main.py                     Entrada Streamlit: sesión, navegación por rol
src/
  database.py               SQLite, esquema y migraciones versionadas
  usuarios.py, acceso.py    Cuentas (PBKDF2-HMAC-SHA256) y pantallas de acceso
  operaciones.py            Idempotencia, auditoría y autorización
  propietario.py            Estacionamientos y disponibilidad
  propietario_b2b.py        Participación corporativa
  cliente.py                Fachada de operaciones del cliente
  cliente_base.py           Constantes y utilidades compartidas
  cliente_activos.py        Conductores y vehículos
  cliente_particular.py     Solicitudes y reservas B2C
  administrador_convenios.py  Empresas, convenios y autorizaciones
  administrador_reservas.py   Asignación B2B y control de acceso
  administrador_particular.py Asignación B2C y control de acceso
  equidad.py                Ranking de candidatos por utilización histórica
  analitica_datos.py        Consultas analíticas de solo lectura
  dashboard_analitico.py    Vista Streamlit de la Analítica
  modo_desarrollo.py        Opt-in local y designación de cuentas
  ui_comun.py, ui_cliente_piloto.py, ui_propietario.py, ui_administrador.py
  pages_cliente/            Páginas del cliente (inicio, reservar, mis_reservas, activos, convenios)
  demo.py, demo_entrega2.py Datos ficticios de demostración
scripts/
  generar_historial_entrega3.py  Base sintética de 90 días
  preparar_desarrollo.py         Preparación de base para Developer Mode
  dashboard_independiente.py     Entrada opcional solo para la Analítica
tests/                      Pruebas automáticas (unittest)
```

La lógica de negocio vive en módulos independientes de Streamlit; las vistas `ui_*` solo presentan y delegan en esos servicios. El rol y el vínculo con el propietario provienen de la sesión autenticada, nunca de la URL ni de filtros.

## 7. Datos y respaldos

| Archivo | Contenido |
| --- | --- |
| `data/estacionamientos.sqlite3` | Base habitual (se crea al iniciar). |
| `data/dataset_estacionamientos.csv` | Historial de disponibilidad de 50 espacios (720 intervalos de 30 minutos; `1` libre, `0` ocupado). No habilita horarios en la página. |
| Otras `*.sqlite3` | Bases de demostración o práctica que generes; `.gitignore` las excluye. |

SQLite conserva cuentas, espacios, solicitudes, reservas e historial entre ejecuciones. Antes de la migración corporativa inicial de una base existente se crea una copia `*.pre-migration-1.sqlite3`; conserva respaldos antes de migrar datos importantes. Las rutas relativas se interpretan desde la carpeta donde ejecutas los comandos.

## 8. Pruebas

La suite consta de **137 pruebas** (`unittest`) y usa bases temporales que elimina al terminar:

```bash
ESTACIONAMIENTOS_DB=/dev/null ./.venv/bin/python -B -m unittest discover -s tests -q
```

En Windows: `.\.venv-windows\Scripts\python.exe -m unittest discover -s tests -q`.

Historial de cambios en [CHANGELOG.md](CHANGELOG.md).
