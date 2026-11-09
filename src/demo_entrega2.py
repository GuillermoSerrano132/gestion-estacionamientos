"""Carga datos B2C/B2B ficticios y aislados para demostración académica."""

import argparse
from datetime import datetime, time, timedelta
from getpass import getpass
import json
import os
from pathlib import Path

from src.database import DEFAULT_DB, conexion, inicializar
from src.usuarios import crear_usuario

DEFAULT_DEMO_DB = Path(__file__).resolve().parents[1] / "data" / "demo_entrega2.sqlite3"


class DemoDataError(ValueError):
    """No se puede preparar la demo sin riesgo para los datos existentes."""


def cargar_demo_entrega2(path=DEFAULT_DEMO_DB, *, admin_user_id, client_user_id,
                         owner_user_id, ahora=None):
    """Crea una demo B2C/B2B ficticia; no registra pagos.

    Requiere cuentas existentes de los tres roles. Si detecta alguno de los
    identificadores reservados para la demo, aborta sin cambiar el dataset.
    """
    now = ahora or datetime.now().replace(microsecond=0)
    if not isinstance(now, datetime) or now.tzinfo is not None or now.microsecond:
        raise DemoDataError("La hora de demo debe ser local y precisa a segundos.")
    now_s = now.isoformat(timespec="seconds")
    start = datetime.combine(now.date() + timedelta(days=1), time(10))
    end = start + timedelta(hours=1)
    agreement_start = datetime.combine(now.date() - timedelta(days=1), time.min)
    agreement_end = datetime.combine(now.date() + timedelta(days=90), time.min)
    auth_start = agreement_start

    inicializar(path)
    with conexion(path, escritura=True) as conn:
        identities = {
            "administrador": admin_user_id,
            "cliente": client_user_id,
            "propietario": owner_user_id,
        }
        owner_profile_id = None
        for role, user_id in identities.items():
            row = conn.execute(
                """SELECT u.rol,p.id AS propietario_id FROM usuarios u
                   LEFT JOIN propietarios p ON p.usuario_id=u.id WHERE u.id=?""",
                (user_id,),
            ).fetchone()
            if row is None or row["rol"] != role:
                raise DemoDataError(f"La cuenta {user_id} debe tener rol {role}.")
            if role == "propietario":
                owner_profile_id = row["propietario_id"]
                if owner_profile_id is None:
                    raise DemoDataError("La cuenta propietaria debe tener un perfil vinculado.")

        collision = conn.execute(
            """SELECT
                 EXISTS(SELECT 1 FROM empresas WHERE nombre='Empresa Demo Entrega 2') OR
                 EXISTS(SELECT 1 FROM estacionamientos WHERE identificador IN ('DEMO-B2B-01','DEMO-B2B-02','DEMO-B2C-01')) OR
                 EXISTS(SELECT 1 FROM vehiculos WHERE patente IN ('DEMO123','DEMO456','DEMOP01')) AS found""",
        ).fetchone()["found"]
        if collision:
            raise DemoDataError("Ya existen identificadores DEMO-B2B. No se modificaron los datos.")

        company_id = conn.execute(
            "INSERT INTO empresas(nombre,estado,creado_en) VALUES('Empresa Demo Entrega 2','activa',?)",
            (now_s,),
        ).lastrowid
        agreement_id = conn.execute(
            """INSERT INTO convenios
               (empresa_id,nombre,vigente_desde,vigente_hasta,estado,cupo_maximo,
                condiciones,creado_en,actualizado_en)
               VALUES(?,?,?,?,'vigente',10,?,?,?)""",
            (company_id, "Convenio demostrativo", agreement_start.isoformat(timespec="seconds"),
             agreement_end.isoformat(timespec="seconds"),
             "Datos ficticios; sin pago real; autorización externa simulada.", now_s, now_s),
        ).lastrowid
        driver_id = conn.execute(
            """INSERT INTO conductores(cliente_usuario_id,nombre,estado,creado_en)
               VALUES(?,'Conductor Demo','activo',?)""",
            (client_user_id, now_s),
        ).lastrowid
        vehicle_id = conn.execute(
            """INSERT INTO vehiculos(cliente_usuario_id,patente,estado,creado_en)
               VALUES(?,'DEMO123','activo',?)""",
            (client_user_id, now_s),
        ).lastrowid
        authorization_id = conn.execute(
            """INSERT INTO autorizaciones_empresa
               (convenio_id,conductor_id,vehiculo_id,estado,referencia_externa,
                registrado_por,valido_desde,valido_hasta,creado_en,actualizado_en)
               VALUES(?,?,?,'active','DEMO-EXT-001',?,?,?, ?,?)""",
            (agreement_id, driver_id, vehicle_id, admin_user_id,
             auth_start.isoformat(timespec="seconds"), agreement_end.isoformat(timespec="seconds"),
             now_s, now_s),
        ).lastrowid

        station_ids = ("DEMO-B2B-01", "DEMO-B2B-02")
        for station_id in station_ids:
            conn.execute(
                """INSERT INTO estacionamientos
                   (identificador,propietario_id,ubicacion,tipo,creado_en)
                   VALUES(?,?,?,'Estándar',?)""",
                (station_id, owner_profile_id, "Sector demostrativo", now_s),
            )
            conn.execute(
                """INSERT INTO participacion_corporativa
                   (estacionamiento_id,estado,condiciones,creado_en,actualizado_en,actor_usuario_id)
                   VALUES(?,'activa','Disponibilidad voluntaria para la demo',?,?,?)""",
                (station_id, now_s, now_s, owner_user_id),
            )
            for block_index in range(2):
                block_start = start + timedelta(minutes=30 * block_index)
                block_end = block_start + timedelta(minutes=30)
                block_start_s = block_start.isoformat(timespec="seconds")
                block_end_s = block_end.isoformat(timespec="seconds")
                conn.execute(
                    "INSERT INTO disponibilidad(estacionamiento_id,inicio,disponible) VALUES(?,?,1)",
                    (station_id, block_start_s),
                )
                conn.execute(
                    """INSERT INTO eventos_oferta
                       (estacionamiento_id,inicio,termino,ofrecido,registrado_en,actor_usuario_id,origen_operacion)
                       VALUES(?,?,?,1,?,?,?)""",
                    (station_id, block_start_s, block_end_s, now_s, owner_user_id, "demo-entrega-2"),
                )

        # Espacio particular independiente: el cliente crea su solicitud B2C en vivo.
        conn.execute(
            """INSERT INTO estacionamientos
               (identificador,propietario_id,ubicacion,tipo,creado_en)
               VALUES('DEMO-B2C-01',?,'Sector particular','Estándar',?)""",
            (owner_profile_id, now_s),
        )
        conn.execute(
            """INSERT INTO vehiculos(cliente_usuario_id,patente,estado,creado_en)
               VALUES(?,'DEMOP01','activo',?)""", (client_user_id, now_s),
        )
        particular_start = datetime.combine(now.date() + timedelta(days=1), time(14))
        for block_index in range(2):
            block_start = particular_start + timedelta(minutes=30 * block_index)
            block_end = block_start + timedelta(minutes=30)
            conn.execute(
                "INSERT INTO disponibilidad(estacionamiento_id,inicio,disponible) VALUES('DEMO-B2C-01',?,1)",
                (block_start.isoformat(timespec="seconds"),),
            )
            conn.execute(
                """INSERT INTO eventos_oferta
                   (estacionamiento_id,inicio,termino,ofrecido,registrado_en,actor_usuario_id,origen_operacion)
                   VALUES('DEMO-B2C-01',?,?,1,?,?,'demo-entrega-2')""",
                (block_start.isoformat(timespec="seconds"), block_end.isoformat(timespec="seconds"),
                 now_s, owner_user_id),
            )

        tariff = {
            "estado": "provisional_pendiente_verificacion",
            "monto_bloque": 1000,
            "monto_estimado": 2000,
            "monto_es_cobro": False,
            "distribucion_confirmada": False,
            "pagos_reales": False,
        }
        request_ids = []
        for sequence in (1, 2):
            request_driver_id = driver_id
            request_vehicle_id = vehicle_id
            request_authorization_id = authorization_id
            if sequence == 2:
                request_driver_id = conn.execute(
                    """INSERT INTO conductores(cliente_usuario_id,nombre,estado,creado_en)
                       VALUES(?,'Conductora Demo B','activo',?)""",
                    (client_user_id, now_s),
                ).lastrowid
                request_vehicle_id = conn.execute(
                    """INSERT INTO vehiculos(cliente_usuario_id,patente,estado,creado_en)
                       VALUES(?,'DEMO456','activo',?)""",
                    (client_user_id, now_s),
                ).lastrowid
                request_authorization_id = conn.execute(
                    """INSERT INTO autorizaciones_empresa
                       (convenio_id,conductor_id,vehiculo_id,estado,referencia_externa,
                        registrado_por,valido_desde,valido_hasta,creado_en,actualizado_en)
                       VALUES(?,?,?,'active','DEMO-EXT-002',?,?,?,?,?)""",
                    (agreement_id, request_driver_id, request_vehicle_id, admin_user_id,
                     auth_start.isoformat(timespec="seconds"), agreement_end.isoformat(timespec="seconds"),
                     now_s, now_s),
                ).lastrowid
            request_id = conn.execute(
                """INSERT INTO solicitudes_reserva
                   (cliente_usuario_id,convenio_id,conductor_id,vehiculo_id,autorizacion_id,
                    inicio,termino,estado,monto,tarifa_bloque,creada_en,actualizada_en)
                   VALUES(?,?,?,?,?,?,?,'pending_assignment',2000,?,?,?)""",
                (client_user_id, agreement_id, request_driver_id, request_vehicle_id, request_authorization_id,
                 start.isoformat(timespec="seconds"), end.isoformat(timespec="seconds"),
                 json.dumps(tariff, ensure_ascii=False, sort_keys=True), now_s, now_s),
            ).lastrowid
            request_ids.append(request_id)
            conn.execute(
                """INSERT INTO eventos_operacion
                   (entity_type,entity_id,evento,actor_usuario_id,estado_anterior,estado_nuevo,registrado_en,payload)
                   VALUES('solicitud_reserva',?,'solicitud_demo_creada',?,NULL,'pending_assignment',?,?)""",
                (str(request_id), client_user_id, now_s,
                 json.dumps({"demostracion": True, "secuencia": sequence,
                             "inicio": start.isoformat(timespec="seconds"),
                             "termino": end.isoformat(timespec="seconds"),
                             "monto_es_cobro": False}, ensure_ascii=False, sort_keys=True)),
            )

        access_start = now.replace(minute=(now.minute // 30) * 30, second=0)
        access_end = access_start + timedelta(hours=2)
        access_created = (now - timedelta(minutes=1)).isoformat(timespec="seconds")
        access_tariff = {**tariff, "monto_estimado": 4000, "bloques": 4}
        access_request_id = conn.execute(
            """INSERT INTO solicitudes_reserva
               (cliente_usuario_id,convenio_id,conductor_id,vehiculo_id,autorizacion_id,
                inicio,termino,estado,monto,tarifa_bloque,creada_en,actualizada_en)
               VALUES(?,?,?,?,?,?,?,'confirmed',4000,?,?,?)""",
            (client_user_id, agreement_id, driver_id, vehicle_id, authorization_id,
             access_start.isoformat(timespec="seconds"), access_end.isoformat(timespec="seconds"),
             json.dumps(access_tariff, ensure_ascii=False, sort_keys=True), access_created, now_s),
        ).lastrowid
        access_reservation_id = conn.execute(
            """INSERT INTO reservas
               (cliente,estacionamiento_id,inicio,termino,estado,monto,solicitud_id)
               VALUES('Empresa Demo Entrega 2','DEMO-B2B-02',?,?,'vigente',4000,?)""",
            (access_start.isoformat(timespec="seconds"),
             access_end.isoformat(timespec="seconds"), access_request_id),
        ).lastrowid
        conn.execute(
            """INSERT INTO asignaciones_reserva
               (reserva_id,estacionamiento_id,inicio,termino,asignado_en,actor_usuario_id,motivo)
               VALUES(?,'DEMO-B2B-02',?,?,?,?,?)""",
            (access_reservation_id, access_start.isoformat(timespec="seconds"),
             access_end.isoformat(timespec="seconds"), now_s, admin_user_id,
             "Reserva activa ficticia para validar el acceso en la demo."),
        )
        conn.execute(
            """INSERT INTO eventos_operacion
               (entity_type,entity_id,evento,actor_usuario_id,estado_anterior,estado_nuevo,registrado_en,payload)
               VALUES('reserva',?,'reserva_demo_activa',?,NULL,'vigente',?,?)""",
            (str(access_reservation_id), admin_user_id, now_s,
             json.dumps({"demostracion": True, "monto_es_cobro": False,
                         "estacionamiento_id": "DEMO-B2B-02"}, sort_keys=True)),
        )

        return {
            "empresa_id": company_id,
            "convenio_id": agreement_id,
            "autorizacion_id": authorization_id,
            "conductor_id": driver_id,
            "vehiculo_id": vehicle_id,
            "solicitud_ids": request_ids,
            "solicitudes": len(request_ids),
            "estacionamientos": list(station_ids),
            "estacionamiento_particular": "DEMO-B2C-01",
            "reserva_acceso_id": access_reservation_id,
            "periodo_acceso_inicio": access_start.isoformat(timespec="seconds"),
            "periodo_acceso_termino": access_end.isoformat(timespec="seconds"),
            "inicio": start.isoformat(timespec="seconds"),
            "termino": end.isoformat(timespec="seconds"),
            "monto_es_cobro": False,
        }


def _obtener_o_crear_cuenta(path, role, default_username, default_name):
    username = input(f"Usuario {role} [{default_username}]: ").strip() or default_username
    with conexion(path) as conn:
        row = conn.execute(
            "SELECT id,rol FROM usuarios WHERE nombre_usuario=?", (username,),
        ).fetchone()
    if row is not None:
        if row["rol"] != role:
            raise DemoDataError(f"La cuenta {username} ya existe con un rol distinto.")
        return row["id"]
    name = input(f"Nombre visible {role} [{default_name}]: ").strip() or default_name
    password = getpass(f"Contraseña nueva para {username}: ")
    confirmation = getpass("Confirma la contraseña: ")
    if password != confirmation:
        raise DemoDataError("Las contraseñas no coinciden; no se creó la cuenta.")
    return crear_usuario(name, username, password, role, path=path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db", type=Path, default=DEFAULT_DEMO_DB,
        help="Base aislada para la demo (no usar la base operativa).",
    )
    args = parser.parse_args()
    path = args.db.expanduser().resolve()
    if path == DEFAULT_DB.resolve():
        parser.exit(1, "La demo exige una base nueva distinta de la operativa. Elige una ruta inexistente; no se modificaron datos.\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
    except FileExistsError:
        parser.exit(1, "La demo exige una base nueva distinta de la operativa. Elige una ruta inexistente; no se modificaron datos.\n")
    else:
        os.close(descriptor)
    inicializar(path)
    with conexion(path) as conn:
        occupied = conn.execute(
            """SELECT EXISTS(SELECT 1 FROM empresas WHERE nombre='Empresa Demo Entrega 2')
               OR EXISTS(SELECT 1 FROM estacionamientos
                         WHERE identificador IN ('DEMO-B2B-01','DEMO-B2B-02','DEMO-B2C-01'))""",
        ).fetchone()[0]
    if occupied:
        parser.exit(1, "La base ya contiene datos DEMO-B2B. Elige otra base; no se modificó el dataset.\n")
    try:
        admin_id = _obtener_o_crear_cuenta(path, "administrador", "demo_admin", "Administrador demo")
        client_id = _obtener_o_crear_cuenta(path, "cliente", "demo_cliente", "Cliente demo")
        owner_id = _obtener_o_crear_cuenta(path, "propietario", "demo_propietario", "Propietario demo")
        result = cargar_demo_entrega2(
            path, admin_user_id=admin_id, client_user_id=client_id,
            owner_user_id=owner_id,
        )
    except (DemoDataError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Base de demostración: {path}")
    print(f"Inicia la aplicación con ESTACIONAMIENTOS_DB='{path}' streamlit run main.py")
    print(f"Solicitudes pendientes: {result['solicitudes']} · período: {result['inicio']}–{result['termino']}")
    print("Datos ficticios; autorización externa simulada; sin cobros ni pagos reales.")


if __name__ == "__main__":
    main()
