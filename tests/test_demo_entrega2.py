"""Fixtures B2B reproducibles, aislados y no destructivos para la entrega."""

import tempfile
import unittest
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
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        inicializar(self.db)
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM solicitudes_reserva WHERE estado='pending_assignment'").fetchone()[0], 2)
            self.assertEqual(conn.execute("SELECT count(*) FROM reservas WHERE estado='vigente'").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT count(*) FROM eventos_oferta").fetchone()[0], 4)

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


if __name__ == "__main__":
    unittest.main()
