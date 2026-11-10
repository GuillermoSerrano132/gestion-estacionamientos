import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from src.database import conexion, inicializar


class EquidadTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'equidad.sqlite3'
        inicializar(self.path)
        with conexion(self.path, escritura=True) as conn:
            conn.execute("INSERT INTO usuarios(id,nombre,nombre_usuario,password_hash,rol) VALUES(1,'Admin','admin','x','administrador')")
            conn.execute("INSERT INTO usuarios(id,nombre,nombre_usuario,password_hash,rol) VALUES(2,'Cliente','client','x','cliente')")
            conn.executemany('INSERT INTO propietarios(id,nombre) VALUES(?,?)', [(10, 'A'), (15, 'D'), (20, 'B'), (30, 'C')])
            conn.executemany(
                "INSERT INTO estacionamientos(identificador,propietario_id,ubicacion,tipo,creado_en) VALUES(?,?,'X','Estándar','2024-01-01T00:00:00')",
                [('A1', 10), ('A2', 10), ('B1', 20), ('C1', 30), ('D1', 15)],
            )
            conn.execute("INSERT INTO empresas(id,nombre,estado) VALUES(1,'Acme','activa')")
            conn.execute(
                """INSERT INTO convenios(id,empresa_id,nombre,vigente_desde,vigente_hasta,estado,cupo_maximo,condiciones,creado_en,actualizado_en)
                   VALUES(1,1,'Plan','2024-01-01T00:00:00','2035-01-01T00:00:00','vigente',100,'','2024-01-01T00:00:00','2024-01-01T00:00:00')"""
            )
            conn.execute("INSERT INTO conductores(id,cliente_usuario_id,nombre,estado,creado_en) VALUES(1,2,'Ana','activo','2024-01-01T00:00:00')")
            conn.execute("INSERT INTO vehiculos(id,cliente_usuario_id,patente,estado,creado_en) VALUES(1,2,'AA123AA','activo','2024-01-01T00:00:00')")
            conn.execute(
                """INSERT INTO autorizaciones_empresa(id,convenio_id,conductor_id,vehiculo_id,estado,registrado_por,valido_desde,creado_en,actualizado_en)
                   VALUES(1,1,1,1,'active',1,'2024-01-01T00:00:00','2024-01-01T00:00:00','2024-01-01T00:00:00')"""
            )
            conn.execute(
                """UPDATE schema_migrations SET applied_at='2024-12-01T00:00:00' WHERE version=1"""
            )

    def _offer(self, conn, station, start, end, offered, recorded, event_id):
        conn.execute(
            """INSERT INTO eventos_oferta(id,estacionamiento_id,inicio,termino,ofrecido,registrado_en,actor_usuario_id,origen_operacion)
               VALUES(?,?,?,?,?,?,1,'test')""",
            (event_id, station, start, end, offered, recorded),
        )

    def _booking(self, conn, reservation_id, station, start, end, assigned_at,
                 *, finish=None, state='vigente'):
        conn.execute(
            """INSERT INTO solicitudes_reserva
               (id,cliente_usuario_id,convenio_id,conductor_id,vehiculo_id,autorizacion_id,
                inicio,termino,estado,monto,tarifa_bloque,creada_en,actualizada_en)
               VALUES(?,2,1,1,1,1,?,?,'confirmed',1000,'{}','2024-01-01T00:00:00','2024-01-01T00:00:00')""",
            (reservation_id, start, end),
        )
        conn.execute(
            """INSERT INTO reservas(id,cliente,estacionamiento_id,inicio,termino,estado,monto,solicitud_id)
               VALUES(?,'Acme',?,?,?, ?,1000,?)""",
            (reservation_id, station, start, end, state, reservation_id),
        )
        conn.execute(
            """INSERT INTO asignaciones_reserva
               (reserva_id,estacionamiento_id,inicio,termino,asignado_en,fin_reasignacion,actor_usuario_id)
               VALUES(?,?,?,?,?,?,1)""",
            (reservation_id, station, start, end, assigned_at, finish),
        )

    def _rank(self, now, candidates=None):
        from src.equidad import ordenar_candidatos
        if candidates is None:
            candidates = [
                {'estacionamiento_id': 'A1', 'propietario_id': 10, 'meta': ['preservar']},
                {'estacionamiento_id': 'B1', 'propietario_id': 20},
            ]
        with conexion(self.path) as conn:
            return ordenar_candidatos(conn, candidates, now)

    def test_owner_offer_union_and_reassignment_segments_determine_ratio(self):
        now = datetime(2025, 2, 1, 12)
        cutoff = now - timedelta(days=30)
        start = cutoff.isoformat(timespec='seconds')
        end = now.isoformat(timespec='seconds')
        at = (now - timedelta(hours=2)).isoformat(timespec='seconds')
        middle = (now - timedelta(hours=1, minutes=30)).isoformat(timespec='seconds')
        finish = (now - timedelta(hours=1)).isoformat(timespec='seconds')
        with conexion(self.path, escritura=True) as conn:
            # Overlapping offers in A1 and A2 count once for owner 10.
            self._offer(conn, 'A1', start, end, 1, start, 1)
            self._offer(conn, 'A2', start, end, 1, start, 2)
            self._offer(conn, 'B1', start, end, 1, start, 3)
            # One reservation is assigned to A, then reassigned to B; each owns 30 minutes.
            self._booking(conn, 1, 'A1', at, finish, at, finish=middle)
            conn.execute(
                """INSERT INTO asignaciones_reserva
                   (reserva_id,estacionamiento_id,inicio,termino,asignado_en,actor_usuario_id)
                   VALUES(1,'B1',?,?,?,1)""",
                (at, finish, middle),
            )
            # A has another 30 corporate minutes, so B's owner-level ratio is lower.
            extra_start = (now - timedelta(days=1)).isoformat(timespec='seconds')
            extra_end = (now - timedelta(days=1) + timedelta(minutes=30)).isoformat(timespec='seconds')
            self._booking(conn, 3, 'A2', extra_start, extra_end, extra_start)
            # A canceled booking must contribute no minutes.
            cancelled_start = (now - timedelta(days=2)).isoformat(timespec='seconds')
            cancelled_end = (now - timedelta(days=2) + timedelta(minutes=60)).isoformat(timespec='seconds')
            self._booking(conn, 2, 'A2', cancelled_start, cancelled_end, cancelled_start, state='cancelada')
        original = [
            {'estacionamiento_id': 'A2', 'propietario_id': 10, 'meta': ['preservar']},
            {'estacionamiento_id': 'B1', 'propietario_id': 20},
        ]
        result = self._rank(now, original)
        self.assertEqual([row['propietario_id'] for row in result], [20, 10])
        self.assertIs(result[0], original[1])
        self.assertIs(result[1], original[0])
        self.assertEqual(original[0]['meta'], ['preservar'])

    def test_insufficient_history_uses_observed_minutes_then_oldest_assignment(self):
        now = datetime(2025, 2, 1, 12)
        cutoff = now - timedelta(days=30)
        with conexion(self.path, escritura=True) as conn:
            conn.execute("UPDATE schema_migrations SET applied_at=? WHERE version=1", ((now - timedelta(days=10)).isoformat(timespec='seconds'),))
            # No offer events: all owners are insufficient. C has no assignment,
            # A and B tie on minutes, so A's older assignment wins.
            for ident, station, owner, days_ago in (
                (1, 'A1', 10, 5),
                (2, 'B1', 20, 3),
            ):
                start = (now - timedelta(days=days_ago)).isoformat(timespec='seconds')
                end = (now - timedelta(days=days_ago) + timedelta(minutes=30)).isoformat(timespec='seconds')
                self._booking(conn, ident, station, start, end, start)
            future_start = (now + timedelta(hours=1)).isoformat(timespec='seconds')
            future_end = (now + timedelta(hours=1, minutes=30)).isoformat(timespec='seconds')
            self._booking(
                conn, 3, 'D1', future_start, future_end,
                (now - timedelta(hours=5)).isoformat(timespec='seconds'),
            )
        candidates = [
            {'estacionamiento_id': 'B1', 'propietario_id': 20},
            {'estacionamiento_id': 'C1', 'propietario_id': 30},
            {'estacionamiento_id': 'A1', 'propietario_id': 10},
            {'estacionamiento_id': 'D1', 'propietario_id': 15},
        ]
        self.assertEqual([row['propietario_id'] for row in self._rank(now, candidates)], [30, 15, 10, 20])

    def test_offer_state_transition_clips_denominator_at_half_open_boundary(self):
        now = datetime(2025, 2, 1, 12)
        start = now - timedelta(hours=2)
        middle = start + timedelta(minutes=30)
        end = middle + timedelta(minutes=30)
        with conexion(self.path, escritura=True) as conn:
            self._offer(
                conn, 'A1', start.isoformat(timespec='seconds'), end.isoformat(timespec='seconds'),
                1, (start - timedelta(hours=1)).isoformat(timespec='seconds'), 1,
            )
            self._offer(
                conn, 'A1', start.isoformat(timespec='seconds'), end.isoformat(timespec='seconds'),
                0, middle.isoformat(timespec='seconds'), 2,
            )
            self._offer(
                conn, 'B1', start.isoformat(timespec='seconds'), end.isoformat(timespec='seconds'),
                1, (start - timedelta(hours=1)).isoformat(timespec='seconds'), 3,
            )
            self._booking(
                conn, 1, 'A1', start.isoformat(timespec='seconds'),
                middle.isoformat(timespec='seconds'), start.isoformat(timespec='seconds'),
            )
            self._booking(
                conn, 2, 'B1', middle.isoformat(timespec='seconds'),
                end.isoformat(timespec='seconds'), middle.isoformat(timespec='seconds'),
            )
        candidates = [
            {'estacionamiento_id': 'A1', 'propietario_id': 10},
            {'estacionamiento_id': 'B1', 'propietario_id': 20},
        ]
        # A's offer ended exactly where B's assigned block starts; A's
        # denominator is 30m, B's is 60m, so B's ratio is strictly lower.
        self.assertEqual([row['propietario_id'] for row in self._rank(now, candidates)], [20, 10])

    def test_rejects_timezone_and_fractional_now(self):
        from src.equidad import ordenar_candidatos
        with conexion(self.path) as conn:
            with self.assertRaises(ValueError):
                ordenar_candidatos(conn, [], '2025-02-01T12:00:00+00:00')
            with self.assertRaises(ValueError):
                ordenar_candidatos(conn, [], '2025-02-01T12:00:00.100000')


if __name__ == '__main__':
    unittest.main()
