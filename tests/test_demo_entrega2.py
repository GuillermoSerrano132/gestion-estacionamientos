"""Fixtures B2B reproducibles, aislados y no destructivos para la entrega."""

import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime
from pathlib import Path

from src.database import conexion, inicializar
from src.demo_entrega2 import DemoDataError, cargar_demo_entrega2
from src.usuarios import crear_usuario


class DemoEntrega2Test(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.db = Path(temporary.name) / "demo.sqlite3"
        inicializar(self.db)
        self.admin = crear_usuario("Admin demo", "demo.admin", "Clave temporal 123", "administrador", path=self.db)
        self.client = crear_usuario("Cliente demo", "demo.client", "Clave temporal 123", "cliente", path=self.db)
        self.owner = crear_usuario("Propietario demo", "demo.owner", "Clave temporal 123", path=self.db)
        self.now = datetime(2030, 1, 1, 8)

    def test_demo_creates_pending_requests_and_active_access_fixture_survives_reopen(self):
        result = cargar_demo_entrega2(
            self.db, admin_user_id=self.admin, client_user_id=self.client,
            owner_user_id=self.owner, ahora=self.now,
        )
        self.assertEqual(result["solicitudes"], 2)
        self.assertIsNotNone(result["reserva_acceso_id"])
        self.assertEqual(result["estacionamientos"], ["DEMO-B2B-01", "DEMO-B2B-02"])
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM solicitudes_reserva WHERE estado='pending_assignment'").fetchone()[0], 2)
            self.assertEqual(conn.execute("SELECT count(*) FROM reservas WHERE estado='vigente'").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT count(*) FROM reservas WHERE solicitud_id IS NOT NULL").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT count(*) FROM eventos_operacion WHERE entity_type='solicitud_reserva'").fetchone()[0], 2)
            self.assertEqual(
                conn.execute("SELECT count(DISTINCT vehiculo_id) FROM solicitudes_reserva WHERE estado='pending_assignment'").fetchone()[0],
                2,
            )
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        inicializar(self.db)
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM solicitudes_reserva WHERE estado='pending_assignment'").fetchone()[0], 2)
            self.assertEqual(conn.execute("SELECT count(*) FROM reservas WHERE estado='vigente'").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT count(*) FROM eventos_oferta").fetchone()[0], 6)
            request_ids = [row[0] for row in conn.execute(
                "SELECT id FROM solicitudes_reserva WHERE estado='pending_assignment' ORDER BY id",
            )]
        from src.administrador_reservas import asignar_reserva, reasignar_reserva
        first = asignar_reserva(
            self.admin, request_ids[0], path=self.db, ahora=self.now,
            idempotency_key="demo-assign-first",
        )
        self.assertEqual(first["resultado"], "assigned")
        moved = reasignar_reserva(
            self.admin, first["id"], "DEMO-B2B-02", "Contingencia de demo",
            path=self.db, ahora=self.now, idempotency_key="demo-reassign-first",
        )
        self.assertEqual(moved["estacionamiento_id"], "DEMO-B2B-02")
        second = asignar_reserva(
            self.admin, request_ids[1], path=self.db, ahora=self.now,
            idempotency_key="demo-assign-second",
        )
        self.assertEqual(second["resultado"], "assigned")
        inicializar(self.db)
        with conexion(self.db) as conn:
            assigned = conn.execute(
                "SELECT estacionamiento_id FROM reservas WHERE solicitud_id IN (?,?) ORDER BY solicitud_id",
                request_ids,
            ).fetchall()
            self.assertEqual([row[0] for row in assigned], ["DEMO-B2B-02", "DEMO-B2B-01"])
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_demo_supports_particular_reservation_without_convenio(self):
        from datetime import timedelta
        from src.cliente import solicitar_reserva_particular, cancelar_reserva_particular
        from src.administrador_particular import asignar_reserva_particular
        cargar_demo_entrega2(self.db, admin_user_id=self.admin,
                             client_user_id=self.client, owner_user_id=self.owner, ahora=self.now)
        start = datetime(2030, 1, 2, 14)
        with conexion(self.db) as conn:
            vehicle = conn.execute("SELECT id FROM vehiculos WHERE patente='DEMOP01'").fetchone()
            self.assertIsNotNone(vehicle)
            self.assertEqual(conn.execute("SELECT count(*) FROM disponibilidad WHERE estacionamiento_id='DEMO-B2C-01' AND disponible=1").fetchone()[0], 2)
        request = solicitar_reserva_particular(self.client, vehicle[0], start,
                                                start + timedelta(hours=1), path=self.db,
                                                ahora=self.now, idempotency_key='demo-b2c-request')
        assigned = asignar_reserva_particular(self.admin, request['id'], path=self.db,
                                               ahora=self.now, idempotency_key='demo-b2c-assign')
        self.assertEqual(assigned['estacionamiento_id'], 'DEMO-B2C-01')
        cancelar_reserva_particular(self.client, assigned['id'], 'Demostración', path=self.db,
                                    ahora=self.now, idempotency_key='demo-b2c-cancel')
        inicializar(self.db)
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT estado FROM reservas WHERE id=?', (assigned['id'],)).fetchone()[0], 'cancelada')
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_duplicate_demo_refuses_to_mutate_existing_dataset(self):
        cargar_demo_entrega2(
            self.db, admin_user_id=self.admin, client_user_id=self.client,
            owner_user_id=self.owner, ahora=self.now,
        )
        with conexion(self.db) as conn:
            before = tuple(conn.execute(
                "SELECT (SELECT count(*) FROM empresas),(SELECT count(*) FROM convenios),"
                "(SELECT count(*) FROM solicitudes_reserva),(SELECT count(*) FROM eventos_operacion)"
            ).fetchone())
        with self.assertRaises(DemoDataError):
            cargar_demo_entrega2(
                self.db, admin_user_id=self.admin, client_user_id=self.client,
                owner_user_id=self.owner, ahora=self.now,
            )
        with conexion(self.db) as conn:
            after = tuple(conn.execute(
                "SELECT (SELECT count(*) FROM empresas),(SELECT count(*) FROM convenios),"
                "(SELECT count(*) FROM solicitudes_reserva),(SELECT count(*) FROM eventos_operacion)"
            ).fetchone())
        self.assertEqual(after, before)

    def test_demo_requires_three_correct_roles_before_writing(self):
        with self.assertRaises(DemoDataError):
            cargar_demo_entrega2(
                self.db, admin_user_id=self.client, client_user_id=self.admin,
                owner_user_id=self.owner, ahora=self.now,
            )
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM empresas").fetchone()[0], 0)

    def test_cli_rejects_existing_database_without_mutation(self):
        from src.demo_entrega2 import main
        with conexion(self.db) as conn:
            before = conn.execute('SELECT count(*) FROM usuarios').fetchone()[0]
        with patch('sys.argv', ['demo', '--db', str(self.db)]):
            with self.assertRaises(SystemExit):
                main()
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM usuarios').fetchone()[0], before)

    def test_cli_rejects_concurrent_creation_before_initialization(self):
        from src.demo_entrega2 import main
        target = self.db.parent / 'new-demo.sqlite3'
        sentinel = b'CREATED BY ANOTHER PROCESS'
        def other_process_created_file(*_args, **_kwargs):
            target.write_bytes(sentinel)
            raise FileExistsError(target)
        with patch('sys.argv', ['demo', '--db', str(target)]), patch(
            'src.demo_entrega2.os.open', side_effect=other_process_created_file
        ) as exclusive_open:
            with self.assertRaises(SystemExit):
                main()
        exclusive_open.assert_called_once()
        self.assertEqual(target.read_bytes(), sentinel)

    def test_cli_rejects_default_operational_path_even_if_missing(self):
        from src.demo_entrega2 import main
        target = self.db.parent / 'operational-missing.sqlite3'
        with patch('sys.argv', ['demo', '--db', str(target)]), patch(
            'src.demo_entrega2.DEFAULT_DB', target
        ):
            with self.assertRaises(SystemExit):
                main()
        self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
