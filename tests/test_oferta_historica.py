import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from src.database import conexion, inicializar
from src.propietario import cambiar_disponibilidad, registrar_estacionamiento
from src.usuarios import crear_usuario


class OfferHistoryTest(unittest.TestCase):
    def test_propietario_disponibilidad_registra_eventos_de_oferta_en_transaccion(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'ofertas.sqlite3'
            inicializar(db)
            user_id = crear_usuario('Dueña', 'duena', 'Contrasena de prueba 123', path=db)
            with conexion(db) as conn:
                owner_id = conn.execute('SELECT id FROM propietarios WHERE usuario_id=?', (user_id,)).fetchone()[0]
            now = datetime(2030, 1, 1, 8)
            start = datetime(2030, 1, 2, 9)
            end = start + timedelta(hours=1)
            registrar_estacionamiento(owner_id, 'E01', 'Nivel -1', path=db, ahora=now)
            with conexion(db, escritura=True) as conn:
                conn.execute(
                    """INSERT INTO participacion_corporativa
                       (estacionamiento_id,estado,condiciones,creado_en,actualizado_en,actor_usuario_id)
                       VALUES ('E01','activa','','2030-01-01T08:00:00','2030-01-01T08:00:00',?)""",
                    (user_id,),
                )

            cambiar_disponibilidad(owner_id, 'E01', start, end, 'liberar', path=db, ahora=now)
            with conexion(db) as conn:
                rows = [tuple(row) for row in conn.execute(
                    "SELECT inicio,termino,ofrecido FROM eventos_oferta ORDER BY inicio,id"
                )]
            self.assertEqual(rows, [
                ('2030-01-02T09:00:00', '2030-01-02T09:30:00', 1),
                ('2030-01-02T09:30:00', '2030-01-02T10:00:00', 1),
            ])

            cambiar_disponibilidad(owner_id, 'E01', start, end, 'bloquear', path=db, ahora=now)
            with conexion(db) as conn:
                rows = [tuple(row) for row in conn.execute(
                    "SELECT inicio,termino,ofrecido FROM eventos_oferta ORDER BY inicio,id"
                )]
                availability = [row[0] for row in conn.execute(
                    "SELECT disponible FROM disponibilidad ORDER BY inicio"
                )]
            self.assertEqual([row[2] for row in rows], [1, 0, 1, 0])
            self.assertEqual(availability, [0, 0])
