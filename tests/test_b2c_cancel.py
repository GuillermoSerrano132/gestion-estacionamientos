import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from src.cliente import registrar_vehiculo, solicitar_reserva_particular
from src.database import conexion, inicializar
from src.usuarios import crear_usuario


class CancelarReservaParticularTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "cancel_b2c.sqlite3"
        inicializar(self.db)
        self.client = crear_usuario("Cliente", "cancel.b2c", "Clave fuerte 123", "cliente", path=self.db)
        self.admin = crear_usuario("Admin", "cancel.admin", "Clave fuerte 123", "administrador", path=self.db)
        self.owner = crear_usuario("Dueño", "cancel.owner", "Clave fuerte 123", path=self.db)
        self.now = datetime(2030, 1, 1, 8)
        self.vehicle = registrar_vehiculo(self.client, "AB123CD", path=self.db,
                                           ahora=self.now, idempotency_key="vehicle")
        self.request = solicitar_reserva_particular(
            self.client, self.vehicle["id"], "2030-01-02T10:00:00", "2030-01-02T11:00:00",
            path=self.db, ahora=self.now, idempotency_key="request",
        )
        with conexion(self.db) as conn:
            owner_id = conn.execute("SELECT id FROM propietarios WHERE usuario_id=?", (self.owner,)).fetchone()[0]
        from src.propietario import registrar_estacionamiento
        registrar_estacionamiento(owner_id, "CANCEL-B2C", "Nivel 1", "Estándar", path=self.db, ahora=self.now)
        with conexion(self.db, escritura=True) as conn:
            conn.executemany(
                "INSERT INTO disponibilidad(estacionamiento_id,inicio,disponible) VALUES('CANCEL-B2C',?,1)",
                [("2030-01-02T10:00:00",), ("2030-01-02T10:30:00",)],
            )
        from src.administrador_particular import asignar_reserva_particular
        self.booking = asignar_reserva_particular(
            self.admin, self.request["id"], path=self.db, ahora=self.now,
            idempotency_key="assign",
        )

    def test_cliente_cancela_reserva_particular_confirmada_con_liquidacion_pendiente(self):
        from src.cliente import cancelar_reserva_particular

        result = cancelar_reserva_particular(
            self.client, self.booking["id"], "Cambio de planes", path=self.db,
            ahora=datetime(2030, 1, 2, 9), idempotency_key="cancel-booking",
        )
        self.assertEqual(result["estado"], "cancelada")
        self.assertEqual(result["liquidacion"], "pendiente_verificacion")
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT estado FROM reservas WHERE id=?", (self.booking["id"],)).fetchone()[0], "cancelada")
            self.assertEqual(conn.execute("SELECT count(*) FROM reembolsos WHERE reserva_id=?", (self.booking["id"],)).fetchone()[0], 0)
            self.assertIsNotNone(conn.execute("SELECT fin_reasignacion FROM asignaciones_reserva WHERE reserva_id=?", (self.booking["id"],)).fetchone()[0])

    def test_recuperacion_del_propietario_reasigna_reserva_b2c_y_conserva_traza(self):
        from src.propietario import cambiar_disponibilidad_autenticada, registrar_estacionamiento

        with conexion(self.db) as conn:
            owner_id = conn.execute("SELECT id FROM propietarios WHERE usuario_id=?", (self.owner,)).fetchone()[0]
        registrar_estacionamiento(owner_id, "ALT-B2C", "Nivel 1", "Estándar", path=self.db, ahora=self.now)
        with conexion(self.db, escritura=True) as conn:
            conn.executemany(
                "INSERT INTO disponibilidad(estacionamiento_id,inicio,disponible) VALUES('ALT-B2C',?,1)",
                [("2030-01-02T10:00:00",), ("2030-01-02T10:30:00",)],
            )

        result = cambiar_disponibilidad_autenticada(
            self.owner, "CANCEL-B2C", datetime(2030, 1, 2, 10), datetime(2030, 1, 2, 11),
            "bloquear", path=self.db, ahora=self.now, idempotency_key="owner-recovery-b2c",
        )
        self.assertEqual(result["reubicadas"], [{"reserva_id": self.booking["id"], "destino": "ALT-B2C"}])
        with conexion(self.db) as conn:
            reservation = conn.execute("SELECT estacionamiento_id, estado FROM reservas WHERE id=?", (self.booking["id"],)).fetchone()
            self.assertEqual(tuple(reservation), ("ALT-B2C", "vigente"))
            segments = conn.execute("SELECT estacionamiento_id, fin_reasignacion FROM asignaciones_reserva WHERE reserva_id=? ORDER BY id", (self.booking["id"],)).fetchall()
            self.assertEqual([row["estacionamiento_id"] for row in segments], ["CANCEL-B2C", "ALT-B2C"])
            self.assertIsNotNone(segments[0]["fin_reasignacion"])

    def test_recuperacion_sin_alternativa_cancela_b2c_sin_inventar_reembolso(self):
        from src.propietario import cambiar_disponibilidad_autenticada

        result = cambiar_disponibilidad_autenticada(
            self.owner, "CANCEL-B2C", datetime(2030, 1, 2, 10), datetime(2030, 1, 2, 11),
            "bloquear", path=self.db, ahora=self.now, idempotency_key="owner-cancel-b2c",
        )
        self.assertEqual(result["reubicadas"], [])
        self.assertEqual(result["canceladas"], [{"reserva_id": self.booking["id"], "reembolso": 0}])
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT estado FROM reservas WHERE id=?", (self.booking["id"],)).fetchone()[0], "cancelada")
            self.assertEqual(conn.execute("SELECT estado FROM solicitudes_particulares WHERE id=?", (self.request["id"],)).fetchone()[0], "cancelled")
            self.assertEqual(conn.execute("SELECT count(*) FROM reembolsos WHERE reserva_id=?", (self.booking["id"],)).fetchone()[0], 0)
            self.assertIsNotNone(conn.execute("SELECT fin_reasignacion FROM asignaciones_reserva WHERE reserva_id=?", (self.booking["id"],)).fetchone()[0])


if __name__ == "__main__":
    unittest.main()
