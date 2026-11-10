"""Pruebas de cuentas con bases desechables; no usa la base de la aplicación."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.database import conexion, inicializar
from src.propietario import ValidacionError, registrar_estacionamiento, cambiar_disponibilidad
from src.usuarios import UsuarioError, autenticar, crear_usuario
from datetime import datetime


class CuentasTest(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.db = Path(temporal.name) / 'cuentas.sqlite3'
        inicializar(self.db)
        self.password = 'Una clave de prueba 123'

    def crear(self, usuario='guille', rol='propietario', **otros):
        return crear_usuario(otros.get('nombre', 'Guillermo'), usuario,
                             otros.get('password', self.password), rol, path=self.db)

    def test_creacion_login_y_propietario_independiente_de_demo(self):
        identidad = self.crear(' GUILLE ')
        resultado = autenticar('Guille', self.password, path=self.db)
        self.assertEqual(resultado['id'], identidad)
        self.assertEqual(resultado['nombre_usuario'], 'guille')
        self.assertEqual(resultado['rol'], 'propietario')
        self.assertNotIn(resultado['propietario_id'], (1, 2))
        self.assertNotIn('password_hash', resultado)
        with conexion(self.db) as conn:
            fila = conn.execute('SELECT password_hash FROM usuarios').fetchone()
            self.assertNotIn(self.password, fila[0])
            self.assertEqual(conn.execute('SELECT count(*) FROM propietarios WHERE usuario_id = ?', (identidad,)).fetchone()[0], 1)
            self.assertEqual(conn.execute('SELECT count(*) FROM propietarios WHERE usuario_id IS NULL').fetchone()[0], 2)

    def test_misma_clave_tiene_huellas_distintas(self):
        self.crear('cuenta1')
        self.crear('cuenta2')
        with conexion(self.db) as conn:
            hashes = [r[0] for r in conn.execute('SELECT password_hash FROM usuarios')]
        self.assertNotEqual(hashes[0], hashes[1])
        self.assertIsNotNone(autenticar('cuenta2', self.password, path=self.db))

    def test_rechaza_credenciales_incorrectas_y_hash_danado(self):
        self.crear()
        for usuario, clave in [('guille', 'incorrecta'), ('ausente', self.password),
                               ('?', self.password), ('guille', None)]:
            with self.subTest(usuario=usuario):
                self.assertIsNone(autenticar(usuario, clave, path=self.db))
        with conexion(self.db, escritura=True) as conn:
            conn.execute("UPDATE usuarios SET password_hash = 'invalido'")
        self.assertIsNone(autenticar('guille', self.password, path=self.db))

    def test_validaciones_no_crean_cuentas(self):
        for kwargs in [dict(nombre=' '), dict(usuario='a'), dict(usuario='con espacio'),
                       dict(password='corta'), dict(password=' ' * 12),
                       dict(password='x' * 129), dict(rol='otro')]:
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(UsuarioError):
                    self.crear(**kwargs)
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM usuarios').fetchone()[0], 0)

    def test_duplicado_no_deja_perfil_extra(self):
        self.crear()
        with self.assertRaises(UsuarioError):
            self.crear(' GUILLE ')
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM usuarios').fetchone()[0], 1)
            self.assertEqual(conn.execute('SELECT count(*) FROM propietarios WHERE usuario_id IS NOT NULL').fetchone()[0], 1)

    def test_roles_sin_perfil_propietario(self):
        for rol in ('cliente', 'administrador'):
            self.crear(rol, rol)
            resultado = autenticar(rol, self.password, path=self.db)
            self.assertEqual(resultado['rol'], rol)
            self.assertIsNone(resultado['propietario_id'])
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM propietarios').fetchone()[0], 2)

    def test_fallo_al_crear_perfil_revierte_cuenta(self):
        with conexion(self.db, escritura=True) as conn:
            conn.execute('''CREATE TRIGGER fallo_perfil BEFORE INSERT ON propietarios
                            BEGIN SELECT RAISE(ABORT, 'fallo simulado'); END''')
        with self.assertRaises(sqlite3.IntegrityError):
            self.crear()
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM usuarios').fetchone()[0], 0)

    def test_identidad_conecta_con_operaciones_del_propietario(self):
        self.crear('dueno1')
        self.crear('dueno2')
        primero = autenticar('dueno1', self.password, path=self.db)['propietario_id']
        segundo = autenticar('dueno2', self.password, path=self.db)['propietario_id']
        registrar_estacionamiento(primero, 'E01', 'Nivel 1', path=self.db)
        with self.assertRaises(ValidacionError):
            cambiar_disponibilidad(segundo, 'E01', datetime(2030, 1, 2, 9),
                                   datetime(2030, 1, 2, 10), 'liberar', path=self.db,
                                   ahora=datetime(2030, 1, 1))

    def test_propietario_sin_perfil_no_puede_autenticarse(self):
        identidad = self.crear()
        with conexion(self.db, escritura=True) as conn:
            conn.execute('DELETE FROM propietarios WHERE usuario_id = ?', (identidad,))
        self.assertIsNone(autenticar('guille', self.password, path=self.db))


if __name__ == '__main__':
    unittest.main()
