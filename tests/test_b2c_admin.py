import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from src.cliente import solicitar_reserva_particular
from src.database import conexion, inicializar
from src.usuarios import crear_usuario
from src.propietario import registrar_estacionamiento


class AdminParticularTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "admin_b2c.sqlite3"
        inicializar(self.db)
        self.admin = crear_usuario("Admin", "admin.b2c", "Clave fuerte 123", "administrador", path=self.db)
        self.client = crear_usuario("Cliente", "client.b2c", "Clave fuerte 123", "cliente", path=self.db)
        self.owner = crear_usuario("Dueño", "owner.b2c", "Clave fuerte 123", path=self.db)
        self.now = datetime(2030, 1, 1, 8)
        self.start = datetime(2030, 1, 2, 10)
        self.end = self.start + timedelta(hours=1)
        with conexion(self.db, escritura=True) as conn:
            self.vehicle = conn.execute(
                "INSERT INTO vehiculos(cliente_usuario_id,patente,estado,creado_en) VALUES(?, 'AB123CD','activo',?)",
                (self.client, self.now.isoformat()),
            ).lastrowid
        self.request = solicitar_reserva_particular(
            self.client, self.vehicle, self.start, self.end, path=self.db,
            ahora=self.now, idempotency_key="request-b2c",
        )
        owner_id = self._owner_profile()
        registrar_estacionamiento(owner_id, "B2C-01", "Nivel 1", "Estándar", path=self.db, ahora=self.now)
        with conexion(self.db, escritura=True) as conn:
            conn.executemany(
                "INSERT INTO disponibilidad(estacionamiento_id,inicio,disponible) VALUES('B2C-01',?,1)",
                [(self.start.isoformat(),), ((self.start + timedelta(minutes=30)).isoformat(),)],
            )

    def _owner_profile(self):
        with conexion(self.db) as conn:
            return conn.execute("SELECT id FROM propietarios WHERE usuario_id=?", (self.owner,)).fetchone()[0]

    def test_admin_asigna_solicitud_particular_sin_convenio_con_reserva_y_historial(self):
        from src.administrador_particular import asignar_reserva_particular

        result = asignar_reserva_particular(
            self.admin, self.request["id"], path=self.db, ahora=self.now,
            idempotency_key="assign-b2c",
        )
        self.assertEqual(result["status"], "assigned")
        self.assertEqual(result["estacionamiento_id"], "B2C-01")
        with conexion(self.db) as conn:
            reservation = conn.execute(
                "SELECT solicitud_id,solicitud_particular_id,estado FROM reservas WHERE id=?",
                (result["id"],),
            ).fetchone()
            self.assertEqual(reservation["solicitud_id"], None)
            self.assertEqual(reservation["solicitud_particular_id"], self.request["id"])
            self.assertEqual(reservation["estado"], "vigente")
            self.assertEqual(conn.execute("SELECT estado FROM solicitudes_particulares WHERE id=?", (self.request["id"],)).fetchone()[0], "confirmed")
            self.assertEqual(conn.execute("SELECT count(*) FROM asignaciones_reserva WHERE reserva_id=?", (result["id"],)).fetchone()[0], 1)
            from src.equidad import _assignment_segments
            segments = _assignment_segments(
                conn, ["B2C-01"], datetime(2030, 1, 1), datetime(2030, 1, 3),
            )
            self.assertEqual(len(segments), 1, "la asignación B2C debe contar en la equidad común")
        replay = asignar_reserva_particular(
            self.admin, self.request["id"], path=self.db, ahora=self.now,
            idempotency_key="assign-b2c",
        )
        self.assertEqual(replay["id"], result["id"])

    def test_no_se_asigna_a_cliente_sin_disponibilidad(self):
        from src.administrador_particular import ErrorAdministrador, asignar_reserva_particular

        with conexion(self.db, escritura=True) as conn:
            conn.execute("DELETE FROM disponibilidad WHERE estacionamiento_id='B2C-01'")
        with self.assertRaises(ErrorAdministrador):
            asignar_reserva_particular(
                self.client, self.request["id"], path=self.db, ahora=self.now,
                idempotency_key="not-admin-b2c",
            )
        result = asignar_reserva_particular(
            self.admin, self.request["id"], path=self.db, ahora=self.now,
            idempotency_key="assign-no-space-b2c",
        )
        self.assertEqual(result["status"], "no_space")
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM reservas").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT estado FROM solicitudes_particulares WHERE id=?", (self.request["id"],)).fetchone()[0], "pending_assignment")

    def test_acceso_particular_valida_horario_y_patente_y_audita(self):
        from src.administrador_particular import asignar_reserva_particular, validar_acceso_particular

        assigned = asignar_reserva_particular(
            self.admin, self.request["id"], path=self.db, ahora=self.now,
            idempotency_key="assign-for-access",
        )
        check_time = self.start + timedelta(minutes=15)
        denied = validar_acceso_particular(
            self.admin, assigned["id"], "XX999XX", path=self.db,
            ahora=check_time, idempotency_key="access-denied",
        )
        allowed = validar_acceso_particular(
            self.admin, assigned["id"], "AB 123 CD", path=self.db,
            ahora=check_time, idempotency_key="access-allowed",
        )
        self.assertEqual(denied["resultado"], "denied")
        self.assertEqual(allowed["resultado"], "allowed")
        with conexion(self.db) as conn:
            self.assertEqual(
                [row[0] for row in conn.execute(
                    "SELECT resultado FROM validaciones_acceso_particular WHERE reserva_id=? ORDER BY id",
                    (assigned["id"],),
                )],
                ["denied", "allowed"],
            )


if __name__ == "__main__":
    unittest.main()
