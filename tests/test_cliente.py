import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from src.database import conexion, inicializar
from src.usuarios import crear_usuario


class ClienteB2BTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'cliente.sqlite3'
        inicializar(self.db)
        self.client_id = crear_usuario('Client', 'client.one', 'Contrasena prueba 123', rol='cliente', path=self.db)
        self.admin_id = crear_usuario('Admin', 'admin.one', 'Contrasena prueba 123', rol='administrador', path=self.db)
        self.owner_id = crear_usuario('Owner', 'owner.one', 'Contrasena prueba 123', path=self.db)
        self.now = '2030-01-01T08:00:00'
        with conexion(self.db, escritura=True) as conn:
            company = conn.execute("INSERT INTO empresas(nombre,estado) VALUES('Acme','activa')").lastrowid
            conn.execute(
                """INSERT INTO convenios
                   (empresa_id,nombre,vigente_desde,vigente_hasta,estado,cupo_maximo,condiciones,creado_en,actualizado_en)
                   VALUES(?, 'Plan','2030-01-01T00:00:00','2030-02-01T00:00:00','vigente',40,'',?,?)""",
                (company, self.now, self.now),
            )
            self.convenio_id = conn.execute('SELECT max(id) FROM convenios').fetchone()[0]
            self.other_client_id = conn.execute(
                "INSERT INTO usuarios(nombre,nombre_usuario,password_hash,rol) VALUES('Other','other.client','x','cliente')"
            ).lastrowid
        self.driver_id = self._registrar_conductor()
        self.vehicle_id = self._registrar_vehiculo()
        self.authorization_id = self._solicitar_autorizacion()

    def _registrar_conductor(self):
        from src.cliente import registrar_conductor
        return registrar_conductor(
            self.client_id, 'Ana Conduce', path=self.db, ahora=self.now,
            idempotency_key='driver-001',
        )['id']

    def _registrar_vehiculo(self):
        from src.cliente import registrar_vehiculo
        return registrar_vehiculo(
            self.client_id, ' ab 123 cd ', path=self.db, ahora=self.now,
            idempotency_key='vehicle-001',
        )['id']

    def _solicitar_autorizacion(self):
        from src.cliente import solicitar_autorizacion_empresa
        return solicitar_autorizacion_empresa(
            self.client_id, self.convenio_id, self.driver_id, self.vehicle_id,
            path=self.db, ahora=self.now, idempotency_key='auth-001',
        )['id']

    def _crear_solicitud_aprobada(self, *, inicio='2030-01-02T10:00:00', termino='2030-01-02T12:00:00'):
        from src.cliente import solicitar_reserva
        with conexion(self.db, escritura=True) as conn:
            conn.execute(
                """UPDATE autorizaciones_empresa
                   SET estado='active', referencia_externa='ACME-OK', registrado_por=?,
                       valido_desde='2030-01-01T00:00:00', valido_hasta='2030-02-01T00:00:00'
                   WHERE id=?""",
                (self.admin_id, self.authorization_id),
            )
        request = solicitar_reserva(
            self.client_id, self.convenio_id, self.driver_id, self.vehicle_id,
            inicio, termino, path=self.db, ahora=self.now, idempotency_key='booking-001',
        )
        return request

    def _confirmar_para_cancelacion(self, request):
        with conexion(self.db, escritura=True) as conn:
            owner = conn.execute('SELECT id FROM propietarios WHERE usuario_id=?', (self.owner_id,)).fetchone()['id']
            conn.execute("INSERT INTO estacionamientos VALUES('E1',?,'Nivel 1','Estándar',?)", (owner, self.now))
            conn.execute(
                "INSERT INTO disponibilidad(estacionamiento_id,inicio,disponible) VALUES('E1','2030-01-02T10:00:00',1)"
            )
            conn.execute(
                "INSERT INTO disponibilidad(estacionamiento_id,inicio,disponible) VALUES('E1','2030-01-02T10:30:00',1)"
            )
            reservation_id = conn.execute(
                """INSERT INTO reservas(cliente,estacionamiento_id,inicio,termino,estado,monto,solicitud_id)
                   VALUES('Acme','E1',?,?,'vigente',?,?)""",
                (request['inicio'], request['termino'], request['monto'], request['id']),
            ).lastrowid
            conn.execute("UPDATE solicitudes_reserva SET estado='confirmed' WHERE id=?", (request['id'],))
            conn.execute(
                """INSERT INTO asignaciones_reserva
                   (reserva_id,estacionamiento_id,inicio,termino,asignado_en,actor_usuario_id,motivo)
                   VALUES(?,'E1',?,?,?,?,'test')""",
                (reservation_id, request['inicio'], request['termino'], self.now, self.admin_id),
            )
        return reservation_id

    def test_auth_request_is_pending_and_is_idempotent(self):
        from src.cliente import solicitar_autorizacion_empresa
        replay = solicitar_autorizacion_empresa(
            self.client_id, self.convenio_id, self.driver_id, self.vehicle_id,
            path=self.db, ahora=self.now, idempotency_key='auth-001',
        )
        self.assertEqual(replay['id'], self.authorization_id)
        self.assertEqual(replay['estado'], 'pending')
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM autorizaciones_empresa').fetchone()[0], 1)
            self.assertEqual(conn.execute(
            "SELECT count(*) FROM eventos_operacion WHERE evento='autorizacion_solicitada'"
        ).fetchone()[0], 1)

    def test_lists_are_account_scoped_and_vehicle_plate_is_normalized(self):
        from src.cliente import ErrorCliente, listar_conductores, listar_vehiculos, registrar_vehiculo
        self.assertEqual([row['id'] for row in listar_conductores(self.client_id, path=self.db)], [self.driver_id])
        self.assertEqual(listar_conductores(self.other_client_id, path=self.db), [])
        self.assertEqual(listar_vehiculos(self.client_id, path=self.db)[0]['patente'], 'AB123CD')
        with self.assertRaises(ErrorCliente):
            registrar_vehiculo(
                self.client_id, 'AB123CD', path=self.db, ahora=self.now,
                idempotency_key='duplicate-plate',
            )

    def test_client_can_update_only_its_driver_and_idempotently_deactivate(self):
        from src.cliente import ErrorCliente, actualizar_conductor, listar_conductores
        with conexion(self.db, escritura=True) as conn:
            foreign_driver = conn.execute(
                "INSERT INTO conductores(cliente_usuario_id,nombre,estado,creado_en) VALUES(?, 'Other Driver','activo',?)",
                (self.other_client_id, self.now),
            ).lastrowid
        result = actualizar_conductor(
            self.client_id, self.driver_id, nombre='Ana Actualizada', estado='inactivo',
            path=self.db, ahora=self.now, idempotency_key='driver-update',
        )
        self.assertEqual(result['nombre'], 'Ana Actualizada')
        self.assertEqual(result['estado'], 'inactivo')
        replay = actualizar_conductor(
            self.client_id, self.driver_id, nombre='Ana Actualizada', estado='inactivo',
            path=self.db, ahora=self.now, idempotency_key='driver-update',
        )
        self.assertEqual(replay, result)
        with self.assertRaises(ErrorCliente):
            actualizar_conductor(
                self.client_id, foreign_driver, estado='inactivo', path=self.db,
                ahora=self.now, idempotency_key='foreign-driver-update',
            )
        with self.assertRaises(ErrorCliente):
            actualizar_conductor(
                self.client_id, self.driver_id, estado='activo', path=self.db,
                ahora=self.now, idempotency_key='driver-update',
            )
        self.assertEqual(listar_conductores(self.client_id, path=self.db)[0]['estado'], 'inactivo')

    def test_vehicle_plate_update_is_scoped_and_blocked_when_authorized(self):
        from src.cliente import ErrorCliente, actualizar_vehiculo, registrar_vehiculo
        with self.assertRaises(ErrorCliente):
            actualizar_vehiculo(
                self.client_id, self.vehicle_id, patente='NEW123', path=self.db,
                ahora=self.now, idempotency_key='authorized-plate-change',
            )
        new_vehicle = registrar_vehiculo(
            self.client_id, 'ZZ 111 ZZ', path=self.db, ahora=self.now,
            idempotency_key='vehicle-extra',
        )
        changed = actualizar_vehiculo(
            self.client_id, new_vehicle['id'], patente='ZZ 222 ZZ', estado='inactivo',
            path=self.db, ahora=self.now, idempotency_key='vehicle-update',
        )
        self.assertEqual(changed['patente'], 'ZZ222ZZ')
        self.assertEqual(changed['estado'], 'inactivo')
        with self.assertRaises(ErrorCliente):
            actualizar_vehiculo(
                self.other_client_id, new_vehicle['id'], estado='activo', path=self.db,
                ahora=self.now, idempotency_key='foreign-vehicle-update',
            )
        with self.assertRaises(ErrorCliente):
            actualizar_vehiculo(
                self.client_id, new_vehicle['id'], patente='AB123CD', path=self.db,
                ahora=self.now, idempotency_key='duplicate-plate-update',
            )

    def test_expired_authorization_does_not_permanently_lock_vehicle_plate(self):
        from src.cliente import actualizar_vehiculo
        with conexion(self.db, escritura=True) as conn:
            conn.execute(
                """UPDATE autorizaciones_empresa SET estado='active',referencia_externa='OLD-OK',
                   registrado_por=?,valido_desde='2029-01-01T00:00:00',
                   valido_hasta='2029-12-31T23:59:59' WHERE id=?""",
                (self.admin_id, self.authorization_id),
            )
        result = actualizar_vehiculo(
            self.client_id, self.vehicle_id, patente='AB 999 CD', path=self.db,
            ahora=self.now, idempotency_key='plate-after-expiry',
        )
        self.assertEqual(result['patente'], 'AB999CD')

    def test_omitted_now_uses_naive_local_wall_clock(self):
        from src.cliente import registrar_conductor
        result = registrar_conductor(
            self.client_id, 'Clock Check', path=self.db,
            idempotency_key='clock-check',
        )
        self.assertRegex(result['creado_en'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$')
        fixed = registrar_conductor(
            self.client_id, 'Fixed Clock', path=self.db,
            ahora=datetime(2030, 1, 1, 8, 0, 0, 250000),
            idempotency_key='fixed-clock',
        )
        self.assertEqual(fixed['creado_en'], '2030-01-01T08:00:00')

    def test_client_can_request_not_confirm_booking_without_claiming_space(self):
        from src.cliente import solicitar_reserva
        request = self._crear_solicitud_aprobada()
        self.assertEqual(request['estado'], 'pending_assignment')
        self.assertEqual(request['monto'], 4000)
        self.assertEqual(request['tarifa_bloque']['responsable_comercial'], 'empresa')
        self.assertEqual(request['tarifa_bloque']['estado'], 'provisional_pendiente_verificacion')
        self.assertFalse(request['tarifa_bloque']['monto_es_cobro'])
        self.assertFalse(request['tarifa_bloque']['distribucion_confirmada'])
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM reservas').fetchone()[0], 0)
            snapshot = json.loads(conn.execute(
                'SELECT tarifa_bloque FROM solicitudes_reserva WHERE id=?', (request['id'],),
            ).fetchone()[0])
            self.assertEqual(snapshot['estado'], 'provisional_pendiente_verificacion')
            self.assertFalse(snapshot['monto_es_cobro'])
            self.assertEqual(conn.execute('SELECT count(*) FROM asignaciones_reserva').fetchone()[0], 0)
        replay = solicitar_reserva(
            self.client_id, self.convenio_id, self.driver_id, self.vehicle_id,
            request['inicio'], request['termino'], path=self.db, ahora=self.now,
            idempotency_key='booking-001',
        )
        self.assertEqual(replay['id'], request['id'])

    def test_client_lists_only_current_and_available_company_agreements(self):
        from src.cliente import ErrorCliente, listar_convenios_disponibles
        with conexion(self.db, escritura=True) as conn:
            suspended_company = conn.execute(
                "INSERT INTO empresas(nombre,estado,creado_en) VALUES('Suspended Co','suspendida',?)",
                (self.now,),
            ).lastrowid
            expired_company = conn.execute(
                "INSERT INTO empresas(nombre,estado,creado_en) VALUES('Expired Co','activa',?)",
                (self.now,),
            ).lastrowid
            conn.executemany(
                """INSERT INTO convenios
                   (empresa_id,nombre,vigente_desde,vigente_hasta,estado,cupo_maximo,condiciones,creado_en,actualizado_en)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                [
                    (suspended_company, 'Suspended Plan', '2030-01-01T00:00:00', '2030-02-01T00:00:00', 'vigente', 10, '', self.now, self.now),
                    (expired_company, 'Expired Plan', '2029-01-01T00:00:00', '2029-02-01T00:00:00', 'vigente', 10, '', self.now, self.now),
                ],
            )
        rows = listar_convenios_disponibles(self.client_id, path=self.db, ahora=self.now)
        self.assertEqual([row['nombre'] for row in rows], ['Plan'])
        self.assertEqual(rows[0]['empresa'], 'Acme')
        with self.assertRaises(ErrorCliente):
            listar_convenios_disponibles(self.admin_id, path=self.db, ahora=self.now)

    def test_start_validation_rejects_timezone_fractional_and_foreign_driver(self):
        from src.cliente import ErrorCliente, solicitar_reserva
        with conexion(self.db, escritura=True) as conn:
            conn.execute(
                """UPDATE autorizaciones_empresa SET estado='active', referencia_externa='ACME-OK',
                   registrado_por=?, valido_hasta='2030-02-01T00:00:00' WHERE id=?""",
                (self.admin_id, self.authorization_id),
            )
        invalid = [
            ('2030-01-02T10:00:00+00:00', '2030-01-02T11:00:00+00:00'),
            ('2030-01-02T10:00:00.500000', '2030-01-02T11:00:00'),
        ]
        for start, end in invalid:
            with self.assertRaises(ErrorCliente):
                solicitar_reserva(self.client_id, self.convenio_id, self.driver_id, self.vehicle_id,
                                  start, end, path=self.db, ahora=self.now, idempotency_key='bad-' + start)
        with self.assertRaises(ErrorCliente):
            solicitar_reserva(self.admin_id, self.convenio_id, self.driver_id, self.vehicle_id,
                              '2030-01-02T10:00:00', '2030-01-02T11:00:00',
                              path=self.db, ahora=self.now, idempotency_key='foreign')
        with conexion(self.db, escritura=True) as conn:
            other_driver = conn.execute(
                "INSERT INTO conductores(cliente_usuario_id,nombre,estado,creado_en) VALUES(?, 'Other Driver','activo',?)",
                (self.other_client_id, self.now),
            ).lastrowid
            other_vehicle = conn.execute(
                "INSERT INTO vehiculos(cliente_usuario_id,patente,estado,creado_en) VALUES(?, 'ZZ999ZZ','activo',?)",
                (self.other_client_id, self.now),
            ).lastrowid
        with self.assertRaises(ErrorCliente):
            solicitar_reserva(self.client_id, self.convenio_id, other_driver, other_vehicle,
                              '2030-01-02T10:00:00', '2030-01-02T11:00:00',
                              path=self.db, ahora=self.now, idempotency_key='foreign-identity')
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM solicitudes_reserva').fetchone()[0], 0)

    def test_idempotency_rejects_changed_payload_and_other_actor(self):
        from src.cliente import ErrorCliente, registrar_conductor
        first = registrar_conductor(
            self.client_id, 'Extra', path=self.db, ahora=self.now,
            idempotency_key='same-key',
        )
        replay = registrar_conductor(
            self.client_id, 'Extra', path=self.db, ahora=self.now,
            idempotency_key='same-key',
        )
        self.assertEqual(replay['id'], first['id'])
        with self.assertRaises(ErrorCliente):
            registrar_conductor(
                self.client_id, 'Different', path=self.db, ahora=self.now,
                idempotency_key='same-key',
            )
        with self.assertRaises(ErrorCliente):
            registrar_conductor(
                self.other_client_id, 'Extra', path=self.db, ahora=self.now,
                idempotency_key='same-key',
            )
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM conductores').fetchone()[0], 2)

    def test_cancel_before_start_defers_financial_policy_and_closes_assignment(self):
        from src.cliente import cancelar_reserva
        request = self._crear_solicitud_aprobada()
        reservation_id = self._confirmar_para_cancelacion(request)
        result = cancelar_reserva(
            self.client_id, reservation_id, 'Cambio de agenda', path=self.db,
            ahora='2030-01-02T09:30:00', idempotency_key='cancel-001',
        )
        self.assertIsNone(result['monto_cobrado'])
        self.assertIsNone(result['monto_devuelto'])
        self.assertEqual(result['liquidacion'], 'pendiente_verificacion')
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT estado FROM reservas WHERE id=?', (reservation_id,)).fetchone()[0], 'cancelada')
            self.assertEqual(conn.execute('SELECT monto FROM reservas WHERE id=?', (reservation_id,)).fetchone()[0], 4000)
            self.assertEqual(conn.execute('SELECT estado FROM solicitudes_reserva WHERE id=?', (request['id'],)).fetchone()[0], 'cancelled')
            self.assertEqual(conn.execute('SELECT count(*) FROM reembolsos WHERE reserva_id=?', (reservation_id,)).fetchone()[0], 0)
            self.assertIsNotNone(conn.execute('SELECT fin_reasignacion FROM asignaciones_reserva WHERE reserva_id=?', (reservation_id,)).fetchone()[0])

    def test_release_preserves_financial_policy_pending_source_verification(self):
        from src.cliente import liberar_reserva
        request = self._crear_solicitud_aprobada()
        reservation_id = self._confirmar_para_cancelacion(request)
        with conexion(self.db, escritura=True) as conn:
            conn.execute(
                """INSERT INTO validaciones_acceso
                   (reserva_id,conductor_id,vehiculo_id,patente_presentada,resultado,actor_usuario_id,admin_user_id,registrado_en,motivo)
                   VALUES(?,?,?,'AB123CD','allowed',?,?, '2030-01-02T10:15:00','entrada validada')""",
                (reservation_id, self.driver_id, self.vehicle_id, self.admin_id, self.admin_id),
            )
        result = liberar_reserva(
            self.client_id, reservation_id, 'Salida anticipada', path=self.db,
            ahora='2030-01-02T10:45:00', idempotency_key='release-001',
        )
        self.assertIsNone(result['monto_cobrado'])
        self.assertIsNone(result['monto_devuelto'])
        self.assertEqual(result['liquidacion'], 'pendiente_verificacion')
        replay = liberar_reserva(
            self.client_id, reservation_id, 'Salida anticipada', path=self.db,
            ahora='2030-01-02T10:45:00', idempotency_key='release-001',
        )
        self.assertIsNone(replay['monto_devuelto'])
        self.assertEqual(replay['liquidacion'], 'pendiente_verificacion')
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT monto FROM reservas WHERE id=?', (reservation_id,)).fetchone()[0], 4000)
            self.assertEqual(conn.execute('SELECT count(*) FROM reembolsos WHERE reserva_id=?', (reservation_id,)).fetchone()[0], 0)
            event = conn.execute(
                "SELECT payload FROM eventos_operacion WHERE entity_id=? AND evento='reserva_liberada'",
                (str(reservation_id),),
            ).fetchone()
            self.assertEqual(json.loads(event['payload'])['liquidacion'], 'pendiente_verificacion')
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_release_without_admission_does_not_assume_a_financial_rule(self):
        from src.cliente import liberar_reserva
        request = self._crear_solicitud_aprobada()
        reservation_id = self._confirmar_para_cancelacion(request)
        result = liberar_reserva(
            self.client_id, reservation_id, 'No hubo ingreso', path=self.db,
            ahora='2030-01-02T10:15:00', idempotency_key='release-no-admission',
        )
        self.assertIsNone(result['monto_cobrado'])
        self.assertIsNone(result['monto_devuelto'])
        self.assertEqual(result['liquidacion'], 'pendiente_verificacion')


if __name__ == '__main__':
    unittest.main()
