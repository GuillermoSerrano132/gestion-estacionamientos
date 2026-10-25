"""Flujos de la aplicación Streamlit sobre una base temporal."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from src.database import inicializar, conexion
from src.usuarios import crear_usuario, registrar_cuenta, UsuarioError

ROOT = Path(__file__).resolve().parents[1]


class AccesoTest(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.db = Path(temporal.name) / 'interfaz.sqlite3'
        inicializar(self.db)
        entorno = patch.dict(os.environ, {'ESTACIONAMIENTOS_DB': str(self.db)})
        entorno.start()
        self.addCleanup(entorno.stop)
        self.clave = 'Mi clave de pruebas 123'
        self.app = AppTest.from_file(str(ROOT / 'main.py'), default_timeout=20).run()

    def pulsar(self, label):
        next(b for b in self.app.button if b.label == label).click().run()
        self.assertEqual(len(self.app.exception), 0)

    def entrar(self, usuario, clave=None):
        self.app.text_input(key='login_usuario').set_value(usuario)
        self.app.text_input(key='login_clave').set_value(clave or self.clave)
        self.pulsar('Ingresar')

    def test_registro_login_operaciones_logout_y_aislamiento(self):
        self.assertFalse(self.app.dataframe)
        self.app.text_input(key='registro_nombre').set_value('Guillermo')
        self.app.text_input(key='registro_usuario').set_value('guille')
        self.app.text_input(key='registro_clave').set_value(self.clave)
        self.app.text_input(key='registro_confirmacion').set_value(self.clave)
        self.pulsar('Crear cuenta')
        self.assertIn('Cuenta creada', self.app.success[0].value)
        self.assertEqual(self.app.text_input(key='registro_clave').value, '')
        self.entrar('guille')
        self.assertTrue(any(t.label == 'Registrar estacionamiento' for t in self.app.tabs))
        self.assertFalse(any(s.label == 'Propietario de demostración' for s in self.app.selectbox))
        next(t for t in self.app.text_input if t.label == 'Identificador').set_value('MIO-01')
        next(t for t in self.app.text_input if t.label == 'Ubicación').set_value('Sector A')
        self.pulsar('Registrar estacionamiento')
        self.pulsar('Aplicar período')
        next(r for r in self.app.radio if r.label == 'Operación').set_value('Bloquear').run()
        self.pulsar('Aplicar período')
        self.assertIn('Confirma', self.app.error[0].value)
        self.app.checkbox[0].check()
        self.pulsar('Aplicar período')
        with conexion(self.db) as conn:
            self.assertEqual([r[0] for r in conn.execute('SELECT disponible FROM disponibilidad')], [0, 0])
        self.app.session_state['resultado'] = {'dato': 'de la cuenta anterior'}
        self.pulsar('Cerrar sesión')
        self.assertNotIn('usuario_id', self.app.session_state)
        self.assertNotIn('resultado', self.app.session_state)
        self.assertFalse(self.app.dataframe)
        crear_usuario('Otra persona', 'otro', self.clave, path=self.db)
        self.entrar('otro')
        self.assertTrue(any('Todavía no tienes' in i.value for i in self.app.info))
        self.assertFalse(any('MIO-01' in str(d.value) for d in self.app.dataframe))

    def test_demo_con_cuenta_reubica_y_cancela(self):
        from src.demo import cargar_demo
        from src.usuarios import autenticar
        crear_usuario('Guillermo', 'guille', self.clave, path=self.db)
        propietario = autenticar('guille', self.clave, path=self.db)['propietario_id']
        cargar_demo(self.db, propietario_id=propietario)
        with self.assertRaises(ValueError):
            cargar_demo(self.db, propietario_id=propietario)
        self.entrar('guille')
        next(r for r in self.app.radio if r.label == 'Operación').set_value('Bloquear').run()
        from datetime import time
        next(t for t in self.app.time_input if t.label == 'Hora de término').set_value(time(11))
        self.app.checkbox[0].check()
        self.pulsar('Aplicar período')
        with conexion(self.db) as conn:
            reservas = [tuple(r) for r in conn.execute('SELECT estacionamiento_id, estado FROM reservas ORDER BY id')]
            self.assertEqual(reservas, [('DEMO-02', 'vigente'), ('DEMO-01', 'cancelada')])
            self.assertEqual(conn.execute('SELECT monto FROM reembolsos').fetchone()[0], 2000)

    def test_error_de_clave_y_confirmacion_no_dan_acceso(self):
        crear_usuario('Guillermo', 'guille', self.clave, path=self.db)
        self.entrar('guille', 'incorrecta')
        self.assertIn('incorrectos', self.app.error[0].value)
        self.assertNotIn('usuario_id', self.app.session_state)
        self.app.text_input(key='registro_clave').set_value(self.clave)
        self.app.text_input(key='registro_confirmacion').set_value('distinta')
        self.pulsar('Crear cuenta')
        self.assertIn('no coinciden', self.app.error[0].value)
        self.assertFalse(self.app.dataframe)

    def test_cliente_y_administrador_no_acceden_a_propietario(self):
        for rol in ('cliente', 'administrador'):
            crear_usuario(rol, rol, self.clave, rol, path=self.db)
            self.entrar(rol)
            self.assertTrue(any('pendiente de integración' in i.value for i in self.app.info))
            self.assertFalse(self.app.tabs)
            self.assertFalse(self.app.dataframe)
            self.pulsar('Cerrar sesión')
        self.assertEqual(self.app.selectbox(key='registro_rol').options, ['propietario', 'cliente'])
        with self.assertRaises(UsuarioError):
            registrar_cuenta('Admin', 'nuevo_admin', self.clave, 'administrador', path=self.db)

    def test_sesion_reconsulta_rol_y_cuenta_eliminada(self):
        uid = crear_usuario('Guillermo', 'guille', self.clave, path=self.db)
        self.entrar('guille')
        with conexion(self.db, escritura=True) as conn:
            conn.execute("UPDATE usuarios SET rol = 'cliente' WHERE id = ?", (uid,))
        self.app.run()
        self.assertFalse(self.app.tabs)
        with conexion(self.db, escritura=True) as conn:
            conn.execute('DELETE FROM propietarios WHERE usuario_id = ?', (uid,))
            conn.execute('DELETE FROM usuarios WHERE id = ?', (uid,))
        self.app.run()
        self.assertNotIn('usuario_id', self.app.session_state)
        self.assertEqual(len(self.app.exception), 0)
        self.assertTrue(any(b.label == 'Ingresar' for b in self.app.button))


if __name__ == '__main__':
    unittest.main()
