import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from src.database import conexion, inicializar
from src.propietario import ValidacionError, registrar_estacionamiento
from src.usuarios import crear_usuario


class DisponibilidadAutenticadaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'owner.sqlite3'
        inicializar(self.db)
        self.owner_user = crear_usuario('Propietaria', 'owner.one', 'Contrasena de prueba 123', path=self.db)
        self.other_user = crear_usuario('Otro', 'owner.two', 'Contrasena de prueba 123', path=self.db)
        self.client_user = crear_usuario('Cliente', 'client.one', 'Contrasena de prueba 123', rol='cliente', path=self.db)
        with conexion(self.db, escritura=True) as conn:
            self.owner_id = conn.execute('SELECT id FROM propietarios WHERE usuario_id=?', (self.owner_user,)).fetchone()[0]
            other_owner_id = conn.execute('SELECT id FROM propietarios WHERE usuario_id=?', (self.other_user,)).fetchone()[0]
            conn.execute("INSERT INTO estacionamientos VALUES('E1',?,'Nivel 1','Estándar','2030-01-01')", (self.owner_id,))
            conn.execute("INSERT INTO estacionamientos VALUES('E2',?,'Nivel 2','Estándar','2030-01-01')", (other_owner_id,))
            conn.execute(
                """INSERT INTO participacion_corporativa
                   (estacionamiento_id,estado,condiciones,creado_en,actualizado_en,actor_usuario_id)
                   VALUES('E1','activa','','2030-01-01','2030-01-01',?)""",
                (self.owner_user,),
            )
        self.now = datetime(2030, 1, 1, 8)
        self.start = datetime(2030, 1, 2, 9)

    def test_actor_derivado_idempotencia_y_reintento_sin_eventos_duplicados(self):
        from src.propietario import cambiar_disponibilidad_autenticada

        first = cambiar_disponibilidad_autenticada(
            self.owner_user, 'E1', self.start, self.start + timedelta(hours=1), 'liberar',
            path=self.db, ahora=self.now, idempotency_key='release-001',
        )
        second = cambiar_disponibilidad_autenticada(
            self.owner_user, 'E1', self.start, self.start + timedelta(hours=1), 'liberar',
            path=self.db, ahora=self.now, idempotency_key='release-001',
        )
        self.assertEqual(first, second)
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM historial WHERE accion='liberar'").fetchone()[0], 1)
            self.assertEqual(conn.execute('SELECT count(*) FROM eventos_oferta').fetchone()[0], 2)
            self.assertEqual(conn.execute('SELECT count(*) FROM idempotencia_operacion').fetchone()[0], 1)

    def test_rol_propiedad_y_clave_reutilizada_se_validan_antes_de_mutar(self):
        from src.propietario import cambiar_disponibilidad_autenticada

        with self.assertRaises(ValidacionError):
            cambiar_disponibilidad_autenticada(
                self.client_user, 'E1', self.start, self.start + timedelta(minutes=30), 'liberar',
                path=self.db, ahora=self.now, idempotency_key='client-attempt',
            )
        with self.assertRaises(ValidacionError):
            cambiar_disponibilidad_autenticada(
                self.owner_user, 'E2', self.start, self.start + timedelta(minutes=30), 'liberar',
                path=self.db, ahora=self.now, idempotency_key='foreign-space',
            )
        cambiar_disponibilidad_autenticada(
            self.owner_user, 'E1', self.start, self.start + timedelta(minutes=30), 'liberar',
            path=self.db, ahora=self.now, idempotency_key='same-key',
        )
        with self.assertRaises(ValidacionError):
            cambiar_disponibilidad_autenticada(
                self.owner_user, 'E1', self.start, self.start + timedelta(hours=1), 'liberar',
                path=self.db, ahora=self.now, idempotency_key='same-key',
            )
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM disponibilidad').fetchone()[0], 1)
            self.assertEqual(conn.execute('SELECT count(*) FROM idempotencia_operacion').fetchone()[0], 1)


if __name__ == '__main__':
    unittest.main()
