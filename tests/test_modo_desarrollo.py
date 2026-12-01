"""Developer Mode: cuentas reales, proceso local y sesiones independientes."""
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import PropertyMock, patch

import streamlit as st
from streamlit.testing.v1 import AppTest

from src.database import conexion, inicializar
from src.usuarios import crear_usuario

ROOT = Path(__file__).resolve().parents[1]


class ModoDesarrolloTest(unittest.TestCase):
    def setUp(self):
        temporal = self.enterContext(tempfile.TemporaryDirectory())
        self.db = Path(temporal) / 'desarrollo.sqlite3'
        self.clave = secrets.token_urlsafe(18)
        self.enterContext(patch.dict(os.environ, {'ESTACIONAMIENTOS_DB': str(self.db)}))
        os.environ.pop('ESTACIONAMIENTOS_DESARROLLO', None)

    def test_cli_no_aprovisiona_cuentas_con_entrada_redirigida(self):
        resultado = subprocess.run(
            [sys.executable, '-B', '-m', 'scripts.preparar_desarrollo', '--db', str(self.db),
             '--rol', 'administrador', '--usuario', 'qa.cli', '--nombre', 'QA CLI'],
            cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(resultado.returncode, 1)
        self.assertIn('terminal interactiva', resultado.stderr)
        self.assertFalse(self.db.exists())

    def test_preparar_rechaza_base_existente_no_designada_sin_escribir(self):
        from src.modo_desarrollo import preparar_base
        inicializar(self.db)
        antes = self.db.read_bytes()
        with self.assertRaisesRegex(ValueError, 'no fue preparada'):
            preparar_base(self.db)
        self.assertEqual(antes, self.db.read_bytes())

    def test_aprovisionamiento_idempotente_y_colision_no_sobrescribe(self):
        from src.modo_desarrollo import aprovisionar, cuentas_designadas, preparar_base
        preparar_base(self.db)
        preparar_base(self.db)
        actor = aprovisionar(self.db, 'cliente', 'Cliente QA', 'qa.cliente', self.clave)
        antes = self.db.read_bytes()
        self.assertEqual(aprovisionar(self.db, 'cliente', 'Otro nombre', 'QA.CLIENTE',
                                      secrets.token_urlsafe(18)), actor)
        crear_usuario('Cuenta normal', 'normal.admin', self.clave, 'administrador', path=self.db)
        antes_conflicto = self.db.read_bytes()
        with self.assertRaisesRegex(ValueError, 'ya existe'):
            aprovisionar(self.db, 'administrador', 'Otro', 'normal.admin', self.clave)
        with self.assertRaisesRegex(ValueError, 'ya existe'):
            aprovisionar(self.db, 'administrador', 'Otro', 'qa.cliente', self.clave)
        self.assertEqual(antes_conflicto, self.db.read_bytes())
        self.assertEqual([(c['id'], c['nombre'], c['rol']) for c in cuentas_designadas(self.db)],
                         [(actor, 'Cliente QA', 'cliente')])
        self.assertNotEqual(antes, antes_conflicto)

    def test_sin_activacion_no_hay_selector_ni_efecto_de_parametros(self):
        from src.modo_desarrollo import preparar_base
        preparar_base(self.db)
        app = AppTest.from_file(str(ROOT / 'main.py'))
        app.query_params.update({'dev': '1', 'usuario_id': '1', 'rol': 'administrador'})
        app.run()
        self.assertFalse(app.exception)
        self.assertNotIn('usuario_id', app.session_state)
        self.assertFalse(any(s.label == 'Cuenta de prueba' for s in app.selectbox))

    def test_entorno_rechaza_configuraciones_invalidas_y_no_locales(self):
        from src.modo_desarrollo import permitido, preparar_base
        preparar_base(self.db)
        for flag, bind, url, headers in (
            ('yes', '127.0.0.1', 'http://localhost:8501', {}),
            ('1', '0.0.0.0', 'http://localhost:8501', {}),
            ('1', '127.0.0.1', 'https://externo.example', {}),
            ('1', '127.0.0.1', 'http://localhost.externo.example', {}),
            ('1', '127.0.0.1', None, {}),
            ('1', '127.0.0.1', 'http://localhost:8501', {'X-Forwarded-Host': 'externo.example'}),
        ):
            with self.subTest(flag=flag, bind=bind, url=url, headers=headers):
                self.assertFalse(permitido(self.db, flag=flag, bind=bind, url=url, headers=headers))
        self.assertTrue(permitido(self.db, flag='1', bind='127.0.0.1',
                                  url='http://localhost:8501', headers={'Host': 'localhost:8501'}))

    def _sesiones_locales(self):
        from src.modo_desarrollo import aprovisionar, preparar_base
        preparar_base(self.db)
        ids = {r: aprovisionar(self.db, r, f'QA {r}', f'qa.{r}', self.clave)
               for r in ('cliente', 'administrador', 'propietario')}
        extra = crear_usuario('Normal', 'qa.no_designada', self.clave, 'cliente', path=self.db)
        self.enterContext(patch.dict(os.environ, {'ESTACIONAMIENTOS_DESARROLLO': '1'}))
        self.enterContext(patch.object(type(st.context), 'url', new_callable=PropertyMock,
                                       return_value='http://127.0.0.1:8501'))
        self.enterContext(patch.object(type(st.context), 'ip_address', new_callable=PropertyMock,
                                       return_value=None))
        self.enterContext(patch('src.acceso.st.get_option', return_value='127.0.0.1'))

        def app():
            return AppTest.from_file(str(ROOT / 'main.py'), default_timeout=15).run()

        return ids, extra, {rol: app() for rol in ids}

    def _seleccionar(self, sesion, uid):
        next(s for s in sesion.selectbox if s.label == 'Cuenta de prueba').set_value(uid).run()
        self.assertFalse(sesion.exception)

    def _entrar(self, sesion, uid, clave):
        self._seleccionar(sesion, uid)
        next(t for t in sesion.text_input if t.label == 'Contraseña de la cuenta de prueba').set_value(clave)
        next(b for b in sesion.button if b.label == 'Validar cuenta').click().run()
        self.assertFalse(sesion.exception)
        self.assertTrue(all(not t.value for t in sesion.text_input if t.label == 'Contraseña de la cuenta de prueba'))

    def _alternar(self, sesion, uid):
        self._seleccionar(sesion, uid)
        self.assertFalse(any(t.label == 'Contraseña de la cuenta de prueba' for t in sesion.text_input))
        next(b for b in sesion.button if b.label == 'Cambiar de cuenta').click().run()
        self.assertFalse(sesion.exception)
        self.assertEqual(sesion.session_state['usuario_id'], uid)

    def test_selector_autentica_limpia_y_aisla_tres_sesiones(self):
        ids, extra, sesiones = self._sesiones_locales()
        cliente = sesiones['cliente']
        self.assertNotIn('qa.no_designada', ' '.join(next(s for s in cliente.selectbox if s.label == 'Cuenta de prueba').options))
        self.assertNotIn(extra, ids.values())
        self._entrar(cliente, ids['administrador'], 'incorrecta')
        self.assertNotIn('usuario_id', cliente.session_state)
        for rol, sesion in sesiones.items():
            self._entrar(sesion, ids[rol], self.clave)
            self.assertEqual(sesion.session_state['usuario_id'], ids[rol])
        cliente.switch_page('src/pages_cliente/reservar.py').run()
        # AppTest fija explícitamente el destino; el navegador sigue el redirect de st.switch_page.
        # Deja que las siguientes interacciones usen la última página renderizada.
        cliente._page_hash = ''
        cliente.button(key='piloto_siguiente_modalidad').click().run()
        self.assertEqual(cliente.session_state['piloto_paso'], 2)
        cliente.session_state['piloto_idempotencia'] = {'firma': 'valor'}
        self._entrar(cliente, ids['administrador'], 'incorrecta')
        self.assertEqual(cliente.session_state['usuario_id'], ids['cliente'])
        self.assertEqual(cliente.session_state['piloto_paso'], 2)
        self._entrar(cliente, ids['propietario'], self.clave)
        self.assertEqual(cliente.session_state['usuario_id'], ids['propietario'])
        self.assertNotIn('piloto_paso', cliente.session_state)
        self.assertNotIn('piloto_idempotencia', cliente.session_state)
        self.assertEqual([t.value for t in cliente.title], ['Inicio'])
        self._entrar(cliente, ids['administrador'], self.clave)
        for rol, heading in (('cliente', 'Inicio'), ('administrador', 'Resumen'), ('propietario', 'Inicio'), ('cliente', 'Inicio')):
            self._alternar(cliente, ids[rol])
            if rol == 'cliente':
                self.assertTrue(any('<h1>Hola,' in el.proto.body for el in cliente.get('html')))
                self.assertFalse(cliente.sidebar.button)
            else:
                self.assertEqual([t.value for t in cliente.title], [heading])
            self.assertNotIn('piloto_paso', cliente.session_state)
        cliente.button(key='cerrar_sesion').click().run()
        self.assertNotIn('usuario_id', cliente.session_state)
        self._seleccionar(cliente, ids['cliente'])
        self.assertTrue(any(t.label == 'Contraseña de la cuenta de prueba' for t in cliente.text_input))
        for rol in ('propietario', 'administrador'):
            self.assertEqual(sesiones[rol].session_state['usuario_id'], ids[rol])
        with conexion(self.db, escritura=True) as conn:
            conn.execute("UPDATE usuarios SET rol='cliente' WHERE id=?", (ids['administrador'],))
        sesiones['administrador'].run()
        self.assertNotIn('admin_nav', sesiones['administrador'].session_state)
        self.assertNotIn('usuario_id', sesiones['administrador'].session_state)
        self.assertNotIn('qa.administrador', ' '.join(next(s for s in sesiones['administrador'].selectbox if s.label == 'Cuenta de prueba').options))

    def test_autorizacion_revocada_por_credencial_o_modo_inactivo(self):
        from src.usuarios import _hash_password
        ids, _, sesiones = self._sesiones_locales()
        app = sesiones['cliente']
        self._entrar(app, ids['cliente'], self.clave)
        self._entrar(app, ids['administrador'], self.clave)
        self._alternar(app, ids['cliente'])
        self._seleccionar(app, ids['administrador'])
        cambiar = next(b for b in app.button if b.label == 'Cambiar de cuenta')
        with conexion(self.db, escritura=True) as conn:
            conn.execute('UPDATE usuarios SET password_hash=? WHERE id=?',
                         (_hash_password(secrets.token_urlsafe(18)), ids['administrador']))
        cambiar.click().run()
        self.assertFalse(app.exception)
        self.assertTrue(any(t.label == 'Contraseña de la cuenta de prueba' for t in app.text_input))
        self.assertEqual(app.session_state['usuario_id'], ids['cliente'])
        os.environ.pop('ESTACIONAMIENTOS_DESARROLLO')
        app.run()
        self.assertNotIn('usuario_id', app.session_state)
        self.assertFalse(any(s.label == 'Cuenta de prueba' for s in app.selectbox))

    def test_cambio_sin_clave_no_reinicia_pausa_de_intentos(self):
        ids, _, sesiones = self._sesiones_locales()
        app = sesiones['cliente']
        self._entrar(app, ids['cliente'], self.clave)
        self._entrar(app, ids['propietario'], self.clave)
        for _ in range(5):
            self._entrar(app, ids['administrador'], 'incorrecta')
        self._alternar(app, ids['cliente'])
        self._entrar(app, ids['administrador'], self.clave)
        self.assertEqual(app.session_state['usuario_id'], ids['cliente'])
        self.assertIn('Espera 30 segundos', app.error[0].value)

    def test_analitica_aisla_filtros_y_revalida_permisos(self):
        from src.propietario import registrar_estacionamiento
        from src.usuarios import obtener_usuario

        ids, _, pestanas = self._sesiones_locales()
        identidad = obtener_usuario(ids['propietario'], path=self.db)
        assert identidad is not None
        registrar_estacionamiento(identidad['propietario_id'], 'PROPIO', 'Propio', path=self.db)
        with conexion(self.db, escritura=True) as conn:
            conn.execute("INSERT INTO propietarios(id,nombre) VALUES(200,'Otro propietario')")
            conn.execute("INSERT INTO estacionamientos VALUES('AJENO',200,'Ajeno','Estándar','2026-01-01')")
        for rol, app in pestanas.items():
            self._entrar(app, ids[rol], self.clave)
        cliente, admin, owner = (pestanas[rol] for rol in ('cliente', 'administrador', 'propietario'))
        self.assertFalse(any(b.label == 'Analítica' for b in cliente.sidebar.button))

        def analitica(app, opciones, intervalo):
            next(b for b in app.sidebar.button if b.label == 'Analítica').click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.title[0].value, 'Analítica')
            self.assertEqual(app.selectbox(key='dash_estacionamiento').options, opciones)
            self.assertTrue(any(f'cada {intervalo} segundos' in c.value for c in app.caption))
            etiquetas = [et for obj in app.get('html') for et in re.findall(r'<dt>(.*?)</dt>', obj.proto.body)]
            self.assertEqual(len(etiquetas), 5)

        analitica(admin, ['Todos', 'AJENO', 'PROPIO'], 30)
        admin.selectbox(key='dash_estacionamiento').set_value('AJENO').run()
        with conexion(self.db, escritura=True) as conn:
            conn.execute("""INSERT INTO eventos_operacion(entity_type,entity_id,evento,registrado_en,payload)
                VALUES ('dataset','entrega3','historial_sintetico_generado','2026-01-01T00:00:00','{}')""")
        analitica(owner, ['Todos', 'PROPIO'], 5)
        self._entrar(admin, ids['propietario'], self.clave)
        self.assertNotIn('dash_estacionamiento', admin.session_state)
        analitica(admin, ['Todos', 'PROPIO'], 5)
        self._alternar(admin, ids['administrador'])
        self.assertNotIn('dash_estacionamiento', admin.session_state)
        self.assertEqual(owner.selectbox(key='dash_estacionamiento').options, ['Todos', 'PROPIO'])
        self.assertEqual(cliente.session_state['usuario_id'], ids['cliente'])
