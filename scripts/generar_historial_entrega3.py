"""Genera una base sintética aislada de 90 días mediante servicios de negocio."""
import argparse
from datetime import date, datetime, time, timedelta
from getpass import GetPassWarning, getpass
from pathlib import Path
import random
import secrets
import sys
import warnings

from src.database import conexion
from src.modo_desarrollo import aprovisionar, preparar_base
from src.propietario import registrar_estacionamiento, cambiar_disponibilidad
from src.propietario_b2b import configurar_participacion_corporativa
from src.cliente import (registrar_vehiculo, registrar_conductor,
    solicitar_reserva, solicitar_reserva_particular,
    cancelar_solicitud_particular, solicitar_autorizacion_empresa)
from src.administrador_convenios import (crear_empresa, gestionar_convenio,
    registrar_confirmacion_empresa)
from src.administrador_particular import asignar_reserva_particular
from src.administrador_reservas import asignar_reserva


def generar(path, *, as_of=None, seed=3082026, clave=None):
    if clave is not None and not 12 <= len(clave) <= 128:
        raise ValueError('La contraseña de demostración debe tener entre 12 y 128 caracteres.')
    path = preparar_base(Path(path), nueva=True)
    as_of = as_of or date.today()
    rng = random.Random(seed)
    inicio = as_of - timedelta(days=90)
    inicio_dt = datetime.combine(inicio, time.min)
    operacion = inicio_dt - timedelta(days=1)
    demo_password = clave if clave is not None else secrets.token_urlsafe(18)
    admin = aprovisionar(path, "administrador", "Administración Demo", "demo3_admin", demo_password)
    owner = aprovisionar(path, "propietario", "Propietario Demo", "demo3_owner", demo_password)
    client = aprovisionar(path, "cliente", "Cliente Demo", "demo3_cliente", demo_password)
    with conexion(path) as conn:
        owner_profile = conn.execute("SELECT id FROM propietarios WHERE usuario_id=?", (owner,)).fetchone()[0]

    for space in ("D3-A", "D3-B"):
        registrar_estacionamiento(owner_profile, space, f"Estacionamiento sintético {space}", path=path, ahora=operacion)
        configurar_participacion_corporativa(owner, space, "activa", "Demo sintética", path=path,
            ahora=operacion, idempotency_key=f"d3-part-{space}")

    # Dos espacios de uso diurno, con jornada reducida durante los fines de semana.
    for index in range(90):
        day = inicio + timedelta(days=index)
        fin_de_semana = day.weekday() >= 5
        for space in ("D3-A", "D3-B"):
            cambiar_disponibilidad(owner_profile, space,
                datetime.combine(day, time(9 if fin_de_semana else 8)),
                datetime.combine(day, time(17 if fin_de_semana else 19)), "liberar",
                path=path, ahora=operacion)

    vehicle_b2c = registrar_vehiculo(client, "SINT001", path=path, ahora=operacion,
        idempotency_key="d3-vehicle-b2c")["id"]
    vehicle_b2b = registrar_vehiculo(client, "SINT002", path=path, ahora=operacion,
        idempotency_key="d3-vehicle-b2b")["id"]
    driver = registrar_conductor(client, "Conductor Sintético", path=path, ahora=operacion,
        idempotency_key="d3-driver")["id"]
    empresa = crear_empresa(admin, "Empresa Sintética Entrega 3", path=path, ahora=operacion,
        idempotency_key="d3-company")["id"]
    convenio = gestionar_convenio(admin, "crear", empresa_id=empresa,
        nombre="Convenio de demostración", vigente_desde=inicio_dt.isoformat(timespec="seconds"),
        vigente_hasta=datetime.combine(as_of + timedelta(days=2), time.min).isoformat(timespec="seconds"), cupo_maximo=5,
        condiciones="Datos ficticios; sin pagos reales.", path=path, ahora=operacion,
        idempotency_key="d3-agreement")["id"]
    gestionar_convenio(admin, "activar", convenio_id=convenio, path=path,
        ahora=inicio_dt, idempotency_key="d3-agreement-activate")
    auth = solicitar_autorizacion_empresa(client, convenio, driver, vehicle_b2b,
        path=path, ahora=inicio_dt, idempotency_key="d3-auth-request")["id"]
    registrar_confirmacion_empresa(admin, auth, "active", "SINTETICA-EXT-001",
        inicio_dt.isoformat(timespec="seconds"),
        datetime.combine(as_of + timedelta(days=2), time.min).isoformat(timespec="seconds"), path=path,
        ahora=inicio_dt, idempotency_key="d3-auth-confirm")

    for index in range(90):
        day = inicio + timedelta(days=index)
        now = datetime.combine(day, time(8, 0))
        fin_de_semana = day.weekday() >= 5
        contingencia = index in (25, 55)
        start_b2c = datetime.combine(day, time(9)) + timedelta(minutes=30 * rng.randrange(3))
        end_b2c = start_b2c + timedelta(minutes=rng.choice((30, 60, 90, 120)))
        start_b2b = datetime.combine(day, time(12)) + timedelta(minutes=30 * rng.randrange(3))
        end_b2b = start_b2b + timedelta(minutes=rng.choice((90, 120, 150, 180, 240)))
        if fin_de_semana and not contingencia and rng.random() < .25:
            continue
        request = solicitar_reserva_particular(client, vehicle_b2c, start_b2c, end_b2c,
            path=path, ahora=now, idempotency_key=f"d3-b2c-{index}")
        if index % 10 == 0:
            cancelar_solicitud_particular(client, request["id"], "Cancelación sintética de prueba",
                path=path, ahora=now + timedelta(minutes=5), idempotency_key=f"d3-cancel-{index}")
            assigned = None
        else:
            assigned = asignar_reserva_particular(admin, request["id"], path=path,
                ahora=now + timedelta(minutes=10), idempotency_key=f"d3-assign-b2c-{index}")
            if assigned.get("resultado") != "assigned":
                raise RuntimeError(f"No se pudo asignar solicitud B2C #{index}: {assigned}")


        if not fin_de_semana or rng.random() < .35:
            request_b2b = solicitar_reserva(client, convenio, driver, vehicle_b2b,
                start_b2b, end_b2b, path=path, ahora=now, idempotency_key=f"d3-b2b-{index}")
            assigned_b2b = asignar_reserva(admin, request_b2b["id"], path=path,
                ahora=now + timedelta(minutes=15), idempotency_key=f"d3-assign-b2b-{index}")
            if assigned_b2b.get("resultado") != "assigned":
                raise RuntimeError(f"No se pudo asignar solicitud B2B #{index}: {assigned_b2b}")


        # Bloqueo válido del propietario sobre una asignación B2C futura: activa
        # la lógica real de reubicación a D3-B y deja historial/eventos.
        if contingencia and assigned is not None:
            block_start = start_b2c
            with conexion(path) as conn:
                assigned_space = conn.execute("SELECT estacionamiento_id FROM reservas WHERE id=?",
                                               (assigned["id"],)).fetchone()[0]
            cambiar_disponibilidad(owner_profile, assigned_space, block_start, end_b2c, "bloquear",
                path=path, ahora=now + timedelta(minutes=20))
            with conexion(path) as conn:
                relocated_space = conn.execute("SELECT estacionamiento_id FROM reservas WHERE id=?",
                                                 (assigned["id"],)).fetchone()[0]
            cambiar_disponibilidad(owner_profile, relocated_space, block_start, end_b2c, "bloquear",
                path=path, ahora=now + timedelta(minutes=25))

    # Las reservas del tramo histórico se cierran como finalizadas: los estados
    # existen en el esquema; se actualiza también la solicitud vinculada.
    with conexion(path, escritura=True) as conn:
        conn.execute("UPDATE reservas SET estado='finalizada' WHERE estado='vigente'")
        conn.execute("UPDATE solicitudes_particulares SET estado='completed' WHERE estado='confirmed'")
        conn.execute("UPDATE solicitudes_reserva SET estado='completed' WHERE estado='confirmed'")
        conn.execute("""INSERT INTO eventos_operacion(entity_type,entity_id,evento,
            registrado_en,payload) VALUES('dataset','entrega3','historial_sintetico_generado',?,?)""",
            (datetime.combine(as_of,time.min).isoformat(),
             '{"ficticio":true,"dias":90,"seed":%d}' % seed))
    with conexion(path) as conn:
        summary = {
            "reservas_finalizadas": conn.execute("SELECT count(*) FROM reservas WHERE estado='finalizada'").fetchone()[0],
            "reservas_canceladas": conn.execute("SELECT count(*) FROM reservas WHERE estado='cancelada'").fetchone()[0],
            "solicitudes_canceladas": conn.execute("SELECT count(*) FROM solicitudes_particulares WHERE estado='cancelled'").fetchone()[0],
            "eventos_oferta": conn.execute("SELECT count(*) FROM eventos_oferta WHERE ofrecido=1").fetchone()[0],
            # Mismo criterio que el KPI Contingencias del dashboard.
            "contingencias": conn.execute("SELECT count(*) FROM eventos_operacion WHERE evento LIKE '%recuperacion_propietario%' OR evento LIKE '%contingencia%'").fetchone()[0],
        }
    return {"path": str(path), "as_of": as_of.isoformat(), "seed": seed,
            "window_start": inicio.isoformat(), "demo_password": demo_password, **summary}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, help="Ruta inexistente para nueva base SQLite sintética")
    parser.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    parser.add_argument("--seed", type=int, default=3082026)
    args = parser.parse_args()
    try:
        if not sys.stdin.isatty():
            raise GetPassWarning()
        with warnings.catch_warnings():
            warnings.simplefilter('error', GetPassWarning)
            clave = getpass('Contraseña para las tres cuentas ficticias (no se mostrará): ')
            if clave != getpass('Confirma la contraseña: '):
                parser.error('Las contraseñas no coinciden.')
        result = generar(args.db, as_of=args.as_of, seed=args.seed, clave=clave)
    except (GetPassWarning, EOFError):
        parser.exit(1, 'Usa una terminal interactiva que permita introducir la contraseña sin mostrarla.\n')
    except (FileExistsError, ValueError) as exc:
        parser.exit(1, f'{exc}\n')
    result.pop('demo_password')
    for key, value in result.items():
        print(f"{key}: {value}")
    print('Cuentas demo: demo3_admin, demo3_owner, demo3_cliente.')


if __name__ == "__main__":
    main()
