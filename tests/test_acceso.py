"""Flujos de la aplicación Streamlit sobre una base temporal."""
import os
import re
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

    def navegar_cliente(self, pagina):
        archivos = {'Inicio': 'inicio', 'Reservar': 'reservar',
                    'Mis reservas': 'mis_reservas', 'Vehículos y conductores': 'activos',
                    'Convenios empresariales': 'convenios'}
        self.app.switch_page(f"src/pages_cliente/{archivos[pagina]}.py").run()
        self.assertEqual(len(self.app.exception), 0)

    def navegar_admin(self, pagina):
        self.pulsar(pagina)
        self.assertEqual(self.app.title[0].value, pagina)

    def metricas(self):
        return re.findall(r'<dt>([^<]*)</dt><dd>([^<]*)</dd>',
                          ''.join(elemento.proto.body for elemento in self.app.get('html')))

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
        self.assertEqual(self.app.title[0].value, 'Inicio')
        self.pulsar('Mis estacionamientos')
        self.app.text_input(key='prop_nuevo_id').set_value('MIO-01')
        self.app.text_input(key='prop_nueva_ubicacion').set_value('Sector A')
        self.pulsar('Registrar estacionamiento')
        self.pulsar('Participación corporativa')
        self.pulsar('Guardar participación')
        with conexion(self.db) as conn:
            self.assertEqual(
                conn.execute("SELECT estado FROM participacion_corporativa WHERE estacionamiento_id='MIO-01'").fetchone()[0],
                'activa',
            )
        self.pulsar('Gestionar disponibilidad')
        self.app.selectbox(key='prop_wizard_space').select_index(0)
        self.pulsar('Continuar')
        self.app.radio(key='prop_wizard_action').set_value('Bloquear')
        self.pulsar('Continuar')
        self.pulsar('Revisar')
        self.pulsar('Confirmar bloqueo')
        self.assertIn('Confirma', self.app.error[0].value)
        self.app.checkbox(key='prop_confirm_block').check()
        self.pulsar('Confirmar bloqueo')
        with conexion(self.db) as conn:
            self.assertEqual([r[0] for r in conn.execute('SELECT disponible FROM disponibilidad')], [0, 0])
        self.app.session_state['resultado'] = {'dato': 'de la cuenta anterior'}
        self.pulsar('Cerrar sesión')
        self.assertNotIn('usuario_id', self.app.session_state)
        self.assertNotIn('resultado', self.app.session_state)
        self.assertFalse(self.app.dataframe)
        crear_usuario('Otra persona', 'otro', self.clave, path=self.db)
        self.entrar('otro')
        self.assertEqual(self.metricas()[0], ('Estacionamientos', '0'))
        self.assertFalse(any('MIO-01' in str(frame.value) for frame in self.app.dataframe))

    def test_demo_con_cuenta_reubica_y_cancela(self):
        from src.demo import cargar_demo
        from src.usuarios import autenticar
        crear_usuario('Guillermo', 'guille', self.clave, path=self.db)
        propietario = autenticar('guille', self.clave, path=self.db)['propietario_id']
        cargar_demo(self.db, propietario_id=propietario)
        with self.assertRaises(ValueError):
            cargar_demo(self.db, propietario_id=propietario)
        self.entrar('guille')
        self.pulsar('Gestionar disponibilidad')
        self.app.selectbox(key='prop_wizard_space').select_index(0)
        self.pulsar('Continuar')
        self.app.radio(key='prop_wizard_action').set_value('Bloquear')
        self.pulsar('Continuar')
        from datetime import time
        next(t for t in self.app.time_input if t.label == 'Hora de término').set_value(time(11))
        self.pulsar('Revisar')
        self.app.checkbox(key='prop_confirm_block').check()
        self.pulsar('Confirmar bloqueo')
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
            if rol == 'cliente':
                self.navegar_cliente('Vehículos y conductores')
                self.assertTrue(any(t.value == 'Vehículos y conductores' for t in self.app.title))
                self.navegar_cliente('Convenios empresariales')
                self.assertTrue(any(t.value == 'Convenios empresariales' for t in self.app.title))
                self.assertFalse(any(t.label == 'Registrar estacionamiento' for t in self.app.tabs))
            else:
                self.assertEqual(
                    [etiqueta for etiqueta, _ in self.metricas()],
                    ['Solicitudes B2C pendientes', 'Solicitudes B2B pendientes',
                     'Autorizaciones pendientes', 'Convenios vigentes', 'Requieren intervención'],
                )
                opciones = [b for b in self.app.sidebar.button if (b.key or '').startswith('admin_nav_pagina_')]
                self.assertTrue(all(opcion.proto.icon.startswith(':material/') for opcion in opciones))
                self.assertEqual([opcion.label for opcion in opciones],
                                 ['Resumen', 'Solicitudes particulares', 'Asignaciones', 'Validar acceso',
                                  'Historial', 'Solicitudes corporativas · B2B',
                                  'Empresas y convenios · B2B', 'Autorizaciones · B2B', 'Analítica'])
            self.pulsar('Cerrar sesión')
        self.assertEqual(self.app.selectbox(key='registro_rol').options, ['propietario', 'cliente'])
        with self.assertRaises(UsuarioError):
            registrar_cuenta('Admin', 'nuevo_admin', self.clave, 'administrador', path=self.db)

    def test_cliente_ui_solicita_reserva_particular_sin_convenio(self):
        client_id = crear_usuario('Cliente particular', 'cliente_b2c_ui', self.clave, 'cliente', path=self.db)
        self.entrar('cliente_b2c_ui')
        self.navegar_cliente('Reservar')
        self.assertEqual(self.app.radio(key='piloto_modalidad').value, 'Particular')
        self.pulsar('Continuar')
        self.app.text_input(key='piloto_nueva_patente').set_value('PQ456RS')
        self.pulsar('Guardar vehículo')
        with conexion(self.db) as conn:
            vehicle = conn.execute(
                "SELECT id FROM vehiculos WHERE cliente_usuario_id=? AND patente='PQ456RS'",
                (client_id,),
            ).fetchone()[0]
        self.pulsar('Revisar solicitud')
        self.pulsar('Continuar al envío')
        self.pulsar('Enviar solicitud')
        self.assertTrue(any('Solicitud enviada' in item.value for item in self.app.success))
        with conexion(self.db) as conn:
            request = conn.execute(
                "SELECT modalidad,estado,vehiculo_id FROM solicitudes_particulares",
            ).fetchone()
            self.assertIsNotNone(request)
            self.assertEqual(tuple(request), ('particular', 'pending_assignment', vehicle))
            self.assertEqual(conn.execute("SELECT count(*) FROM reservas").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT count(*) FROM convenios").fetchone()[0], 0)
        self.navegar_cliente('Mis reservas')
        self.app.text_input(key='piloto_motivo_particular_1').set_value('Cambio de planes')
        self.pulsar('Cancelar solicitud')
        with conexion(self.db) as conn:
            self.assertEqual(
                conn.execute("SELECT estado FROM solicitudes_particulares").fetchone()[0],
                'cancelled',
            )
            self.assertEqual(conn.execute("SELECT count(*) FROM reservas").fetchone()[0], 0)

    def test_admin_ui_asigna_solicitud_particular_sin_adhesion_b2b(self):
        from datetime import datetime, timedelta
        from src.cliente import registrar_vehiculo, solicitar_reserva_particular
        from src.propietario import registrar_estacionamiento

        admin_id = crear_usuario('Admin B2C', 'admin_b2c_ui', self.clave, 'administrador', path=self.db)
        client_id = crear_usuario('Cliente B2C', 'client_b2c_ui', self.clave, 'cliente', path=self.db)
        owner_user_id = crear_usuario('Propietario B2C', 'owner_b2c_ui', self.clave, path=self.db)
        vehicle = registrar_vehiculo(client_id, 'LM789NO', path=self.db, idempotency_key='b2c-ui-vehicle-2')
        now = datetime.now().replace(microsecond=0)
        start = datetime.combine((now + timedelta(days=1)).date(), datetime.min.time()).replace(hour=10)
        end = start + timedelta(hours=1)
        request = solicitar_reserva_particular(
            client_id, vehicle['id'], start, end, path=self.db, ahora=now,
            idempotency_key='b2c-ui-request-2',
        )
        with conexion(self.db) as conn:
            owner_profile = conn.execute('SELECT id FROM propietarios WHERE usuario_id=?', (owner_user_id,)).fetchone()[0]
        registrar_estacionamiento(owner_profile, 'B2C-UI-ADMIN', 'Nivel 1', 'Estándar', path=self.db, ahora=now)
        with conexion(self.db, escritura=True) as conn:
            conn.executemany(
                "INSERT INTO disponibilidad(estacionamiento_id,inicio,disponible) VALUES('B2C-UI-ADMIN',?,1)",
                [(start.isoformat(),), ((start + timedelta(minutes=30)).isoformat(),)],
            )
        second_vehicle = registrar_vehiculo(client_id, 'LM789NP', path=self.db, idempotency_key='b2c-ui-vehicle-next')
        second_start = start + timedelta(hours=1)
        second_request = solicitar_reserva_particular(
            client_id, second_vehicle['id'], second_start, second_start + timedelta(hours=1),
            path=self.db, ahora=now, idempotency_key='b2c-ui-request-next')
        with conexion(self.db, escritura=True) as conn:
            conn.executemany(
                "INSERT INTO disponibilidad(estacionamiento_id,inicio,disponible) VALUES('B2C-UI-ADMIN',?,1)",
                [(second_start.isoformat(),), ((second_start + timedelta(minutes=30)).isoformat(),)],
            )
        self.entrar('admin_b2c_ui')
        self.navegar_admin('Asignaciones')
        self.pulsar('Continuar')
        self.pulsar('Revisar asignación')
        self.pulsar('Revisar y confirmar')
        self.pulsar('Ejecutar asignación')
        with conexion(self.db) as conn:
            saved = conn.execute(
                'SELECT estacionamiento_id,solicitud_particular_id FROM reservas WHERE solicitud_particular_id=?',
                (request['id'],),
            ).fetchone()
            self.assertEqual(tuple(saved), ('B2C-UI-ADMIN', request['id']))
            self.assertEqual(conn.execute('SELECT count(*) FROM participacion_corporativa').fetchone()[0], 0)
        self.assertTrue(any(s.label == 'Solicitud pendiente' for s in self.app.selectbox),
                        'Después de asignar, el asistente debe volver al paso 1')
        self.assertEqual(self.app.selectbox(key='admin_assign_selection').value, f"B2C:{second_request['id']}")

    def test_admin_ui_impide_ejecutar_asignacion_sin_espacio_compatible(self):
        from datetime import datetime, timedelta
        from src.cliente import registrar_vehiculo, solicitar_reserva_particular

        crear_usuario('Admin sin espacio', 'admin_sin_espacio', self.clave, 'administrador', path=self.db)
        client_id = crear_usuario('Cliente sin espacio', 'cliente_sin_espacio', self.clave, 'cliente', path=self.db)
        vehicle = registrar_vehiculo(client_id, 'XY123ZT', path=self.db, idempotency_key='sin-space-vehicle')
        now = datetime.now().replace(microsecond=0)
        start = datetime.combine((now + timedelta(days=1)).date(), datetime.min.time()).replace(hour=10)
        request = solicitar_reserva_particular(client_id, vehicle['id'], start, start + timedelta(minutes=30), path=self.db, ahora=now, idempotency_key='sin-space-request')
        self.entrar('admin_sin_espacio')
        self.navegar_admin('Asignaciones')
        self.pulsar('Continuar')
        self.assertTrue(any('No hay espacios compatibles' in item.value for item in self.app.warning))
        self.assertTrue(next(button for button in self.app.button if button.label == 'Revisar asignación').disabled)
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute('SELECT estado FROM solicitudes_particulares WHERE id=?', (request['id'],)).fetchone()[0], 'pending_assignment')
            self.assertEqual(conn.execute('SELECT count(*) FROM reservas').fetchone()[0], 0)

    def test_admin_ui_registra_confirmacion_de_autorizacion_empresa(self):
        from datetime import datetime, timedelta
        from src.cliente import registrar_conductor, registrar_vehiculo

        admin_id = crear_usuario('Admin autorización', 'admin_auth_ui', self.clave, 'administrador', path=self.db)
        client_id = crear_usuario('Cliente autorización', 'cliente_auth_ui', self.clave, 'cliente', path=self.db)
        now = datetime.now().replace(microsecond=0)
        stamp = now.isoformat()
        with conexion(self.db, escritura=True) as conn:
            company = conn.execute("INSERT INTO empresas(nombre,estado,creado_en) VALUES('Compañía UI','activa',?)", (stamp,)).lastrowid
            agreement = conn.execute("""INSERT INTO convenios(empresa_id,nombre,vigente_desde,vigente_hasta,estado,cupo_maximo,condiciones,creado_en,actualizado_en) VALUES(?,?,?,?,'vigente',5,'',?,?)""", (company, 'Acuerdo UI', (now - timedelta(days=1)).isoformat(), (now + timedelta(days=30)).isoformat(), stamp, stamp)).lastrowid
        driver = registrar_conductor(client_id, 'Conductora UI', path=self.db, ahora=now, idempotency_key='auth-ui-driver')
        vehicle = registrar_vehiculo(client_id, 'ZZ456AA', path=self.db, ahora=now, idempotency_key='auth-ui-vehicle')
        with conexion(self.db, escritura=True) as conn:
            auth = conn.execute("""INSERT INTO autorizaciones_empresa(convenio_id,conductor_id,vehiculo_id,estado,referencia_externa,registrado_por,valido_desde,valido_hasta,creado_en,actualizado_en) VALUES(?,?,?,'pending',NULL,?,?,NULL,?,?)""", (agreement, driver['id'], vehicle['id'], client_id, stamp, stamp, stamp)).lastrowid
        self.entrar('admin_auth_ui')
        self.navegar_admin('Autorizaciones · B2B')
        next(item for item in self.app.checkbox if item.label == 'Definir vencimiento de autorización').check().run()
        expiry = (now + timedelta(days=2)).date()
        next(item for item in self.app.text_input if item.label == 'Referencia externa verificable').set_value('EXT-APPTEST-01')
        next(item for item in self.app.date_input if item.label == 'Válida hasta').set_value(expiry)
        next(item for item in self.app.time_input if item.label == 'Hora de término').set_value(datetime.min.time().replace(hour=23, minute=30))
        self.pulsar('Registrar respuesta externa')
        with conexion(self.db) as conn:
            row = conn.execute('SELECT estado,referencia_externa,registrado_por,valido_hasta FROM autorizaciones_empresa WHERE id=?', (auth,)).fetchone()
        self.assertEqual((row['estado'], row['referencia_externa'], row['registrado_por']), ('active', 'EXT-APPTEST-01', admin_id))
        self.assertEqual(row['valido_hasta'], f'{expiry}T23:30:00')

    def test_cliente_ui_registra_activos_solicita_autorizacion_y_reserva(self):
        from datetime import datetime, timedelta

        client_id = crear_usuario('Empresa cliente', 'empresa_cliente', self.clave, 'cliente', path=self.db)
        admin_id = crear_usuario('Admin', 'admin_b2b', self.clave, 'administrador', path=self.db)
        now = datetime.now().replace(microsecond=0)
        start = (now - timedelta(days=1)).isoformat()
        end = (now + timedelta(days=365)).isoformat()
        with conexion(self.db, escritura=True) as conn:
            company_id = conn.execute(
                "INSERT INTO empresas(nombre,estado,creado_en) VALUES('Empresa Demo','activa',?)",
                (now.isoformat(),),
            ).lastrowid
            agreement_id = conn.execute(
                """INSERT INTO convenios
                   (empresa_id,nombre,vigente_desde,vigente_hasta,estado,cupo_maximo,condiciones,creado_en,actualizado_en)
                   VALUES(?,?,?,?,'vigente',10,'',?,?)""",
                (company_id, 'Plan vigente', start, end, now.isoformat(), now.isoformat()),
            ).lastrowid
        self.entrar('empresa_cliente')
        self.navegar_cliente('Vehículos y conductores')
        next(i for i in self.app.text_input if i.label == 'Nombre del conductor').set_value('Ana Conductora')
        self.pulsar('Agregar conductor')
        next(i for i in self.app.text_input if i.label == 'Nueva patente').set_value('AB 123 CD')
        self.pulsar('Agregar vehículo')
        self.navegar_cliente('Convenios empresariales')
        self.pulsar('Solicitar autorización')
        with conexion(self.db) as conn:
            auth = conn.execute(
                "SELECT id,conductor_id,vehiculo_id,estado FROM autorizaciones_empresa WHERE convenio_id=?",
                (agreement_id,),
            ).fetchone()
            self.assertEqual(auth['estado'], 'pending')
            self.assertEqual(conn.execute("SELECT count(*) FROM conductores WHERE cliente_usuario_id=?", (client_id,)).fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT count(*) FROM vehiculos WHERE cliente_usuario_id=?", (client_id,)).fetchone()[0], 1)
            conn.execute(
                """UPDATE autorizaciones_empresa SET estado='active',referencia_externa='EXT-123',
                   registrado_por=?,valido_desde=?,valido_hasta=?,actualizado_en=? WHERE id=?""",
                (admin_id, start, end, now.isoformat(), auth['id']),
            )
        self.navegar_cliente('Reservar')
        self.app.radio(key='piloto_modalidad').set_value('Por convenio empresarial').run()
        self.pulsar('Continuar')
        self.assertEqual(len(self.app.exception), 0)
        self.pulsar('Revisar solicitud')
        self.pulsar('Continuar al envío')
        self.pulsar('Enviar solicitud')
        with conexion(self.db) as conn:
            request = conn.execute(
                "SELECT id,estado,inicio,termino FROM solicitudes_reserva WHERE cliente_usuario_id=?",
                (client_id,),
            ).fetchone()
            self.assertIsNotNone(request)
            self.assertEqual(request['estado'], 'pending_assignment')
            self.assertGreater(request['inicio'], now.isoformat())
            self.assertEqual(conn.execute("SELECT count(*) FROM reservas").fetchone()[0], 0)

        self.navegar_cliente('Mis reservas')
        self.app.text_input(key=f"piloto_motivo_empresa_{request['id']}").set_value('Cambio de planes')
        self.pulsar('Cancelar solicitud')
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT estado FROM solicitudes_reserva WHERE id=?", (request['id'],)).fetchone()[0], 'cancelled')
            self.assertEqual(conn.execute("SELECT count(*) FROM reservas").fetchone()[0], 0)
        self.assertEqual(len(self.app.exception), 0)

    def test_admin_ui_creates_and_activates_company_convenio(self):
        from datetime import date, timedelta

        crear_usuario('Admin', 'admin_convenios', self.clave, 'administrador', path=self.db)
        self.entrar('admin_convenios')
        self.navegar_admin('Empresas y convenios · B2B')
        next(t for t in self.app.text_input if t.label == 'Nombre de la empresa').set_value('Empresa UI')
        self.pulsar('Crear empresa')
        with conexion(self.db) as conn:
            company = conn.execute("SELECT id FROM empresas WHERE nombre='Empresa UI'").fetchone()
        self.assertIsNotNone(company)

        next(t for t in self.app.text_input if t.label == 'Nombre del convenio').set_value('Convenio UI')
        next(t for t in self.app.date_input if t.key == 'admin_convenio_desde').set_value(date.today())
        next(t for t in self.app.date_input if t.key == 'admin_convenio_hasta').set_value(date.today() + timedelta(days=30))
        next(t for t in self.app.text_area if t.label == 'Condiciones acordadas').set_value('Acceso sujeto a autorización y disponibilidad')
        self.pulsar('Crear borrador')
        with conexion(self.db) as conn:
            agreement = conn.execute(
                "SELECT id,estado,empresa_id FROM convenios WHERE nombre='Convenio UI'",
            ).fetchone()
        self.assertIsNotNone(agreement)
        self.assertEqual(agreement['estado'], 'borrador')
        self.assertEqual(agreement['empresa_id'], company['id'])

        self.app.selectbox(key=f"admin_convenio_accion_{agreement['id']}").set_value('activar').run()
        self.pulsar('Aplicar cambio de estado')
        with conexion(self.db) as conn:
            self.assertEqual(
                conn.execute("SELECT estado FROM convenios WHERE id=?", (agreement['id'],)).fetchone()[0],
                'vigente',
            )
        self.assertEqual(len(self.app.exception), 0)

    def test_admin_ui_assigns_reservation_and_validates_active_access(self):
        import json
        from datetime import datetime, timedelta

        from src.administrador_convenios import registrar_confirmacion_empresa
        from src.cliente import registrar_conductor, registrar_vehiculo, solicitar_reserva
        from src.propietario import registrar_estacionamiento
        from src.propietario_b2b import configurar_participacion_corporativa

        admin_id = crear_usuario('Admin', 'admin_operaciones', self.clave, 'administrador', path=self.db)
        client_id = crear_usuario('Empresa cliente', 'cliente_operaciones', self.clave, 'cliente', path=self.db)
        owner_user_id = crear_usuario('Propietario', 'owner_operaciones', self.clave, 'propietario', path=self.db)
        now = datetime.now().replace(microsecond=0)
        now_s = now.isoformat()
        with conexion(self.db, escritura=True) as conn:
            company_id = conn.execute(
                "INSERT INTO empresas(nombre,estado,creado_en) VALUES('Empresa operaciones','activa',?)",
                (now_s,),
            ).lastrowid
            agreement_id = conn.execute(
                """INSERT INTO convenios
                   (empresa_id,nombre,vigente_desde,vigente_hasta,estado,cupo_maximo,condiciones,creado_en,actualizado_en)
                   VALUES(?,?,?,?,'vigente',20,'',?,?)""",
                (company_id, 'Convenio operaciones', (now - timedelta(days=2)).isoformat(),
                 (now + timedelta(days=90)).isoformat(), now_s, now_s),
            ).lastrowid
            owner_id = conn.execute(
                "SELECT id FROM propietarios WHERE usuario_id=?", (owner_user_id,),
            ).fetchone()[0]

        driver = registrar_conductor(client_id, 'Conductor UI', path=self.db, ahora=now,
                                     idempotency_key='ui-driver')
        vehicle = registrar_vehiculo(client_id, 'AB123CD', path=self.db, ahora=now,
                                     idempotency_key='ui-vehicle')
        with conexion(self.db, escritura=True) as conn:
            auth_id = conn.execute(
                """INSERT INTO autorizaciones_empresa
                   (convenio_id,conductor_id,vehiculo_id,estado,referencia_externa,registrado_por,
                    valido_desde,valido_hasta,creado_en,actualizado_en)
                   VALUES(?,?,?,'pending',NULL,?,?,NULL,?,?)""",
                (agreement_id, driver['id'], vehicle['id'], client_id,
                 (now - timedelta(days=1)).isoformat(), now_s, now_s),
            ).lastrowid
        registrar_confirmacion_empresa(
            admin_id, auth_id, 'active', 'EXT-UI-001',
            (now - timedelta(days=1)).isoformat(),
            path=self.db, ahora=now, idempotency_key='ui-auth-confirm',
        )

        register_estacionamiento = registrar_estacionamiento
        for space in ('B2B-UI-1', 'B2B-UI-ACCESS'):
            register_estacionamiento(owner_id, space, 'Sector B', path=self.db, ahora=now)
            configurar_participacion_corporativa(
                owner_user_id, space, 'activa', 'Oferta voluntaria', path=self.db,
                ahora=now, idempotency_key=f'ui-participation-{space}',
            )

        future_start = datetime.combine((now + timedelta(days=1)).date(), datetime.min.time()).replace(hour=10)
        future_end = future_start + timedelta(minutes=30)
        solicitud = solicitar_reserva(
            client_id, agreement_id, driver['id'], vehicle['id'], future_start, future_end,
            path=self.db, ahora=now, idempotency_key='ui-reservation-request',
        )
        with conexion(self.db, escritura=True) as conn:
            conn.executemany(
                "INSERT INTO disponibilidad(estacionamiento_id,inicio,disponible) VALUES(?,?,1)",
                [('B2B-UI-1', future_start.isoformat(),),
                 ('B2B-UI-1', (future_start + timedelta(minutes=30)).isoformat(),)],
            )

        self.entrar('admin_operaciones')
        self.navegar_admin('Asignaciones')
        self.pulsar('Continuar')
        self.pulsar('Revisar asignación')
        self.pulsar('Revisar y confirmar')
        self.pulsar('Ejecutar asignación')
        with conexion(self.db) as conn:
            assigned = conn.execute(
                "SELECT id,estacionamiento_id,estado FROM reservas WHERE solicitud_id=?",
                (solicitud['id'],),
            ).fetchone()
        self.assertIsNotNone(assigned)
        self.assertEqual(assigned['estado'], 'vigente')
        self.assertEqual(assigned['estacionamiento_id'], 'B2B-UI-1')
        with conexion(self.db, escritura=True) as conn:
            conn.execute(
                "INSERT INTO disponibilidad(estacionamiento_id,inicio,disponible) VALUES('B2B-UI-ACCESS',?,1)",
                (future_start.isoformat(),),
            )
        self.app.run()
        reassignment_select = next(s for s in self.app.selectbox if s.label == 'Reserva')
        reassignment_select.set_value(assigned['id'])
        self.pulsar('Continuar')
        next(t for t in self.app.text_input if t.label == 'Motivo de contingencia').set_value('Contingencia de demostración')
        self.pulsar('Consultar alternativas')
        destination_select = next(s for s in self.app.selectbox if s.label == 'Alternativas compatibles')
        destination_select.set_value('B2B-UI-ACCESS')
        self.pulsar('Revisar reasignación')
        self.pulsar('Confirmar reasignación')
        self.assertEqual(self.app.session_state['admin_reassign_step'], 1)
        with conexion(self.db) as conn:
            current_space = conn.execute("SELECT estacionamiento_id FROM reservas WHERE id=?", (assigned['id'],)).fetchone()[0]
        self.assertEqual(current_space, 'B2B-UI-ACCESS', [e.value for e in self.app.error])

        access_start = now - timedelta(minutes=30)
        access_end = now + timedelta(minutes=30)
        created = now - timedelta(days=1)
        with conexion(self.db, escritura=True) as conn:
            access_request_id = conn.execute(
                """INSERT INTO solicitudes_reserva
                   (cliente_usuario_id,convenio_id,conductor_id,vehiculo_id,autorizacion_id,
                    inicio,termino,estado,monto,tarifa_bloque,creada_en,actualizada_en)
                   VALUES(?,?,?,?,?,?,?,'confirmed',1000,?,?,?)""",
                (client_id, agreement_id, driver['id'], vehicle['id'], auth_id,
                 access_start.isoformat(), access_end.isoformat(), json.dumps({"monto_es_cobro": False}),
                 created.isoformat(), created.isoformat()),
            ).lastrowid
            access_reservation_id = conn.execute(
                """INSERT INTO reservas
                   (cliente,estacionamiento_id,inicio,termino,estado,monto,solicitud_id)
                   VALUES('Empresa operaciones','B2B-UI-ACCESS',?,?, 'vigente',1000,?)""",
                (access_start.isoformat(), access_end.isoformat(), access_request_id),
            ).lastrowid
            conn.execute(
                """INSERT INTO asignaciones_reserva
                   (reserva_id,estacionamiento_id,inicio,termino,asignado_en,actor_usuario_id,motivo)
                   VALUES(?,?,?,?,?,?,?)""",
                (access_reservation_id, 'B2B-UI-ACCESS', access_start.isoformat(),
                 access_end.isoformat(), created.isoformat(), admin_id, 'Fixture de acceso'),
            )

        self.navegar_admin('Validar acceso')
        reservation_select = next(s for s in self.app.selectbox if s.label == 'Reserva B2B para validar')
        reservation_select.set_value(access_reservation_id).run()
        next(n for n in self.app.number_input if n.label == 'ID del conductor presentado').set_value(driver['id'])
        next(t for t in self.app.text_input if t.label == 'Patente presentada').set_value('AB 123 CD')
        self.pulsar('Validar ingreso')
        with conexion(self.db) as conn:
            access = conn.execute(
                "SELECT resultado,motivo FROM validaciones_acceso WHERE reserva_id=?",
                (access_reservation_id,),
            ).fetchone()
            self.assertEqual(access['resultado'], 'allowed')
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(len(self.app.exception), 0)

    def test_sesion_reconsulta_rol_y_cuenta_eliminada(self):
        uid = crear_usuario('Guillermo', 'guille', self.clave, path=self.db)
        self.entrar('guille')
        with conexion(self.db, escritura=True) as conn:
            conn.execute("UPDATE usuarios SET rol = 'cliente' WHERE id = ?", (uid,))
        self.app.run()
        self.navegar_cliente('Vehículos y conductores')
        self.assertTrue(any(t.value == 'Vehículos y conductores' for t in self.app.title))
        with conexion(self.db, escritura=True) as conn:
            conn.execute('DELETE FROM propietarios WHERE usuario_id = ?', (uid,))
            conn.execute('DELETE FROM usuarios WHERE id = ?', (uid,))
        self.app.run()
        self.assertNotIn('usuario_id', self.app.session_state)
        self.assertEqual(len(self.app.exception), 0)
        self.assertTrue(any(b.label == 'Ingresar' for b in self.app.button))


if __name__ == '__main__':
    unittest.main()
