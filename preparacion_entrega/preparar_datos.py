"""Prepara una copia ficticia para revisión; nunca reemplaza una base existente."""

import argparse
import csv
from datetime import datetime, timedelta
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.administrador_particular import asignar_reserva_particular
from src.administrador_reservas import asignar_reserva
from src.cliente import (
    cancelar_solicitud, cancelar_solicitud_particular, registrar_vehiculo,
    solicitar_reserva, solicitar_reserva_particular,
)
from src.database import conexion, inicializar
from src.demo_entrega2 import cargar_demo_entrega2
from src.propietario import cambiar_disponibilidad_autenticada, registrar_estacionamiento
from src.usuarios import autenticar, crear_usuario


# Credenciales públicas exclusivamente para esta base académica ficticia.
CUENTAS = [
    ("administrador", "demo_admin", "DemoAdmin2026!"),
    ("cliente", "demo_cliente", "DemoCliente2026!"),
    ("propietario", "demo_propietario", "DemoPropietario2026!"),
]


def preparar(path):
    path = Path(path).resolve()
    if path.exists():
        raise ValueError("La base ya existe. Indica otro nombre con --db; no se reemplazan datos.")
    path.parent.mkdir(parents=True, exist_ok=True)
    ahora = datetime.now().replace(microsecond=0)
    inicializar(path)
    ids = {
        rol: crear_usuario(f"{rol.capitalize()} de demostración", usuario, clave, rol, path=path)
        for rol, usuario, clave in CUENTAS
    }
    base = cargar_demo_entrega2(
        path, admin_user_id=ids["administrador"], client_user_id=ids["cliente"],
        owner_user_id=ids["propietario"], ahora=ahora,
    )
    opciones = {"path": path, "ahora": ahora}
    # El fixture original ofrece dos solicitudes del mismo vehículo y horario.
    # Dejamos una cancelada para mostrar historial sin duplicar solicitudes activas.
    cancelar_solicitud(
        ids["cliente"], base["solicitud_ids"][1], "Cancelación ficticia para revisar el historial",
        **opciones, idempotency_key="revision-cancelar-b2b",
    )
    inicio = datetime.fromisoformat(base["inicio"])
    for espacio in base["estacionamientos"]:
        cambiar_disponibilidad_autenticada(
            ids["propietario"], espacio, inicio + timedelta(hours=1),
            inicio + timedelta(hours=2), "liberar", **opciones,
            idempotency_key=f"revision-oferta-{espacio}",
        )
    futura = solicitar_reserva(
        ids["cliente"], base["convenio_id"], base["conductor_id"], base["vehiculo_id"],
        inicio + timedelta(hours=1), inicio + timedelta(hours=2), **opciones,
        idempotency_key="revision-solicitar-b2b",
    )
    confirmada = asignar_reserva(
        ids["administrador"], futura["id"], **opciones,
        idempotency_key="revision-asignar-b2b",
    )
    if confirmada["status"] != "assigned":
        raise RuntimeError("No se pudo preparar la reserva corporativa confirmada.")
    with conexion(path) as conn:
        propietario_id = conn.execute(
            "SELECT id FROM propietarios WHERE usuario_id=?", (ids["propietario"],)
        ).fetchone()[0]
    # Desde la entrega 3 el fixture ya crea DEMO-B2C-01; solo se registra si falta.
    if base.get("estacionamiento_particular") != "DEMO-B2C-01":
        registrar_estacionamiento(
            propietario_id, "DEMO-B2C-01", "Sector particular demostrativo", **opciones,
        )
    cambiar_disponibilidad_autenticada(
        ids["propietario"], "DEMO-B2C-01", inicio + timedelta(hours=2),
        inicio + timedelta(hours=5), "liberar", **opciones,
        idempotency_key="revision-oferta-b2c",
    )
    vehiculo = registrar_vehiculo(
        ids["cliente"], "PART123", **opciones, idempotency_key="revision-vehiculo-b2c",
    )
    particulares = []
    for indice, hora in enumerate((2, 3, 4)):
        solicitud = solicitar_reserva_particular(
            ids["cliente"], vehiculo["id"], inicio + timedelta(hours=hora),
            inicio + timedelta(hours=hora + 1), **opciones,
            idempotency_key=f"revision-solicitud-b2c-{indice}",
        )
        particulares.append(solicitud["id"])
    reserva_particular = asignar_reserva_particular(
        ids["administrador"], particulares[1], **opciones,
        idempotency_key="revision-asignar-b2c",
    )
    if reserva_particular["status"] != "assigned":
        raise RuntimeError("No se pudo preparar la reserva particular confirmada.")
    cancelar_solicitud_particular(
        ids["cliente"], particulares[2], "Cancelación ficticia para revisar el historial",
        **opciones, idempotency_key="revision-cancelar-b2c",
    )
    for rol, usuario, clave in CUENTAS:
        identidad = autenticar(usuario, clave, path=path)
        if not identidad or identidad["rol"] != rol:
            raise RuntimeError(f"No se pudo verificar la cuenta {usuario}.")
    with conexion(path) as conn:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("Falló la integridad de la base preparada.")
        if conn.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError("Existen referencias inválidas en la base preparada.")
        filas = conn.execute("""
            SELECT 'B2B' modalidad, s.id solicitud_id, v.patente, s.inicio, s.termino,
                   s.estado, r.id reserva_id, r.estacionamiento_id
            FROM solicitudes_reserva s JOIN vehiculos v ON v.id=s.vehiculo_id
            LEFT JOIN reservas r ON r.solicitud_id=s.id
            UNION ALL
            SELECT 'B2C', s.id, v.patente, s.inicio, s.termino, s.estado,
                   r.id, r.estacionamiento_id
            FROM solicitudes_particulares s JOIN vehiculos v ON v.id=s.vehiculo_id
            LEFT JOIN reservas r ON r.solicitud_particular_id=s.id
            ORDER BY modalidad, solicitud_id
        """).fetchall()
    resumen = path.with_suffix(".csv")
    with resumen.open("x", encoding="utf-8-sig", newline="") as archivo:
        writer = csv.writer(archivo, delimiter=";")
        writer.writerow(filas[0].keys())
        writer.writerows(tuple(fila) for fila in filas)
    guia = path.with_suffix(".md")
    cuentas = "\n".join(f"| {rol} | `{usuario}` | `{clave}` |" for rol, usuario, clave in CUENTAS)
    guia.write_text(f"""# Datos preparados para revisión

Generados el {ahora:%d-%m-%Y a las %H:%M:%S}, hora local del equipo.
Base: `{path.name}`. Todos los datos y credenciales son ficticios para evaluación.

## Cuentas

| Rol | Usuario | Contraseña de prueba |
| --- | --- | --- |
{cuentas}

## Contenido para revisar

- Tres estacionamientos: DEMO-B2B-01, DEMO-B2B-02 y DEMO-B2C-01.
- Una empresa y un convenio vigentes; conductor Conductor Demo y autorización empresarial simulada DEMO-EXT-001.
- Vehículos DEMO123 (corporativo) y PART123 (particular), asociados al cliente de prueba.
- B2B el {inicio:%d-%m-%Y}: solicitud pendiente de 10:00 a 11:00, otra cancelada en ese horario y reserva confirmada de 11:00 a 12:00.
- B2C el {inicio:%d-%m-%Y}: solicitud pendiente de 12:00 a 13:00, reserva confirmada de 13:00 a 14:00 y solicitud cancelada de 14:00 a 15:00.
- Reserva corporativa para probar acceso el {datetime.fromisoformat(base['periodo_acceso_inicio']):%d-%m-%Y}, de {datetime.fromisoformat(base['periodo_acceso_inicio']):%H:%M} a {datetime.fromisoformat(base['periodo_acceso_termino']):%H:%M}; reserva ID {base['reserva_acceso_id']}, conductor ID {base['conductor_id']}, patente DEMO123.
- Historial de disponibilidad, solicitudes, cancelaciones y asignaciones. No hay pagos reales.
- El CSV adjunto permite revisar horarios y estados sin abrir SQLite.

## Abrir en Windows

Desde la raíz del proyecto, en PowerShell:

```powershell
$env:ESTACIONAMIENTOS_DB = '{path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.as_posix()}'
.\\.venv-windows\\Scripts\\python.exe -m streamlit run main.py
```

Abre http://localhost:8501. Si ya hay un servidor en esa terminal, detenlo primero con Ctrl+C y vuelve a abrirlo con estos comandos.

## Recorrido de revisión

1. Propietario: revisar los tres espacios, adhesión B2B y disponibilidad de mañana. Liberar y volver a bloquear un horario libre posterior a las 15:00 para probar ambas acciones.
2. Cliente: revisar vehículos, autorización, solicitudes pendientes, confirmadas y canceladas de ambas modalidades.
3. Administrador: revisar empresa y convenio; asignar la solicitud pendiente de 10:00 y reasignarla al otro espacio B2B con un motivo.
4. Administrador: validar acceso de la reserva inmediata con conductor y patente indicados; probar después una patente incorrecta y revisar el rechazo.
5. Cliente: cancelar la reserva particular de 13:00 a 14:00 y comprobar el cambio de estado.
6. Propietario: bloquear el espacio asignado a una reserva B2B futura y comprobar su reubicación; bloquear también la alternativa para comprobar la cancelación sin destino disponible.
7. Cerrar y volver a abrir el sistema con la misma base; verificar que conserva los cambios.

Las pruebas de este recorrido modifican esta copia. Para repetirlo desde el principio, genera otra base con nombre nuevo:

```powershell
.\\.venv-windows\\Scripts\\python.exe preparacion_entrega/preparar_datos.py --db preparacion_entrega/segunda_revision.sqlite3
```

Las fechas quedan fijas al crear la base. Para demostrar otro día, vuelve a generarla con otro nombre. El acceso solo se admite dentro del período indicado; no se prolonga al reiniciar.

Para volver a la base habitual, detén el servidor, ejecuta `Remove-Item Env:ESTACIONAMIENTOS_DB -ErrorAction SilentlyContinue` y abre Streamlit nuevamente.
""", encoding="utf-8")
    print(f"Base preparada: {path}")
    print(f"Resumen: {resumen}")
    print(f"Guía y cuentas: {guia}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=ROOT / "preparacion_entrega" / "datos_revision.sqlite3")
    args = parser.parse_args()
    # Comprobar los tres destinos antes de crear la base.
    if any(args.db.with_suffix(extension).exists() for extension in (".sqlite3", ".csv", ".md")):
        parser.error("Ya existen archivos de esa preparación. Usa otro nombre con --db.")
    preparar(args.db)
