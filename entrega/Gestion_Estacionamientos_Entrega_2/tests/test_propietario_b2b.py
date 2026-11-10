import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from src.database import conexion, inicializar
from src.usuarios import crear_usuario


class ParticipacionCorporativaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'participacion.sqlite3'
        inicializar(self.db)
        self.owner_user = crear_usuario('Owner One', 'owner.one', 'Contrasena prueba 123', path=self.db)
        self.other_owner_user = crear_usuario('Owner Two', 'owner.two', 'Contrasena prueba 123', path=self.db)
        self.client_user = crear_usuario('Client', 'client.one', 'Contrasena prueba 123', rol='cliente', path=self.db)
        self.admin_user = crear_usuario('Admin', 'admin.one', 'Contrasena prueba 123', rol='administrador', path=self.db)
        self.now = datetime(2030, 1, 1, 8)
        self.stamp = self.now.isoformat(timespec='seconds')
        self.start = datetime(2030, 1, 2, 9)
        with conexion(self.db, escritura=True) as conn:
            self.owner_id = conn.execute('SELECT id FROM propietarios WHERE usuario_id=?', (self.owner_user,)).fetchone()[0]
            other_owner_id = conn.execute('SELECT id FROM propietarios WHERE usuario_id=?', (self.other_owner_user,)).fetchone()[0]
            conn.executemany(
                "INSERT INTO estacionamientos(identificador,propietario_id,ubicacion,tipo,creado_en) VALUES(?,?,'Nivel 1','Estándar',?)",
                [('E1', self.owner_id, self.stamp), ('E2', other_owner_id, self.stamp), ('E3', self.owner_id, self.stamp)],
            )
            conn.executemany(
                "INSERT INTO disponibilidad(estacionamiento_id,inicio,disponible) VALUES('E1',?,?)",
                [
                    ('2030-01-01T07:30:00', 1),
                    ('2030-01-02T09:00:00', 1),
                    ('2030-01-02T09:30:00', 1),
                    ('2030-01-02T10:00:00', 0),
                ],
            )
            conn.execute(
                """INSERT INTO reservas(cliente,estacionamiento_id,inicio,termino,estado,monto)
                   VALUES('legacy','E1','2030-01-02T10:00:00','2030-01-02T10:30:00','vigente',0)"""
            )

    def test_activation_and_opt_out_record_future_offer_without_mutating_reservations(self):
        from src.propietario_b2b import configurar_participacion_corporativa
        enabled = configurar_participacion_corporativa(
            self.owner_user, 'E1', 'activa', 'Laborables', path=self.db,
            ahora=self.now, idempotency_key='participation-on',
        )
        self.assertEqual(enabled['estado'], 'activa')
        with conexion(self.db) as conn:
            rows = [tuple(row) for row in conn.execute(
                'SELECT inicio,termino,ofrecido FROM eventos_oferta ORDER BY id'
            )]
        self.assertEqual(rows, [
            ('2030-01-02T09:00:00', '2030-01-02T09:30:00', 1),
            ('2030-01-02T09:30:00', '2030-01-02T10:00:00', 1),
        ])

        disabled = configurar_participacion_corporativa(
            self.owner_user, 'E1', 'inactiva', 'Pausa', path=self.db,
            ahora=self.now + timedelta(minutes=1), idempotency_key='participation-off',
        )
        self.assertEqual(disabled['estado'], 'inactiva')
        with conexion(self.db) as conn:
            rows = [tuple(row) for row in conn.execute(
                'SELECT inicio,termino,ofrecido FROM eventos_oferta ORDER BY id'
            )]
            availability = [tuple(row) for row in conn.execute(
                'SELECT inicio,disponible FROM disponibilidad WHERE estacionamiento_id=\'E1\' ORDER BY inicio'
            )]
            booking = conn.execute('SELECT estado,estacionamiento_id FROM reservas').fetchone()
        self.assertEqual([row[2] for row in rows], [1, 1, 0, 0])
        self.assertEqual(availability, [
            ('2030-01-01T07:30:00', 1),
            ('2030-01-02T09:00:00', 1),
            ('2030-01-02T09:30:00', 1),
            ('2030-01-02T10:00:00', 0),
        ])
        self.assertEqual(tuple(booking), ('vigente', 'E1'))

    def test_idempotent_replay_does_not_duplicate_events_and_payload_conflict_rejects(self):
        from src.propietario_b2b import ErrorParticipacion, configurar_participacion_corporativa
        first = configurar_participacion_corporativa(
            self.owner_user, 'E1', 'activa', 'Mañanas', path=self.db,
            ahora=self.now, idempotency_key='same-key',
        )
        replay = configurar_participacion_corporativa(
            self.owner_user, 'E1', 'activa', 'Mañanas', path=self.db,
            ahora=self.now, idempotency_key='same-key',
        )
        self.assertEqual(replay, first)
        with self.assertRaises(ErrorParticipacion):
            configurar_participacion_corporativa(
                self.owner_user, 'E1', 'inactiva', 'Mañanas', path=self.db,
                ahora=self.now, idempotency_key='same-key',
            )
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM eventos_oferta').fetchone()[0], 2)
            self.assertEqual(conn.execute('SELECT count(*) FROM eventos_operacion').fetchone()[0], 1)
            self.assertEqual(conn.execute('SELECT count(*) FROM idempotencia_operacion').fetchone()[0], 1)

    def test_same_participation_value_with_new_key_does_not_create_a_false_transition(self):
        from src.propietario_b2b import configurar_participacion_corporativa
        first = configurar_participacion_corporativa(
            self.owner_user, 'E1', 'activa', 'Mañanas', path=self.db,
            ahora=self.now, idempotency_key='same-value-first',
        )
        second = configurar_participacion_corporativa(
            self.owner_user, 'E1', 'activa', 'Mañanas', path=self.db,
            ahora=self.now + timedelta(days=1), idempotency_key='same-value-second',
        )
        self.assertEqual(second['actualizado_en'], first['actualizado_en'])
        with conexion(self.db) as conn:
            row = conn.execute(
                "SELECT actualizado_en FROM participacion_corporativa WHERE estacionamiento_id='E1'"
            ).fetchone()
            self.assertEqual(row['actualizado_en'], first['actualizado_en'])
            self.assertEqual(conn.execute('SELECT count(*) FROM eventos_oferta').fetchone()[0], 2)
            self.assertEqual(conn.execute('SELECT count(*) FROM eventos_operacion').fetchone()[0], 1)
            self.assertEqual(conn.execute('SELECT count(*) FROM idempotencia_operacion').fetchone()[0], 2)

    def test_actor_role_and_space_ownership_are_enforced(self):
        from src.propietario_b2b import ErrorParticipacion, configurar_participacion_corporativa
        for actor, space in ((self.client_user, 'E1'), (self.admin_user, 'E1'), (self.owner_user, 'E2')):
            with self.assertRaises(ErrorParticipacion):
                configurar_participacion_corporativa(
                    actor, space, 'activa', path=self.db, ahora=self.now,
                    idempotency_key=f'{actor}-{space}',
                )
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM participacion_corporativa').fetchone()[0], 0)
            self.assertEqual(conn.execute('SELECT count(*) FROM eventos_oferta').fetchone()[0], 0)
            self.assertEqual(conn.execute('SELECT count(*) FROM idempotencia_operacion').fetchone()[0], 0)

    def test_space_without_future_available_blocks_can_opt_in(self):
        from src.propietario_b2b import configurar_participacion_corporativa
        result = configurar_participacion_corporativa(
            self.owner_user, 'E3', 'activa', path=self.db,
            ahora=self.now, idempotency_key='empty-offer',
        )
        self.assertEqual(result['estado'], 'activa')
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM eventos_oferta').fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT estado FROM participacion_corporativa WHERE estacionamiento_id='E3'").fetchone()[0], 'activa')

    def test_event_failure_rolls_back_participation_audit_and_idempotency(self):
        from src.propietario_b2b import configurar_participacion_corporativa
        with conexion(self.db, escritura=True) as conn:
            conn.execute(
                """CREATE TRIGGER reject_offer BEFORE INSERT ON eventos_oferta
                   BEGIN SELECT RAISE(ABORT, 'injected failure'); END"""
            )
        with self.assertRaises(sqlite3.IntegrityError):
            configurar_participacion_corporativa(
                self.owner_user, 'E1', 'activa', path=self.db,
                ahora=self.now, idempotency_key='rollback',
            )
        with conexion(self.db) as conn:
            self.assertIsNone(conn.execute("SELECT 1 FROM participacion_corporativa WHERE estacionamiento_id='E1'").fetchone())
            self.assertEqual(conn.execute('SELECT count(*) FROM eventos_oferta').fetchone()[0], 0)
            self.assertEqual(conn.execute('SELECT count(*) FROM eventos_operacion').fetchone()[0], 0)
            self.assertEqual(conn.execute('SELECT count(*) FROM idempotencia_operacion').fetchone()[0], 0)

    def test_participation_and_offer_history_survive_reopening(self):
        from src.propietario_b2b import configurar_participacion_corporativa, listar_participacion_corporativa
        configurar_participacion_corporativa(
            self.owner_user, 'E1', 'activa', 'Turno AM', path=self.db,
            ahora=self.now, idempotency_key='persist-participation',
        )
        inicializar(self.db)
        rows = listar_participacion_corporativa(self.owner_user, path=self.db)
        self.assertEqual(rows[0]['estacionamiento_id'], 'E1')
        self.assertEqual(rows[0]['estado'], 'activa')
        self.assertEqual(rows[0]['condiciones'], 'Turno AM')
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM eventos_oferta').fetchone()[0], 2)
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(), [])


if __name__ == '__main__':
    unittest.main()
