import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.database import conexion, inicializar
from src.propietario import registrar_estacionamiento


class ModeloUsuariosTest(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.db = Path(temporal.name) / 'prueba.sqlite3'
        inicializar(self.db)

    def crear_usuario(self, nombre_usuario='guille', rol='propietario'):
        # Marcador de prueba: la generación de hashes pertenece al próximo paso.
        with conexion(self.db, escritura=True) as conn:
            return conn.execute(
                'INSERT INTO usuarios(nombre, nombre_usuario, password_hash, rol) VALUES (?, ?, ?, ?)',
                ('Guillermo', nombre_usuario, 'hash-de-prueba', rol),
            ).lastrowid

    def test_nombre_usuario_unico_sin_distinguir_mayusculas(self):
        self.crear_usuario()
        with self.assertRaises(sqlite3.IntegrityError):
            self.crear_usuario('GUILLE')

    def test_rechaza_rol_desconocido_y_usuario_inexistente(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.crear_usuario(rol='otro')
        with self.assertRaises(sqlite3.IntegrityError):
            with conexion(self.db, escritura=True) as conn:
                conn.execute('UPDATE propietarios SET usuario_id = 999 WHERE id = 1')

    def test_cuenta_unica_por_propietario_y_varios_estacionamientos(self):
        usuario = self.crear_usuario()
        with conexion(self.db, escritura=True) as conn:
            conn.execute('UPDATE propietarios SET usuario_id = ? WHERE id = 1', (usuario,))
        with self.assertRaises(sqlite3.IntegrityError):
            with conexion(self.db, escritura=True) as conn:
                conn.execute('UPDATE propietarios SET usuario_id = ? WHERE id = 2', (usuario,))
        for codigo in ('E01', 'E02'):
            registrar_estacionamiento(1, codigo, 'Nivel 1', path=self.db)
        inicializar(self.db)
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT usuario_id FROM propietarios WHERE id = 1').fetchone()[0], usuario)
            self.assertEqual(conn.execute('SELECT count(*) FROM estacionamientos WHERE propietario_id = 1').fetchone()[0], 2)

    def test_migracion_conserva_propietarios_y_estacionamientos(self):
        antigua = self.db.parent / 'antigua.sqlite3'
        with conexion(antigua) as conn:
            conn.executescript('''
                CREATE TABLE propietarios (id INTEGER PRIMARY KEY, nombre TEXT NOT NULL);
                INSERT INTO propietarios VALUES (7, 'Propietario existente');
                CREATE TABLE estacionamientos (
                    identificador TEXT PRIMARY KEY COLLATE NOCASE,
                    propietario_id INTEGER NOT NULL REFERENCES propietarios(id),
                    ubicacion TEXT NOT NULL, tipo TEXT NOT NULL, creado_en TEXT NOT NULL
                );
                INSERT INTO estacionamientos VALUES ('E07', 7, 'Nivel 1', 'Estándar', '2030-01-01T09:00:00');
            ''')
        inicializar(antigua)
        inicializar(antigua)
        with conexion(antigua) as conn:
            fila = conn.execute('SELECT * FROM propietarios WHERE id = 7').fetchone()
            self.assertEqual(fila['nombre'], 'Propietario existente')
            self.assertIsNone(fila['usuario_id'])
            self.assertEqual(conn.execute("SELECT propietario_id FROM estacionamientos WHERE identificador = 'E07'").fetchone()[0], 7)
            self.assertEqual(conn.execute('SELECT count(*) FROM usuarios').fetchone()[0], 0)
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(), [])


if __name__ == '__main__':
    unittest.main()
