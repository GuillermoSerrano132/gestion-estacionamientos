"""Adversariales para asignación, reasignación y validación de acceso."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3

from src.database import conexion, inicializar
from src.usuarios import crear_usuario
from src.cliente import solicitar_reserva
from src.administrador_reservas import (
    ErrorAdministrador,
    asignar_reserva,
    listar_candidatos_asignacion,
    listar_destinos_reasignacion,
    listar_estacionamientos_corporativos,
    listar_eventos_operacion,
    listar_nombres_clientes,
    reasignar_reserva,
    validar_acceso,
)


class AdminReservasTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.db = Path(temporary.name) / "admin_reservas.sqlite3"
        inicializar(self.db)
        self.admin = crear_usuario("Admin", "admin.reservas", "Clave robusta 123", "administrador", path=self.db)
        self.client = crear_usuario("Cliente", "client.reservas", "Clave robusta 123", "cliente", path=self.db)
        self.owner1 = crear_usuario("Dueño Uno", "owner.one", "Clave robusta 123", path=self.db)
        self.owner2 = crear_usuario("Dueño Dos", "owner.two", "Clave robusta 123", path=self.db)
        self.now = datetime(2030, 1, 1, 8)
        self.start = datetime(2030, 1, 2, 10)
        self.end = datetime(2030, 1, 2, 11)
        now = self.now.isoformat(timespec="seconds")
        with conexion(self.db, escritura=True) as conn:
            company_id = conn.execute(
                "INSERT INTO empresas(nombre,estado,creado_en) VALUES('Acme','activa',?)", (now,),
            ).lastrowid
            self.convenio = conn.execute(
                """INSERT INTO convenios
                   (empresa_id,nombre,vigente_desde,vigente_hasta,estado,cupo_maximo,condiciones,creado_en,actualizado_en)
                   VALUES(?,?,?,?, 'vigente',100,'',?,?)""",
                (company_id, "Plan", "2030-01-01T00:00:00", "2030-02-01T00:00:00", now, now),
            ).lastrowid
            self.driver = conn.execute(
                "INSERT INTO conductores(cliente_usuario_id,nombre,estado,creado_en) VALUES(?, 'Ana','activo',?)",
                (self.client, now),
            ).lastrowid
            self.vehicle = conn.execute(
                "INSERT INTO vehiculos(cliente_usuario_id,patente,estado,creado_en) VALUES(?, 'AB123CD','activo',?)",
                (self.client, now),
            ).lastrowid
            self.authorization = conn.execute(
                """INSERT INTO autorizaciones_empresa
                   (convenio_id,conductor_id,vehiculo_id,estado,referencia_externa,registrado_por,
                    valido_desde,valido_hasta,creado_en,actualizado_en)
                   VALUES(?,?,?,'active','EXT-1',?,?, ?,?,?)""",
                (self.convenio, self.driver, self.vehicle, self.admin,
                 "2030-01-01T00:00:00", "2030-02-01T00:00:00", now, now),
            ).lastrowid

    def add_spaces(self, identifiers, *, owner_user=None, starts=None):
        owner_user = owner_user or self.owner1
        starts = starts or self.block_starts(self.start, self.end)
        with conexion(self.db, escritura=True) as conn:
            owner_id = conn.execute(
                "SELECT id FROM propietarios WHERE usuario_id=?", (owner_user,),
            ).fetchone()["id"]
            for identifier in identifiers:
                conn.execute(
                    "INSERT INTO estacionamientos(identificador,propietario_id,ubicacion,tipo,creado_en) VALUES(?,?,'Nivel 1','Estándar',?)",
                    (identifier, owner_id, self.now.isoformat(timespec="seconds")),
                )
                conn.execute(
                    """INSERT INTO participacion_corporativa
                       (estacionamiento_id,estado,condiciones,creado_en,actualizado_en,actor_usuario_id)
                       VALUES(?,'activa','',?,?,?)""",
                    (identifier, self.now.isoformat(timespec="seconds"),
                     self.now.isoformat(timespec="seconds"), owner_user),
                )
                conn.executemany(
                    "INSERT INTO disponibilidad(estacionamiento_id,inicio,disponible) VALUES(?,?,1)",
                    [(identifier, value) for value in starts],
                )

    @staticmethod
    def block_starts(start, end):
        values = []
        cursor = start
        while cursor < end:
            values.append(cursor.isoformat(timespec="seconds"))
            cursor += timedelta(minutes=30)
        return values

    def request(self, number=1, start=None, end=None, *, distinct_vehicle=False):
        start = start or self.start
        end = end or self.end
        driver, vehicle = self.driver, self.vehicle
        # Capacity stress cases model distinct authorized vehicles.
        if distinct_vehicle:
            with conexion(self.db, escritura=True) as conn:
                vehicle = conn.execute(
                    "INSERT INTO vehiculos(cliente_usuario_id,patente,estado,creado_en) VALUES(?,?,'activo',?)",
                    (self.client, f"T{number:05d}", self.now.isoformat(timespec="seconds")),
                ).lastrowid
                driver = conn.execute(
                    "INSERT INTO conductores(cliente_usuario_id,nombre,estado,creado_en) VALUES(?,?,'activo',?)",
                    (self.client, f"Conductor {number}", self.now.isoformat(timespec="seconds")),
                ).lastrowid
                conn.execute(
                    """INSERT INTO autorizaciones_empresa
                       (convenio_id,conductor_id,vehiculo_id,estado,referencia_externa,registrado_por,
                        valido_desde,valido_hasta,creado_en,actualizado_en)
                       VALUES(?,?,?,'active',?,?,?,?,?,?)""",
                    (self.convenio, driver, vehicle, f"EXT-{number}", self.admin,
                     "2030-01-01T00:00:00", "2030-02-01T00:00:00",
                     self.now.isoformat(timespec="seconds"), self.now.isoformat(timespec="seconds")),
                )
        return solicitar_reserva(
            self.client, self.convenio, driver, vehicle, start, end,
            path=self.db, ahora=self.now, idempotency_key=f"request-{number}",
        )

    def set_cap(self, value):
        with conexion(self.db, escritura=True) as conn:
            conn.execute("UPDATE convenios SET cupo_maximo=? WHERE id=?", (value, self.convenio))

    def test_assignment_uses_participating_space_and_company_as_customer(self):
        self.add_spaces(["B-01"], owner_user=self.owner2)
        self.add_spaces(["A-01"], owner_user=self.owner1)
        request = self.request()
        other_request = self.request(2, distinct_vehicle=True)
        assigned = asignar_reserva(
            self.admin, request["id"], path=self.db, ahora=self.now,
            idempotency_key="assign-1",
        )
        self.assertEqual(assigned["resultado"], "assigned")
        self.assertEqual(assigned["estacionamiento_id"], "A-01")
        self.assertFalse(assigned["monto_es_cobro"])
        self.assertEqual(asignar_reserva(
            self.admin, request["id"], path=self.db, ahora=self.now,
            idempotency_key="assign-1",
        ), assigned)
        with conexion(self.db) as conn:
            booking = conn.execute("SELECT * FROM reservas WHERE solicitud_id=?", (request["id"],)).fetchone()
            self.assertEqual(booking["cliente"], "Acme")
            self.assertEqual(booking["monto"], request["monto"])
            self.assertEqual(booking["estacionamiento_id"], assigned["estacionamiento_id"])
            self.assertEqual(conn.execute("SELECT estado FROM solicitudes_reserva WHERE id=?", (request["id"],)).fetchone()[0], "confirmed")
            self.assertEqual(conn.execute("SELECT count(*) FROM asignaciones_reserva WHERE reserva_id=?", (booking["id"],)).fetchone()[0], 1)
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        with self.assertRaises(ErrorAdministrador):
            asignar_reserva(self.admin, other_request["id"], path=self.db, ahora=self.now, idempotency_key="assign-1")
        inicializar(self.db)
        self.assertEqual(asignar_reserva(
            self.admin, request["id"], path=self.db, ahora=self.now,
            idempotency_key="assign-1",
        ), assigned)
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM reservas WHERE solicitud_id=?", (request["id"],)).fetchone()[0], 1)
            self.assertGreaterEqual(conn.execute("SELECT count(*) FROM eventos_operacion WHERE entity_type='reserva'").fetchone()[0], 1)
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_no_space_is_persisted_idempotently_and_request_remains_pending(self):
        request = self.request()
        with self.assertRaises(ErrorAdministrador):
            asignar_reserva(self.admin, request["id"], path=self.db, ahora=self.now, idempotency_key=" ")
        first = asignar_reserva(self.admin, request["id"], path=self.db, ahora=self.now, idempotency_key="no-space")
        self.assertEqual(first["resultado"], "no_space")
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT estado FROM solicitudes_reserva WHERE id=?", (request["id"],)).fetchone()[0], "pending_assignment")
            self.assertEqual(conn.execute("SELECT count(*) FROM reservas WHERE solicitud_id=?", (request["id"],)).fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT count(*) FROM eventos_operacion WHERE evento='asignacion_sin_espacio'").fetchone()[0], 1)
        self.add_spaces(["LATE-SPACE"])
        self.assertEqual(asignar_reserva(
            self.admin, request["id"], path=self.db, ahora=self.now, idempotency_key="no-space",
        ), first)
        assigned = asignar_reserva(
            self.admin, request["id"], path=self.db, ahora=self.now, idempotency_key="retry-with-new-key",
        )
        self.assertEqual(assigned["resultado"], "assigned")

    def test_assignment_enforces_convenio_capacity_as_concurrent_not_lifetime(self):
        cap_blocks = self.block_starts(self.start, self.end) + self.block_starts(
            datetime(2030, 1, 2, 11), datetime(2030, 1, 2, 12),
        )
        self.add_spaces(["CAP-1", "CAP-2", "CAP-3"], starts=cap_blocks)
        self.set_cap(1)
        first = self.request(1)
        second = self.request(2, distinct_vehicle=True)
        self.assertEqual(asignar_reserva(
            self.admin, first["id"], path=self.db, ahora=self.now, idempotency_key="cap-1",
        )["resultado"], "assigned")
        result = asignar_reserva(
            self.admin, second["id"], path=self.db, ahora=self.now, idempotency_key="cap-2",
        )
        self.assertEqual(result["resultado"], "no_space")
        nonoverlap = self.request(3, datetime(2030, 1, 2, 11), datetime(2030, 1, 2, 12))
        self.assertEqual(asignar_reserva(
            self.admin, nonoverlap["id"], path=self.db, ahora=self.now, idempotency_key="cap-nonoverlap",
        )["resultado"], "assigned")

    def test_assignment_revalidates_active_company_convenio_authorization_and_driver(self):
        self.add_spaces(["ONLY-1"])
        request = self.request()
        with conexion(self.db, escritura=True) as conn:
            conn.execute("UPDATE autorizaciones_empresa SET estado='rejected' WHERE id=?", (self.authorization,))
        with self.assertRaises(ErrorAdministrador):
            asignar_reserva(self.admin, request["id"], path=self.db, ahora=self.now, idempotency_key="auth-invalid")
        with conexion(self.db, escritura=True) as conn:
            conn.execute("UPDATE autorizaciones_empresa SET estado='active' WHERE id=?", (self.authorization,))
            conn.execute("UPDATE conductores SET estado='inactivo' WHERE id=?", (self.driver,))
        with self.assertRaises(ErrorAdministrador):
            asignar_reserva(self.admin, request["id"], path=self.db, ahora=self.now, idempotency_key="driver-inactive")
        with conexion(self.db, escritura=True) as conn:
            conn.execute("UPDATE conductores SET estado='activo' WHERE id=?", (self.driver,))
            conn.execute("UPDATE convenios SET estado='suspendido' WHERE id=?", (self.convenio,))
        with self.assertRaises(ErrorAdministrador):
            asignar_reserva(self.admin, request["id"], path=self.db, ahora=self.now, idempotency_key="agreement-suspended")
        with conexion(self.db, escritura=True) as conn:
            conn.execute("UPDATE convenios SET estado='vigente' WHERE id=?", (self.convenio,))
            conn.execute("UPDATE empresas SET estado='suspendida' WHERE id=(SELECT empresa_id FROM convenios WHERE id=?)", (self.convenio,))
        with self.assertRaises(ErrorAdministrador):
            asignar_reserva(self.admin, request["id"], path=self.db, ahora=self.now, idempotency_key="company-suspended")
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM reservas").fetchone()[0], 0)

    def test_assignment_rejects_unaligned_or_out_of_convenio_period(self):
        request = self.request()
        with conexion(self.db, escritura=True) as conn:
            conn.execute(
                "UPDATE solicitudes_reserva SET inicio='2030-01-02T10:15:00',termino='2030-01-02T11:15:00' WHERE id=?",
                (request["id"],),
            )
        with self.assertRaises(ErrorAdministrador):
            asignar_reserva(self.admin, request["id"], path=self.db, ahora=self.now, idempotency_key="unaligned")

        boundary = self.request(2, datetime(2030, 1, 31, 23, 30), datetime(2030, 2, 1, 0, 0))
        with conexion(self.db, escritura=True) as conn:
            conn.execute("UPDATE autorizaciones_empresa SET valido_hasta='2030-03-01T00:00:00' WHERE id=?", (self.authorization,))
            conn.execute("UPDATE solicitudes_reserva SET termino='2030-02-01T00:30:00' WHERE id=?", (boundary["id"],))
        with self.assertRaises(ErrorAdministrador):
            asignar_reserva(self.admin, boundary["id"], path=self.db, ahora=self.now, idempotency_key="agreement-boundary")

    def test_admin_list_of_reassignment_destinations_is_role_scoped_and_voluntary(self):
        self.add_spaces(["ACTIVE-1"])
        self.add_spaces(["INACTIVE-1"])
        with conexion(self.db, escritura=True) as conn:
            conn.execute("UPDATE participacion_corporativa SET estado='inactiva' WHERE estacionamiento_id='INACTIVE-1'")
        listed = listar_estacionamientos_corporativos(self.admin, path=self.db)
        self.assertEqual([row["estacionamiento_id"] for row in listed], ["ACTIVE-1"])
        with self.assertRaises(ErrorAdministrador):
            listar_estacionamientos_corporativos(self.client, path=self.db)

    def test_admin_read_previews_are_role_scoped(self):
        self.add_spaces(["A-01"], owner_user=self.owner1)
        self.add_spaces(["B-01"], owner_user=self.owner2)
        start, end = self.start.isoformat(timespec="seconds"), self.end.isoformat(timespec="seconds")
        request = self.request()
        candidates = listar_candidatos_asignacion(self.admin, start, end, "B2B", path=self.db, ahora=self.now)
        self.assertEqual(sorted(candidates), ["A-01", "B-01"])
        assigned = asignar_reserva(self.admin, request["id"], path=self.db, ahora=self.now, idempotency_key="preview-assign")
        other = "B-01" if assigned["estacionamiento_id"] == "A-01" else "A-01"
        self.assertEqual(listar_candidatos_asignacion(self.admin, start, end, "B2B", path=self.db, ahora=self.now), [other])
        self.assertEqual(listar_destinos_reasignacion(
            self.admin, assigned["id"], assigned["estacionamiento_id"], start, end,
            path=self.db, ahora=datetime(2030, 1, 2, 10, 15),
        ), [other])
        self.assertEqual(listar_nombres_clientes(self.admin, path=self.db), {self.client: "Cliente"})
        self.assertEqual(listar_eventos_operacion(self.admin, path=self.db)[0]["evento"], "asignada")
        for read in (
            lambda: listar_candidatos_asignacion(self.client, start, end, "B2C", path=self.db),
            lambda: listar_destinos_reasignacion(self.client, assigned["id"], other, start, end, path=self.db),
            lambda: listar_nombres_clientes(self.client, path=self.db),
            lambda: listar_eventos_operacion(self.client, path=self.db),
        ):
            with self.assertRaises(ErrorAdministrador):
                read()

    def test_assignment_rolls_back_reservation_request_and_idempotency_on_audit_failure(self):
        self.add_spaces(["ROLLBACK-1"])
        request = self.request()
        with conexion(self.db, escritura=True) as conn:
            conn.execute("CREATE TRIGGER reject_admin_event BEFORE INSERT ON eventos_operacion WHEN NEW.evento='asignada' BEGIN SELECT RAISE(ABORT,'audit failed'); END")
        with self.assertRaises(Exception):
            asignar_reserva(self.admin, request["id"], path=self.db, ahora=self.now, idempotency_key="rollback-assign")
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT estado FROM solicitudes_reserva WHERE id=?", (request["id"],)).fetchone()[0], "pending_assignment")
            self.assertEqual(conn.execute("SELECT count(*) FROM reservas WHERE solicitud_id=?", (request["id"],)).fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT count(*) FROM asignaciones_reserva").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT count(*) FROM idempotencia_operacion WHERE clave='rollback-assign'").fetchone()[0], 0)

    def test_access_allows_valid_driver_denies_mismatch_and_replays(self):
        self.add_spaces(["ACCESS-1"])
        request = self.request()
        assigned = asignar_reserva(self.admin, request["id"], path=self.db, ahora=self.now, idempotency_key="access-assign")
        access_time = self.start
        with conexion(self.db, escritura=True) as conn:
            conn.execute("UPDATE convenios SET estado='suspendido' WHERE id=?", (self.convenio,))
        allowed = validar_acceso(
            self.admin, assigned["id"], self.driver, "ab 123 cd", path=self.db,
            ahora=access_time, idempotency_key="access-allowed",
        )
        self.assertEqual(allowed["resultado"], "allowed")
        self.assertEqual(validar_acceso(
            self.admin, assigned["id"], self.driver, "ab 123 cd", path=self.db,
            ahora=access_time, idempotency_key="access-allowed",
        ), allowed)
        with conexion(self.db, escritura=True) as conn:
            other_driver = conn.execute(
                "INSERT INTO conductores(cliente_usuario_id,nombre,estado,creado_en) VALUES(?, 'Other','activo',?)",
                (self.client, self.now.isoformat(timespec="seconds")),
            ).lastrowid
        denied = validar_acceso(
            self.admin, assigned["id"], other_driver, "AB123CD", path=self.db,
            ahora=access_time, idempotency_key="access-wrong-driver",
        )
        self.assertEqual(denied["resultado"], "denied")
        wrong_plate = validar_acceso(
            self.admin, assigned["id"], self.driver, "ZZ999ZZ", path=self.db,
            ahora=access_time, idempotency_key="access-wrong-plate",
        )
        self.assertEqual(wrong_plate["resultado"], "denied")
        with self.assertRaises(ErrorAdministrador):
            validar_acceso(self.admin, assigned["id"], 999999, "AB123CD", path=self.db, ahora=access_time, idempotency_key="unknown-driver")
        with self.assertRaises(ErrorAdministrador):
            validar_acceso(self.admin, 999999, self.driver, "AB123CD", path=self.db, ahora=access_time, idempotency_key="unknown-booking")
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM validaciones_acceso WHERE reserva_id=?", (assigned["id"],)).fetchone()[0], 3)
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_reassignment_preserves_booking_and_checks_remaining_aligned_blocks(self):
        self.add_spaces(["A-01"], owner_user=self.owner1)
        self.add_spaces(["B-01"], owner_user=self.owner2)
        request = self.request()
        assigned = asignar_reserva(self.admin, request["id"], path=self.db, ahora=self.now, idempotency_key="reassign-assign")
        reservation_id = assigned["id"]
        with conexion(self.db) as conn:
            before = dict(conn.execute("SELECT * FROM reservas WHERE id=?", (reservation_id,)).fetchone())
        result = reasignar_reserva(
            self.admin, reservation_id, "B-01", "Propietario recupera el espacio",
            path=self.db, ahora=datetime(2030, 1, 2, 10, 15), idempotency_key="move-1",
        )
        self.assertEqual(result["resultado"], "reassigned")
        self.assertEqual(reasignar_reserva(
            self.admin, reservation_id, "B-01", "Propietario recupera el espacio",
            path=self.db, ahora=datetime(2030, 1, 2, 10, 15), idempotency_key="move-1",
        ), result)
        with self.assertRaises(ErrorAdministrador):
            reasignar_reserva(
                self.admin, reservation_id, "B-01", "Otro motivo", path=self.db,
                ahora=datetime(2030, 1, 2, 10, 15), idempotency_key="move-1",
            )
        with conexion(self.db) as conn:
            after = dict(conn.execute("SELECT * FROM reservas WHERE id=?", (reservation_id,)).fetchone())
            segments = conn.execute(
                "SELECT estacionamiento_id,inicio,termino,fin_reasignacion FROM asignaciones_reserva WHERE reserva_id=? ORDER BY id",
                (reservation_id,),
            ).fetchall()
            self.assertEqual((after["inicio"], after["termino"], after["estado"], after["monto"], after["solicitud_id"]),
                             (before["inicio"], before["termino"], before["estado"], before["monto"], before["solicitud_id"]))
            self.assertEqual(after["estacionamiento_id"], "B-01")
            self.assertEqual(len(segments), 2)
            self.assertEqual(segments[0]["fin_reasignacion"], "2030-01-02T10:15:00")
            self.assertEqual(segments[1]["inicio"], "2030-01-02T10:15:00")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_reassignment_rejects_incompatible_type_without_mutation(self):
        self.add_spaces(["TYPE-A", "TYPE-B"])
        request = self.request()
        assigned = asignar_reserva(
            self.admin, request['id'], path=self.db, ahora=self.now,
            idempotency_key='type-assignment',
        )
        with conexion(self.db, escritura=True) as conn:
            conn.execute("UPDATE estacionamientos SET tipo='Accesible' WHERE identificador='TYPE-B'")
        with self.assertRaises(ErrorAdministrador):
            reasignar_reserva(
                self.admin, assigned['id'], 'TYPE-B', 'Contingencia', path=self.db,
                ahora=self.now, idempotency_key='type-reassignment',
            )
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT estacionamiento_id FROM reservas WHERE id=?", (assigned['id'],)).fetchone()[0], 'TYPE-A')
            self.assertEqual(conn.execute("SELECT count(*) FROM asignaciones_reserva WHERE reserva_id=? AND fin_reasignacion IS NULL", (assigned['id'],)).fetchone()[0], 1)

    def test_concurrent_assignments_do_not_overbook_the_last_space(self):
        self.add_spaces(["RACE-1"])
        requests = [self.request(91), self.request(92, distinct_vehicle=True)]
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(
                    asignar_reserva, self.admin, request["id"], path=self.db,
                    ahora=self.now, idempotency_key=f"race-{index}",
                )
                for index, request in enumerate(requests)
            ]
            results = [future.result(timeout=30) for future in futures]
        self.assertEqual(sorted(result["resultado"] for result in results), ["assigned", "no_space"])
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM reservas WHERE estado='vigente'").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT count(*) FROM solicitudes_reserva WHERE estado='pending_assignment'").fetchone()[0], 1)
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_reassignment_audit_failure_rolls_back_segments_reservation_and_idempotency(self):
        self.add_spaces(["AUDIT-A", "AUDIT-B"])
        request = self.request(93)
        assigned = asignar_reserva(
            self.admin, request["id"], path=self.db, ahora=self.now,
            idempotency_key="audit-reassign-assignment",
        )
        with conexion(self.db, escritura=True) as conn:
            conn.execute(
                """CREATE TRIGGER fail_reassignment_audit BEFORE INSERT ON eventos_operacion
                   WHEN NEW.evento='reasignada' BEGIN SELECT RAISE(ABORT,'audit unavailable'); END""",
            )
        with self.assertRaises(sqlite3.IntegrityError):
            reasignar_reserva(
                self.admin, assigned["id"], "AUDIT-B", "Prueba rollback",
                path=self.db, ahora=self.now, idempotency_key="audit-reassign-failure",
            )
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT estacionamiento_id FROM reservas WHERE id=?", (assigned["id"],)).fetchone()[0], "AUDIT-A")
            self.assertEqual(conn.execute("SELECT count(*) FROM asignaciones_reserva WHERE reserva_id=?", (assigned["id"],)).fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT count(*) FROM idempotencia_operacion WHERE clave='audit-reassign-failure'").fetchone()[0], 0)
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_22_of_28_and_35_of_28_capacity_scenarios(self):
        self.add_spaces([f"S-{index:02d}" for index in range(28)])
        for count, expected in ((22, 22), (35, 28)):
            requests = [self.request(1000 + count * 100 + i, distinct_vehicle=True) for i in range(count)]
            assigned = 0
            for index, request in enumerate(requests):
                result = asignar_reserva(
                    self.admin, request["id"], path=self.db, ahora=self.now,
                    idempotency_key=f"capacity-{count}-{index}",
                )
                assigned += result["resultado"] == "assigned"
            self.assertEqual(assigned, expected)
            with conexion(self.db) as conn:
                pending = conn.execute(
                    "SELECT count(*) FROM solicitudes_reserva WHERE estado='pending_assignment'",
                ).fetchone()[0]
                self.assertEqual(pending, count - expected)
            if count == 22:
                request_ids = [row["id"] for row in requests]
                marks = ",".join("?" for _ in request_ids)
                with conexion(self.db, escritura=True) as conn:
                    conn.execute(
                        f"DELETE FROM asignaciones_reserva WHERE reserva_id IN (SELECT id FROM reservas WHERE solicitud_id IN ({marks}))",
                        request_ids,
                    )
                    conn.execute(f"DELETE FROM reservas WHERE solicitud_id IN ({marks})", request_ids)
                    conn.execute(f"DELETE FROM solicitudes_reserva WHERE id IN ({marks})", request_ids)


if __name__ == "__main__":
    unittest.main()
