import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from src.database import conexion, inicializar
from src.propietario import cambiar_disponibilidad
from src.usuarios import crear_usuario


class ContingenciaCorporativaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'corporate.sqlite3'
        inicializar(self.db)
        self.owner_user = crear_usuario('Owner One', 'owner.one', 'Contrasena prueba 123', path=self.db)
        self.other_owner_user = crear_usuario('Owner Two', 'owner.two', 'Contrasena prueba 123', path=self.db)
        self.client_user = crear_usuario('Client', 'client.one', 'Contrasena prueba 123', rol='cliente', path=self.db)
        self.admin_user = crear_usuario('Admin', 'admin.one', 'Contrasena prueba 123', rol='administrador', path=self.db)
        self.start = datetime(2030, 1, 2, 9)
        self.end = self.start + timedelta(hours=1)
        self.now = datetime(2030, 1, 2, 8)
        self.owner_id = self._create_booking(with_access=True, target_participation=False)

    def _create_booking(self, *, with_access, target_participation):
        stamp = '2030-01-01T08:00:00'
        with conexion(self.db, escritura=True) as conn:
            owner_id = conn.execute('SELECT id FROM propietarios WHERE usuario_id=?', (self.owner_user,)).fetchone()[0]
            other_owner_id = conn.execute('SELECT id FROM propietarios WHERE usuario_id=?', (self.other_owner_user,)).fetchone()[0]
            conn.execute("INSERT INTO estacionamientos VALUES('E1',?,'Nivel 1','Estándar',?)", (owner_id, stamp))
            conn.execute("INSERT INTO estacionamientos VALUES('E2',?,'Nivel 2','Estándar',?)", (other_owner_id, stamp))
            for space, user in [('E1', self.owner_user), ('E2', self.other_owner_user)]:
                conn.execute(
                    """INSERT INTO participacion_corporativa
                       (estacionamiento_id,estado,condiciones,creado_en,actualizado_en,actor_usuario_id)
                       VALUES(?, 'activa', '', ?, ?, ?)""",
                    (space, stamp, stamp, user),
                )
            if not target_participation:
                conn.execute("UPDATE participacion_corporativa SET estado='inactiva' WHERE estacionamiento_id='E2'")
            conn.executemany(
                "INSERT INTO disponibilidad(estacionamiento_id,inicio,disponible) VALUES('E2',?,1)",
                [(self.start.isoformat(timespec='seconds'),),
                 ((self.start + timedelta(minutes=30)).isoformat(timespec='seconds'),)],
            )
            company_id = conn.execute("INSERT INTO empresas(nombre,estado) VALUES('Acme','activa')").lastrowid
            agreement_id = conn.execute(
                """INSERT INTO convenios
                   (empresa_id,nombre,vigente_desde,vigente_hasta,estado,cupo_maximo,condiciones,creado_en,actualizado_en)
                   VALUES(?, 'Annual','2030-01-01','2030-02-01','vigente',10,'',?,?)""",
                (company_id, stamp, stamp),
            ).lastrowid
            driver_id = conn.execute(
                "INSERT INTO conductores(cliente_usuario_id,nombre,estado,creado_en) VALUES(?, 'Driver','activo',?)",
                (self.client_user, stamp),
            ).lastrowid
            vehicle_id = conn.execute(
                "INSERT INTO vehiculos(cliente_usuario_id,patente,estado,creado_en) VALUES(?, 'AB123CD','activo',?)",
                (self.client_user, stamp),
            ).lastrowid
            authorization_id = conn.execute(
                """INSERT INTO autorizaciones_empresa
                   (convenio_id,conductor_id,vehiculo_id,estado,registrado_por,valido_desde,creado_en,actualizado_en)
                   VALUES(?,?,?,'active',?,'2030-01-01',?,?)""",
                (agreement_id, driver_id, vehicle_id, self.admin_user, stamp, stamp),
            ).lastrowid
            request_id = conn.execute(
                """INSERT INTO solicitudes_reserva
                   (cliente_usuario_id,convenio_id,conductor_id,vehiculo_id,autorizacion_id,inicio,termino,estado,monto,tarifa_bloque,creada_en,actualizada_en)
                   VALUES(?,?,?,?,?,? ,?,'confirmed',2000,'{}',?,?)""",
                (self.client_user, agreement_id, driver_id, vehicle_id, authorization_id,
                 self.start.isoformat(timespec='seconds'), self.end.isoformat(timespec='seconds'), stamp, stamp),
            ).lastrowid
            reservation_id = conn.execute(
                """INSERT INTO reservas(cliente,estacionamiento_id,inicio,termino,estado,monto,solicitud_id)
                   VALUES('Acme','E1',?,?,'vigente',2000,?)""",
                (self.start.isoformat(timespec='seconds'), self.end.isoformat(timespec='seconds'), request_id),
            ).lastrowid
            conn.execute(
                """INSERT INTO asignaciones_reserva
                   (reserva_id,estacionamiento_id,inicio,termino,asignado_en,actor_usuario_id,motivo)
                   VALUES(?,'E1',?,?,?,?,'asignación inicial')""",
                (reservation_id, self.start.isoformat(timespec='seconds'), self.end.isoformat(timespec='seconds'), stamp, self.admin_user),
            )
            if with_access:
                conn.execute(
                    """INSERT INTO validaciones_acceso
                       (reserva_id,conductor_id,vehiculo_id,patente_presentada,resultado,actor_usuario_id,admin_user_id,registrado_en,motivo)
                       VALUES(?,?,?,'AB123CD','allowed',?,?, '2030-01-02T09:10:00','entrada')""",
                    (reservation_id, driver_id, vehicle_id, self.admin_user, self.admin_user),
                )
        self.reservation_id = reservation_id
        self.request_id = request_id
        return owner_id

    def test_cancelacion_corporativa_cobra_bloques_de_uso_registrado(self):
        now = datetime(2030, 1, 2, 9, 25)
        result = cambiar_disponibilidad(
            self.owner_id, 'E1', datetime(2030, 1, 2, 9, 30), self.end,
            'bloquear', path=self.db, ahora=now,
        )
        self.assertEqual(result['reembolso_total'], 1000)
        with conexion(self.db) as conn:
            reservation = conn.execute('SELECT estado FROM reservas WHERE id=?', (self.reservation_id,)).fetchone()
            request = conn.execute('SELECT estado FROM solicitudes_reserva WHERE id=?', (self.request_id,)).fetchone()
            refund = conn.execute('SELECT monto FROM reembolsos WHERE reserva_id=?', (self.reservation_id,)).fetchone()
            event = conn.execute(
                "SELECT payload FROM eventos_operacion WHERE entity_type='reserva' AND entity_id=? ORDER BY id DESC",
                (str(self.reservation_id),),
            ).fetchone()
        self.assertEqual(reservation['estado'], 'cancelada')
        self.assertEqual(request['estado'], 'cancelled')
        self.assertEqual(refund['monto'], 1000)
        self.assertEqual(json.loads(event['payload'])['monto_cobrado'], 1000)

    def test_sin_ingreso_registrado_no_cobra_y_devuelve_todo_monto_no_usado(self):
        self.setUp_no_access()
        result = cambiar_disponibilidad(
            self.owner_id, 'E1', datetime(2030, 1, 2, 9, 30), self.end,
            'bloquear', path=self.db, ahora=datetime(2030, 1, 2, 9, 25),
        )
        self.assertEqual(result['reembolso_total'], 2000)
        with conexion(self.db) as conn:
            refund = conn.execute('SELECT monto FROM reembolsos WHERE reserva_id=?', (self.reservation_id,)).fetchone()
        self.assertEqual(refund['monto'], 2000)

    def test_reasignacion_corporativa_solo_usa_participacion_activa_y_conserva_traza(self):
        with conexion(self.db, escritura=True) as conn:
            conn.execute("UPDATE participacion_corporativa SET estado='activa' WHERE estacionamiento_id='E2'")
        result = cambiar_disponibilidad(
            self.owner_id, 'E1', self.start, self.end, 'bloquear', path=self.db, ahora=self.now,
        )
        self.assertEqual(result['reubicadas'], [{'reserva_id': self.reservation_id, 'destino': 'E2'}])
        with conexion(self.db) as conn:
            reservation = conn.execute('SELECT estacionamiento_id FROM reservas WHERE id=?', (self.reservation_id,)).fetchone()
            assignments = conn.execute(
                "SELECT estacionamiento_id,fin_reasignacion FROM asignaciones_reserva WHERE reserva_id=? ORDER BY id",
                (self.reservation_id,),
            ).fetchall()
        self.assertEqual(reservation['estacionamiento_id'], 'E2')
        self.assertEqual(assignments[0]['estacionamiento_id'], 'E1')
        self.assertIsNotNone(assignments[0]['fin_reasignacion'])
        self.assertEqual(assignments[1]['estacionamiento_id'], 'E2')
        self.assertIsNone(assignments[1]['fin_reasignacion'])

    def setUp_no_access(self):
        with conexion(self.db, escritura=True) as conn:
            conn.execute('DELETE FROM validaciones_acceso WHERE reserva_id=?', (self.reservation_id,))


if __name__ == '__main__':
    unittest.main()
