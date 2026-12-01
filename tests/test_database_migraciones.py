import sqlite3
import tempfile
import unittest
from pathlib import Path
import gc
import warnings
from contextlib import closing

from src import database
from src.database import conexion, inicializar


class MigracionCorporativaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'parking.sqlite3'

    def test_migracion_crea_esquema_versionado_y_es_repetible(self):
        inicializar(self.db)
        inicializar(self.db)
        with conexion(self.db) as conn:
            version = conn.execute('SELECT max(version) FROM schema_migrations').fetchone()[0]
            self.assertGreaterEqual(version, 1)
            for tabla in ('empresas', 'convenios', 'participacion_corporativa', 'conductores', 'vehiculos',
                          'autorizaciones_empresa', 'solicitudes_reserva', 'asignaciones_reserva',
                          'eventos_oferta', 'validaciones_acceso', 'eventos_operacion', 'idempotencia_operacion'):
                self.assertIsNotNone(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tabla,)).fetchone())
            self.assertIn('solicitud_id', {r['name'] for r in conn.execute('PRAGMA table_info(reservas)')})
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_tuplas_compuestas_y_indice_parcial(self):
        inicializar(self.db)
        with conexion(self.db, escritura=True) as c:
            u1 = c.execute("INSERT INTO usuarios(nombre,nombre_usuario,password_hash,rol) VALUES('A','a','x','cliente')").lastrowid
            u2 = c.execute("INSERT INTO usuarios(nombre,nombre_usuario,password_hash,rol) VALUES('B','b','x','cliente')").lastrowid
            p = c.execute("INSERT INTO propietarios(nombre) VALUES('P')").lastrowid
            c.execute("INSERT INTO estacionamientos VALUES('E1',?,'L','Estándar','2030-01-01')", (p,))
            e = c.execute("INSERT INTO empresas(nombre,estado) VALUES('Corp','activa')").lastrowid
            cv = c.execute("INSERT INTO convenios(empresa_id,nombre,vigente_desde,vigente_hasta,estado,cupo_maximo,condiciones,creado_en,actualizado_en) VALUES(?, 'X','2030-01-01','2030-02-01','vigente',1,'','2030-01-01','2030-01-01')", (e,)).lastrowid
            d = c.execute("INSERT INTO conductores(cliente_usuario_id,nombre,estado,creado_en) VALUES(?, 'D','activo','2030')", (u1,)).lastrowid
            d2 = c.execute("INSERT INTO conductores(cliente_usuario_id,nombre,estado,creado_en) VALUES(?, 'D2','activo','2030')", (u2,)).lastrowid
            v = c.execute("INSERT INTO vehiculos(cliente_usuario_id,patente,estado,creado_en) VALUES(?, 'AB123CD','activo','2030')", (u1,)).lastrowid
            v2 = c.execute("INSERT INTO vehiculos(cliente_usuario_id,patente,estado,creado_en) VALUES(?, 'EF456GH','activo','2030')", (u2,)).lastrowid
            auth = c.execute("INSERT INTO autorizaciones_empresa(convenio_id,conductor_id,vehiculo_id,estado,registrado_por,valido_desde,creado_en,actualizado_en) VALUES(?,?,?,'active',?,'2030-01-01','2030-01-01','2030-01-01')", (cv,d,v,u2)).lastrowid
            auth2 = c.execute("INSERT INTO autorizaciones_empresa(convenio_id,conductor_id,vehiculo_id,estado,registrado_por,valido_desde,creado_en,actualizado_en) VALUES(?,?,?,'active',?,'2030-01-01','2030-01-01','2030-01-01')", (cv,d2,v2,u2)).lastrowid
            cols='cliente_usuario_id,convenio_id,conductor_id,vehiculo_id,autorizacion_id,inicio,termino,estado,monto,tarifa_bloque,creada_en,actualizada_en'
            vals=(u1,cv,d,v,auth,'2030-01-02','2030-01-03','pending_assignment',100,'{}','2030-01-01','2030-01-01')
            c.execute(f'INSERT INTO solicitudes_reserva({cols}) VALUES({",".join("?" for _ in vals)})', vals)
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute(f'INSERT INTO solicitudes_reserva({cols}) VALUES({",".join("?" for _ in vals)})', (u1,cv,d,v,auth2,*vals[5:]))
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute(f'INSERT INTO solicitudes_reserva({cols}) VALUES({",".join("?" for _ in vals)})', (u2,*vals[1:]))
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute("INSERT INTO empresas(nombre,estado) VALUES('Bad','unknown')")
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute("INSERT INTO convenios(empresa_id,nombre,vigente_desde,vigente_hasta,estado,cupo_maximo,condiciones,creado_en,actualizado_en) VALUES(?, 'Bad','2030-02-01','2030-01-01','vigente',1,'','2030','2030')", (e,))
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute(f'INSERT INTO solicitudes_reserva({cols}) VALUES({",".join("?" for _ in vals)})', (*vals[:7],'invalid',*vals[8:]))
            self.assertEqual(c.execute("SELECT count(*) FROM sqlite_master WHERE name='uq_reserva_solicitud'").fetchone()[0], 1)
            r = c.execute("INSERT INTO reservas(cliente,estacionamiento_id,inicio,termino,monto) VALUES('legacy','E1','2030-01-02','2030-01-03',0)").lastrowid
            c.execute("INSERT INTO reservas(cliente,estacionamiento_id,inicio,termino,monto) VALUES('legacy2','E1','2030-01-03','2030-01-04',0)")
            c.execute("INSERT INTO asignaciones_reserva(reserva_id,estacionamiento_id,inicio,termino,asignado_en,actor_usuario_id,motivo) VALUES(?,'E1','2030-01-02','2030-01-03','2030-01-01',?,'test')", (r,u1))
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute("INSERT INTO asignaciones_reserva(reserva_id,estacionamiento_id,inicio,termino,asignado_en,actor_usuario_id,motivo) VALUES(?,'E1','2030-01-02','2030-01-03','2030-01-01',?,'duplicate')", (r,u1))
            c.execute("INSERT INTO reservas(cliente,estacionamiento_id,inicio,termino,monto,solicitud_id) VALUES('one','E1','2030-01-02','2030-01-03',0,1)")
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute("INSERT INTO reservas(cliente,estacionamiento_id,inicio,termino,monto,solicitud_id) VALUES('two','E1','2030-01-02','2030-01-03',0,1)")

    def test_migracion_existente_respalda_archivo_previo(self):
        with conexion(self.db) as c:
            c.executescript(database.SCHEMA)
            c.execute('CREATE TABLE sentinel(value TEXT)')
            c.execute("INSERT INTO sentinel VALUES('old')")
            c.execute("INSERT INTO usuarios(id,nombre,nombre_usuario,password_hash,rol) VALUES(7,'Legacy','legacy','hash','cliente')")
            c.execute("INSERT INTO propietarios(id,nombre) VALUES(7,'Legacy owner')")
            c.execute("INSERT INTO estacionamientos(identificador,propietario_id,ubicacion,tipo,creado_en) VALUES('E07',7,'Nivel 7','Estándar','2030-01-01T00:00:00')")
            c.execute("INSERT INTO disponibilidad VALUES('E07','2030-01-02T09:00:00',1)")
            c.execute("INSERT INTO reservas(id,cliente,estacionamiento_id,inicio,termino,monto) VALUES(7,'Legacy client','E07','2030-01-02T09:00:00','2030-01-02T09:30:00',1000)")
            c.execute("INSERT INTO historial(id,fecha,propietario_id,accion,estacionamiento_id,reserva_id,detalle) VALUES(7,'2030-01-01T00:00:00',7,'legacy','E07',7,'kept')")
            c.execute("INSERT INTO reembolsos(id,reserva_id,fecha,monto,motivo) VALUES(7,7,'2030-01-01T00:00:00',0,'kept')")
        inicializar(self.db)
        backups=list(self.db.parent.glob(self.db.stem+'.pre-migration-1'+self.db.suffix))
        self.assertTrue(backups)
        with closing(sqlite3.connect(backups[0])) as c, c:
            self.assertEqual(c.execute('SELECT value FROM sentinel').fetchone()[0], 'old')
            self.assertEqual(c.execute('SELECT id FROM reservas WHERE id=7').fetchone()[0], 7)
        with conexion(self.db) as c:
            self.assertEqual(c.execute("SELECT nombre FROM propietarios WHERE id=7").fetchone()[0], 'Legacy owner')
            self.assertEqual(c.execute("SELECT disponible FROM disponibilidad WHERE estacionamiento_id='E07'").fetchone()[0], 1)
            self.assertEqual(c.execute("SELECT detalle FROM historial WHERE id=7").fetchone()[0], 'kept')
            self.assertEqual(c.execute("SELECT motivo FROM reembolsos WHERE id=7").fetchone()[0], 'kept')
            self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_inicializar_migracion_no_deja_conexion_sqlite_abierta(self):
        with conexion(self.db) as conn:
            conn.executescript(database.SCHEMA)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always', ResourceWarning)
            inicializar(self.db)
            gc.collect()
        leaked = [item for item in caught if issubclass(item.category, ResourceWarning)
                  and 'unclosed database' in str(item.message)]
        self.assertEqual(leaked, [])

    def test_migration_preserves_an_existing_owner_name_at_seed_id(self):
        legacy_name = 'Benjamin Zamora'
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.executescript(database.SCHEMA)
            conn.execute("INSERT INTO propietarios(id,nombre) VALUES(1,?)", (legacy_name,))
        inicializar(self.db)
        inicializar(self.db)
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT nombre FROM propietarios WHERE id=1").fetchone()[0], legacy_name)

    def test_error_ddl_revierte_toda_migracion(self):
        from unittest.mock import patch
        import src.database as database
        with patch.object(database, 'CORPORATE_DDL', database.CORPORATE_DDL + ('CREATE TABLE broken (',)):
            with self.assertRaises(sqlite3.Error):
                inicializar(self.db)
        with closing(sqlite3.connect(self.db)) as c, c:
            self.assertIsNone(c.execute("SELECT 1 FROM sqlite_master WHERE name='empresas'").fetchone())

    def test_version_marcada_con_esquema_incompleto_se_respalda_y_no_se_acepta(self):
        with closing(sqlite3.connect(self.db)) as c, c:
            c.executescript(database.SCHEMA)
            c.execute('CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)')
            c.execute("INSERT INTO schema_migrations VALUES(1,'2030-01-01T00:00:00')")
            c.execute('CREATE TABLE empresas(id INTEGER PRIMARY KEY, nombre TEXT)')
            c.execute("INSERT INTO empresas VALUES(1,'Legacy partial')")
        with self.assertRaises(sqlite3.OperationalError):
            inicializar(self.db)
        backup = self.db.with_name(self.db.stem + '.pre-migration-1' + self.db.suffix)
        self.assertTrue(backup.exists())
        with closing(sqlite3.connect(backup)) as c, c:
            self.assertEqual(c.execute('SELECT nombre FROM empresas').fetchone()[0], 'Legacy partial')


if __name__ == '__main__':
    unittest.main()
