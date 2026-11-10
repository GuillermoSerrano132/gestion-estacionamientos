import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from src.database import conexion, inicializar
from src.usuarios import crear_usuario


class ClienteParticularTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "b2c.sqlite3"
        inicializar(self.db)
        self.client = crear_usuario("Cliente", "b2c.client", "Clave fuerte 123", "cliente", path=self.db)
        self.other = crear_usuario("Otro", "b2c.other", "Clave fuerte 123", "cliente", path=self.db)
        self.now = datetime(2030, 1, 1, 8)
        with conexion(self.db, escritura=True) as conn:
            self.vehicle = conn.execute(
                "INSERT INTO vehiculos(cliente_usuario_id,patente,estado,creado_en) VALUES(?, 'AB123CD','activo',?)",
                (self.client, self.now.isoformat()),
            ).lastrowid
            self.inactive_vehicle = conn.execute(
                "INSERT INTO vehiculos(cliente_usuario_id,patente,estado,creado_en) VALUES(?, 'ZZ123ZZ','inactivo',?)",
                (self.client, self.now.isoformat()),
            ).lastrowid

    def test_cliente_puede_solicitar_reserva_particular_sin_convenio(self):
        from src.cliente import solicitar_reserva_particular

        result = solicitar_reserva_particular(
            self.client, self.vehicle, "2030-01-02T10:00:00", "2030-01-02T11:00:00",
            path=self.db, ahora=self.now, idempotency_key="b2c-request-1",
        )
        self.assertEqual(result["modalidad"], "particular")
        self.assertEqual(result["estado"], "pending_assignment")
        self.assertFalse(result["monto_es_cobro"])
        replay = solicitar_reserva_particular(
            self.client, self.vehicle, "2030-01-02T10:00:00", "2030-01-02T11:00:00",
            path=self.db, ahora=self.now, idempotency_key="b2c-request-1",
        )
        self.assertEqual(replay["id"], result["id"])
        with conexion(self.db) as conn:
            row = conn.execute("SELECT * FROM solicitudes_particulares WHERE id=?", (result["id"],)).fetchone()
            self.assertEqual(row["cliente_usuario_id"], self.client)
            self.assertEqual(row["vehiculo_id"], self.vehicle)
            self.assertEqual(conn.execute("SELECT count(*) FROM convenios").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT count(*) FROM reservas").fetchone()[0], 0)

    def test_solicitud_particular_rechaza_vehiculo_ajeno_o_inactivo(self):
        from src.cliente import ErrorCliente, solicitar_reserva_particular

        for vehicle_id, actor in ((self.vehicle, self.other), (self.inactive_vehicle, self.client)):
            with self.subTest(vehicle_id=vehicle_id, actor=actor):
                with self.assertRaises(ErrorCliente):
                    solicitar_reserva_particular(
                        actor, vehicle_id, "2030-01-02T10:00:00", "2030-01-02T11:00:00",
                        path=self.db, ahora=self.now, idempotency_key=f"bad-{vehicle_id}-{actor}",
                    )
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM solicitudes_particulares").fetchone()[0], 0)

    def test_cancelacion_de_solicitud_particular_pendiente_y_lectura_acotada(self):
        from src.cliente import cancelar_solicitud_particular, listar_solicitudes_particulares, solicitar_reserva_particular

        request = solicitar_reserva_particular(
            self.client, self.vehicle, "2030-01-02T10:00:00", "2030-01-02T11:00:00",
            path=self.db, ahora=self.now, idempotency_key="b2c-cancel-request",
        )
        self.assertEqual(len(listar_solicitudes_particulares(self.client, path=self.db)), 1)
        self.assertEqual(listar_solicitudes_particulares(self.other, path=self.db), [])
        cancelled = cancelar_solicitud_particular(
            self.client, request["id"], "Cambio de planes", path=self.db,
            ahora=self.now, idempotency_key="b2c-cancel-1",
        )
        self.assertEqual(cancelled["estado"], "cancelled")
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT estado FROM solicitudes_particulares WHERE id=?", (request["id"],)).fetchone()[0], "cancelled")
            self.assertEqual(conn.execute("SELECT count(*) FROM eventos_operacion WHERE evento='solicitud_particular_cancelada'").fetchone()[0], 1)

    def test_solictud_particular_exige_bloques_validos_y_permite_solo_cliente(self):
        from src.cliente import ErrorCliente, solicitar_reserva_particular

        for start, end in (("2030-01-02T10:15:00", "2030-01-02T11:00:00"), ("2030-01-02T10:00:00", "2030-01-02T10:00:00")):
            with self.subTest(start=start, end=end), self.assertRaises(ErrorCliente):
                solicitar_reserva_particular(
                    self.client, self.vehicle, start, end, path=self.db,
                    ahora=self.now, idempotency_key=f"invalid-{start}",
                )
        with self.assertRaises(ErrorCliente):
            solicitar_reserva_particular(
                999999, self.vehicle, "2030-01-02T10:00:00", "2030-01-02T11:00:00",
                path=self.db, ahora=self.now, idempotency_key="not-client",
            )


if __name__ == "__main__":
    unittest.main()
