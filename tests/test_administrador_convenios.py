"""Contrato de servicios administrativos para empresas y convenios."""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from src.database import conexion, inicializar
from src.usuarios import crear_usuario
from src.administrador_convenios import (
    ErrorAdministracion,
    crear_empresa,
    gestionar_convenio,
    listar_autorizaciones_pendientes,
    listar_convenios,
    listar_empresas,
    registrar_confirmacion_empresa,
)


class AdministradorConveniosTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "admin.sqlite3"
        inicializar(self.path)
        self.admin = crear_usuario("Admin", "admin.test", "Clave de test 123", "administrador", path=self.path)
        self.client = crear_usuario("Cliente", "client.test", "Clave de test 123", "cliente", path=self.path)
        self.owner = crear_usuario("Owner", "owner.test", "Clave de test 123", path=self.path)
        self.now = datetime(2030, 1, 1, 8)
        with conexion(self.path, escritura=True) as conn:
            self.company_id = conn.execute(
                "INSERT INTO empresas(nombre,estado,creado_en) VALUES('Acme','activa',?)",
                (self.now.isoformat(timespec="seconds"),),
            ).lastrowid
            self.convenio_id = conn.execute(
                """INSERT INTO convenios
                   (empresa_id,nombre,vigente_desde,vigente_hasta,estado,cupo_maximo,condiciones,creado_en,actualizado_en)
                   VALUES(?,?,?,?, 'vigente',4,'',?,?)""",
                (self.company_id, "Plan", "2030-01-01T00:00:00", "2030-02-01T00:00:00",
                 self.now.isoformat(timespec="seconds"), self.now.isoformat(timespec="seconds")),
            ).lastrowid

    def create_company(self, name="Nueva", key="company"):
        return crear_empresa(self.admin, name, path=self.path, ahora=self.now, idempotency_key=key)

    def create_agreement(self, name, start, end, cap=4, key=None):
        return gestionar_convenio(
            self.admin, "crear", empresa_id=self.company_id, nombre=name,
            vigente_desde=start, vigente_hasta=end, cupo_maximo=cap, condiciones="terms",
            path=self.path, ahora=self.now, idempotency_key=key or f"agreement-{name}",
        )

    def create_confirmed_request(self, start, end):
        now = self.now.isoformat(timespec="seconds")
        with conexion(self.path, escritura=True) as conn:
            vehicle_number = conn.execute(
                "SELECT count(*) FROM vehiculos WHERE cliente_usuario_id=?", (self.client,),
            ).fetchone()[0] + 1
            driver = conn.execute(
                "INSERT INTO conductores(cliente_usuario_id,nombre,estado,creado_en) VALUES(?, 'Driver','activo',?)",
                (self.client, now),
            ).lastrowid
            vehicle = conn.execute(
                "INSERT INTO vehiculos(cliente_usuario_id,patente,estado,creado_en) VALUES(?,?,'activo',?)",
                (self.client, f"AA{vehicle_number:03d}AA", now),
            ).lastrowid
            authorization = conn.execute(
                """INSERT INTO autorizaciones_empresa
                   (convenio_id,conductor_id,vehiculo_id,estado,referencia_externa,registrado_por,
                    valido_desde,valido_hasta,creado_en,actualizado_en)
                   VALUES(?,?,?,'active','REF',?,?,?, ?,?)""",
                (self.convenio_id, driver, vehicle, self.admin, start, end, now, now),
            ).lastrowid
            return conn.execute(
                """INSERT INTO solicitudes_reserva
                   (cliente_usuario_id,convenio_id,conductor_id,vehiculo_id,autorizacion_id,
                    inicio,termino,estado,monto,tarifa_bloque,creada_en,actualizada_en)
                   VALUES(?,?,?,?,?,?,?,'confirmed',1000,'{}',?,?)""",
                (self.client, self.convenio_id, driver, vehicle, authorization,
                 start, end, now, now),
            ).lastrowid

    def test_company_create_requires_admin_and_replays_idempotently(self):
        result = self.create_company()
        self.assertEqual(self.create_company(), result)
        with self.assertRaises(ErrorAdministracion):
            crear_empresa(self.admin, "Different", path=self.path, ahora=self.now, idempotency_key="company")
        with self.assertRaises((ErrorAdministracion, PermissionError)):
            crear_empresa(self.client, "Forbidden", path=self.path, ahora=self.now, idempotency_key="no-admin")
        with self.assertRaises(ErrorAdministracion):
            crear_empresa(self.admin, "No Key", path=self.path, ahora=self.now, idempotency_key="  ")
        with self.assertRaises(ErrorAdministracion):
            crear_empresa(self.admin, "Long Key", path=self.path, ahora=self.now, idempotency_key="k" * 128 + " ")
        self.assertIn("Nueva", [row["nombre"] for row in listar_empresas(self.admin, path=self.path)])

    def test_agreement_overlap_state_transitions_and_date_validation(self):
        with self.assertRaises(ErrorAdministracion):
            self.create_agreement("Overlap", "2030-01-31T00:00:00", "2030-03-01T00:00:00")
        with self.assertRaises(ErrorAdministracion):
            self.create_agreement("BadDate", "2030-01-01T00:00:00Z", "2030-03-01T00:00:00")
        agreement_id = self.create_agreement("Second", "2030-02-01T00:00:00", "2030-03-01T00:00:00")["id"]
        with self.assertRaises(ErrorAdministracion):
            gestionar_convenio(
                self.admin, "activar", convenio_id=agreement_id, path=self.path,
                ahora=self.now, idempotency_key="activate-early",
            )
        activated = gestionar_convenio(
            self.admin, "activar", convenio_id=agreement_id, path=self.path,
            ahora=datetime(2030, 2, 2), idempotency_key="activate",
        )
        self.assertEqual(activated["estado"], "vigente")
        self.assertEqual(gestionar_convenio(
            self.admin, "activar", convenio_id=agreement_id, path=self.path,
            ahora=datetime(2030, 2, 2), idempotency_key="activate",
        ), activated)
        with self.assertRaises(ErrorAdministracion):
            gestionar_convenio(
                self.admin, "activar", convenio_id=agreement_id, path=self.path,
                ahora=datetime(2030, 2, 2), idempotency_key="activate-invalid-again",
            )
        self.assertEqual(gestionar_convenio(
            self.admin, "suspender", convenio_id=agreement_id, path=self.path,
            ahora=datetime(2030, 2, 2), idempotency_key="suspend",
        )["estado"], "suspendido")
        self.assertEqual(gestionar_convenio(
            self.admin, "reactivar", convenio_id=agreement_id, path=self.path,
            ahora=datetime(2030, 2, 2), idempotency_key="reactivate",
        )["estado"], "vigente")
        self.assertEqual(gestionar_convenio(
            self.admin, "cancelar", convenio_id=agreement_id, path=self.path,
            ahora=datetime(2030, 2, 2), idempotency_key="cancel",
        )["estado"], "cancelado")
        with self.assertRaises(ErrorAdministracion):
            gestionar_convenio(
                self.admin, "actualizar", convenio_id=agreement_id, cupo_maximo=3,
                path=self.path, ahora=datetime(2030, 2, 2), idempotency_key="update-cancelled",
            )

    def test_cupo_uses_peak_concurrency_and_preserves_confirmed_dates(self):
        self.create_confirmed_request("2030-01-03T10:00:00", "2030-01-03T11:00:00")
        self.create_confirmed_request("2030-01-03T11:00:00", "2030-01-03T12:00:00")
        result = gestionar_convenio(
            self.admin, "actualizar", convenio_id=self.convenio_id, cupo_maximo=1,
            path=self.path, ahora=self.now, idempotency_key="cap-disjoint",
        )
        self.assertEqual(result["cupo_maximo"], 1)
        self.create_confirmed_request("2030-01-04T10:00:00", "2030-01-04T11:00:00")
        self.create_confirmed_request("2030-01-04T10:30:00", "2030-01-04T11:30:00")
        with self.assertRaises(ErrorAdministracion):
            gestionar_convenio(
                self.admin, "actualizar", convenio_id=self.convenio_id, cupo_maximo=1,
                path=self.path, ahora=self.now, idempotency_key="cap-overlap",
            )
        with self.assertRaises(ErrorAdministracion):
            gestionar_convenio(
                self.admin, "actualizar", convenio_id=self.convenio_id,
                vigente_hasta="2030-01-03T10:30:00", path=self.path,
                ahora=self.now, idempotency_key="exclude-confirmed",
            )

    def test_authorization_confirmation_sets_admin_and_is_listed_until_confirmed(self):
        now = self.now.isoformat(timespec="seconds")
        with conexion(self.path, escritura=True) as conn:
            driver = conn.execute(
                "INSERT INTO conductores(cliente_usuario_id,nombre,estado,creado_en) VALUES(?, 'Driver','activo',?)",
                (self.client, now),
            ).lastrowid
            vehicle = conn.execute(
                "INSERT INTO vehiculos(cliente_usuario_id,patente,estado,creado_en) VALUES(?, 'BB123BB','activo',?)",
                (self.client, now),
            ).lastrowid
            authorization = conn.execute(
                """INSERT INTO autorizaciones_empresa
                   (convenio_id,conductor_id,vehiculo_id,estado,registrado_por,valido_desde,creado_en,actualizado_en)
                   VALUES(?,?,?,'pending',?,?,?,?)""",
                (self.convenio_id, driver, vehicle, self.client, now, now, now),
            ).lastrowid
        self.assertEqual(len(listar_autorizaciones_pendientes(self.admin, path=self.path)), 1)
        result = registrar_confirmacion_empresa(
            self.admin, authorization, "active", "ACME-REF", now, None,
            path=self.path, ahora=self.now, idempotency_key="auth-confirm",
        )
        self.assertEqual(result["estado"], "active")
        with conexion(self.path) as conn:
            row = conn.execute("SELECT estado,registrado_por,referencia_externa FROM autorizaciones_empresa WHERE id=?", (authorization,)).fetchone()
            self.assertEqual((row["estado"], row["registrado_por"], row["referencia_externa"]), ("active", self.admin, "ACME-REF"))
        with self.assertRaises(ErrorAdministracion):
            registrar_confirmacion_empresa(
                self.admin, authorization, "rejected", "OTHER", now, None,
                path=self.path, ahora=self.now, idempotency_key="auth-second-result",
            )
        with conexion(self.path, escritura=True) as conn:
            second_auth = conn.execute(
                """INSERT INTO autorizaciones_empresa
                   (convenio_id,conductor_id,vehiculo_id,estado,registrado_por,valido_desde,creado_en,actualizado_en)
                   SELECT convenio_id,conductor_id,vehiculo_id,'pending',?,?,?,?
                   FROM autorizaciones_empresa WHERE id=?""",
                (self.client, now, now, now, authorization),
            ).lastrowid
        rejected = registrar_confirmacion_empresa(
            self.admin, second_auth, "rejected", "ACME-DENIED", now, None,
            path=self.path, ahora=self.now, idempotency_key="auth-rejected",
        )
        self.assertEqual(rejected["estado"], "rejected")

    def test_audit_failure_rolls_back_company_and_idempotency(self):
        with conexion(self.path, escritura=True) as conn:
            conn.execute("CREATE TRIGGER fail_audit BEFORE INSERT ON eventos_operacion BEGIN SELECT RAISE(ABORT,'audit failed'); END")
        with self.assertRaises(Exception):
            self.create_company("Rollback", "rollback")
        with conexion(self.path) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM empresas WHERE nombre='Rollback'").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT count(*) FROM idempotencia_operacion WHERE clave='rollback'").fetchone()[0], 0)
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])


if __name__ == "__main__":
    unittest.main()
