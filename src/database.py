"""Persistencia local compartida. Fechas ISO sin zona: hora local del prototipo."""

from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "estacionamientos.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL CHECK(length(trim(nombre)) > 0),
    nombre_usuario TEXT NOT NULL COLLATE NOCASE UNIQUE
        CHECK(length(trim(nombre_usuario)) > 0),
    password_hash TEXT NOT NULL CHECK(length(password_hash) > 0),
    rol TEXT NOT NULL CHECK(rol IN ('propietario', 'cliente', 'administrador'))
);
CREATE TABLE IF NOT EXISTS propietarios (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL CHECK(length(trim(nombre)) > 0)
);
CREATE TABLE IF NOT EXISTS estacionamientos (
    identificador TEXT PRIMARY KEY COLLATE NOCASE,
    propietario_id INTEGER NOT NULL REFERENCES propietarios(id),
    ubicacion TEXT NOT NULL CHECK(length(trim(ubicacion)) > 0),
    tipo TEXT NOT NULL CHECK(tipo IN ('Estándar', 'Accesible')),
    creado_en TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS disponibilidad (
    estacionamiento_id TEXT NOT NULL REFERENCES estacionamientos(identificador),
    inicio TEXT NOT NULL,
    disponible INTEGER NOT NULL CHECK(disponible IN (0, 1)),
    PRIMARY KEY (estacionamiento_id, inicio)
);
CREATE TABLE IF NOT EXISTS reservas (
    id INTEGER PRIMARY KEY,
    cliente TEXT NOT NULL CHECK(length(trim(cliente)) > 0),
    estacionamiento_id TEXT NOT NULL REFERENCES estacionamientos(identificador),
    inicio TEXT NOT NULL,
    termino TEXT NOT NULL CHECK(termino > inicio),
    estado TEXT NOT NULL DEFAULT 'vigente'
        CHECK(estado IN ('vigente', 'cancelada', 'finalizada')),
    monto INTEGER NOT NULL CHECK(monto >= 0)
);
CREATE INDEX IF NOT EXISTS reservas_periodo
    ON reservas(estacionamiento_id, estado, inicio, termino);
CREATE TABLE IF NOT EXISTS historial (
    id INTEGER PRIMARY KEY,
    fecha TEXT NOT NULL,
    propietario_id INTEGER NOT NULL REFERENCES propietarios(id),
    accion TEXT NOT NULL,
    estacionamiento_id TEXT NOT NULL REFERENCES estacionamientos(identificador),
    destino_id TEXT REFERENCES estacionamientos(identificador),
    reserva_id INTEGER REFERENCES reservas(id),
    inicio TEXT,
    termino TEXT,
    detalle TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reembolsos (
    id INTEGER PRIMARY KEY,
    reserva_id INTEGER NOT NULL UNIQUE REFERENCES reservas(id),
    fecha TEXT NOT NULL,
    monto INTEGER NOT NULL CHECK(monto >= 0),
    motivo TEXT NOT NULL
);
"""


@contextmanager
def conexion(path=DEFAULT_DB, *, escritura=False):
    """Una transacción por operación; serializa escrituras y cierra siempre."""
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        if escritura:
            conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


CORPORATE_DDL = (
"CREATE TABLE empresas (id INTEGER PRIMARY KEY, nombre TEXT NOT NULL UNIQUE CHECK(length(trim(nombre))>0), estado TEXT NOT NULL DEFAULT 'activa' CHECK(estado IN ('activa','suspendida')), creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)",
"CREATE TABLE convenios (id INTEGER PRIMARY KEY, empresa_id INTEGER NOT NULL REFERENCES empresas(id), nombre TEXT NOT NULL CHECK(length(trim(nombre))>0), vigente_desde TEXT NOT NULL, vigente_hasta TEXT NOT NULL CHECK(vigente_hasta>vigente_desde), estado TEXT NOT NULL CHECK(estado IN ('borrador','vigente','suspendido','cancelado')), cupo_maximo INTEGER NOT NULL CHECK(cupo_maximo>0), condiciones TEXT NOT NULL, creado_en TEXT NOT NULL, actualizado_en TEXT NOT NULL, UNIQUE(id,empresa_id))",
"CREATE TABLE participacion_corporativa (id INTEGER PRIMARY KEY, estacionamiento_id TEXT NOT NULL UNIQUE REFERENCES estacionamientos(identificador), estado TEXT NOT NULL CHECK(estado IN ('activa','inactiva')), condiciones TEXT NOT NULL, creado_en TEXT NOT NULL, actualizado_en TEXT NOT NULL, actor_usuario_id INTEGER NOT NULL REFERENCES usuarios(id))",
"CREATE TABLE conductores (id INTEGER PRIMARY KEY, cliente_usuario_id INTEGER NOT NULL REFERENCES usuarios(id), nombre TEXT NOT NULL CHECK(length(trim(nombre))>0), estado TEXT NOT NULL CHECK(estado IN ('activo','inactivo')), creado_en TEXT NOT NULL, UNIQUE(id,cliente_usuario_id))",
"CREATE TABLE vehiculos (id INTEGER PRIMARY KEY, cliente_usuario_id INTEGER NOT NULL REFERENCES usuarios(id), patente TEXT NOT NULL CHECK(length(trim(patente))>0 AND patente=upper(replace(trim(patente),' ',''))), estado TEXT NOT NULL CHECK(estado IN ('activo','inactivo')), creado_en TEXT NOT NULL, UNIQUE(id,cliente_usuario_id), UNIQUE(cliente_usuario_id,patente))",
"CREATE TABLE autorizaciones_empresa (id INTEGER PRIMARY KEY, convenio_id INTEGER NOT NULL REFERENCES convenios(id), conductor_id INTEGER NOT NULL REFERENCES conductores(id), vehiculo_id INTEGER NOT NULL REFERENCES vehiculos(id), estado TEXT NOT NULL CHECK(estado IN ('pending','active','rejected','revoked','expired')), referencia_externa TEXT, registrado_por INTEGER NOT NULL REFERENCES usuarios(id), valido_desde TEXT NOT NULL, valido_hasta TEXT CHECK(valido_hasta IS NULL OR valido_hasta>valido_desde), creado_en TEXT NOT NULL, actualizado_en TEXT NOT NULL, UNIQUE(id,convenio_id,conductor_id,vehiculo_id))",
"CREATE TABLE solicitudes_reserva (id INTEGER PRIMARY KEY, cliente_usuario_id INTEGER NOT NULL REFERENCES usuarios(id), convenio_id INTEGER NOT NULL REFERENCES convenios(id), conductor_id INTEGER NOT NULL, vehiculo_id INTEGER NOT NULL, autorizacion_id INTEGER NOT NULL, inicio TEXT NOT NULL, termino TEXT NOT NULL CHECK(termino>inicio), estado TEXT NOT NULL CHECK(estado IN ('pending_assignment','confirmed','rejected','cancelled','completed')), monto INTEGER NOT NULL CHECK(monto>=0), tarifa_bloque TEXT NOT NULL, creada_en TEXT NOT NULL, actualizada_en TEXT NOT NULL, FOREIGN KEY(conductor_id,cliente_usuario_id) REFERENCES conductores(id,cliente_usuario_id), FOREIGN KEY(vehiculo_id,cliente_usuario_id) REFERENCES vehiculos(id,cliente_usuario_id), FOREIGN KEY(autorizacion_id,convenio_id,conductor_id,vehiculo_id) REFERENCES autorizaciones_empresa(id,convenio_id,conductor_id,vehiculo_id))",
"CREATE TABLE asignaciones_reserva (id INTEGER PRIMARY KEY, reserva_id INTEGER NOT NULL REFERENCES reservas(id), estacionamiento_id TEXT NOT NULL REFERENCES estacionamientos(identificador), inicio TEXT NOT NULL, termino TEXT NOT NULL CHECK(termino>inicio), asignado_en TEXT NOT NULL, fin_reasignacion TEXT, actor_usuario_id INTEGER NOT NULL REFERENCES usuarios(id), motivo TEXT)",
"CREATE UNIQUE INDEX uq_asignacion_activa ON asignaciones_reserva(reserva_id) WHERE fin_reasignacion IS NULL",
"CREATE INDEX ix_asignaciones_periodo ON asignaciones_reserva(estacionamiento_id,inicio,termino)",
"CREATE TABLE eventos_oferta (id INTEGER PRIMARY KEY, estacionamiento_id TEXT NOT NULL REFERENCES estacionamientos(identificador), inicio TEXT NOT NULL, termino TEXT NOT NULL CHECK(termino>inicio), ofrecido INTEGER NOT NULL CHECK(ofrecido IN (0,1)), registrado_en TEXT NOT NULL, actor_usuario_id INTEGER NOT NULL REFERENCES usuarios(id), origen_operacion TEXT NOT NULL)",
"CREATE INDEX ix_eventos_oferta_reconstruccion ON eventos_oferta(estacionamiento_id,registrado_en,inicio,termino)",
"CREATE TABLE validaciones_acceso (id INTEGER PRIMARY KEY, reserva_id INTEGER NOT NULL REFERENCES reservas(id), conductor_id INTEGER NOT NULL REFERENCES conductores(id), vehiculo_id INTEGER NOT NULL REFERENCES vehiculos(id), patente_presentada TEXT NOT NULL, resultado TEXT NOT NULL CHECK(resultado IN ('allowed','denied')), actor_usuario_id INTEGER REFERENCES usuarios(id), admin_user_id INTEGER REFERENCES usuarios(id), registrado_en TEXT NOT NULL, motivo TEXT)",
"CREATE TABLE eventos_operacion (id INTEGER PRIMARY KEY, entity_type TEXT NOT NULL, entity_id TEXT NOT NULL, evento TEXT NOT NULL, actor_usuario_id INTEGER REFERENCES usuarios(id), estado_anterior TEXT, estado_nuevo TEXT, registrado_en TEXT NOT NULL, payload TEXT NOT NULL)",
"CREATE TABLE idempotencia_operacion (id INTEGER PRIMARY KEY, clave TEXT NOT NULL UNIQUE, actor_usuario_id INTEGER NOT NULL REFERENCES usuarios(id), operation_name TEXT NOT NULL, payload_hash TEXT NOT NULL, result_reference TEXT, result_data TEXT NOT NULL, creado_en TEXT NOT NULL)",
)

PARTICULAR_DDL = (
    "CREATE TABLE solicitudes_particulares (id INTEGER PRIMARY KEY, modalidad TEXT NOT NULL DEFAULT 'particular' CHECK(modalidad='particular'), cliente_usuario_id INTEGER NOT NULL REFERENCES usuarios(id), vehiculo_id INTEGER NOT NULL, inicio TEXT NOT NULL, termino TEXT NOT NULL CHECK(termino>inicio), estado TEXT NOT NULL CHECK(estado IN ('pending_assignment','confirmed','rejected','cancelled','completed')), monto INTEGER NOT NULL CHECK(monto>=0), tarifa_bloque TEXT NOT NULL, creada_en TEXT NOT NULL, actualizada_en TEXT NOT NULL, FOREIGN KEY(vehiculo_id,cliente_usuario_id) REFERENCES vehiculos(id,cliente_usuario_id))",
    "CREATE INDEX ix_solicitudes_particulares_cliente ON solicitudes_particulares(cliente_usuario_id,creada_en)",
    "CREATE TABLE validaciones_acceso_particular (id INTEGER PRIMARY KEY, reserva_id INTEGER NOT NULL REFERENCES reservas(id), vehiculo_id INTEGER NOT NULL REFERENCES vehiculos(id), patente_presentada TEXT NOT NULL, resultado TEXT NOT NULL CHECK(resultado IN ('allowed','denied')), actor_usuario_id INTEGER NOT NULL REFERENCES usuarios(id), registrado_en TEXT NOT NULL, motivo TEXT NOT NULL)",
    "CREATE UNIQUE INDEX uq_reserva_solicitud_particular ON reservas(solicitud_particular_id) WHERE solicitud_particular_id IS NOT NULL",
)


_CORPORATE_COLUMNS = {
    "empresas": {"id", "nombre", "estado", "creado_en"},
    "convenios": {"id", "empresa_id", "vigente_desde", "vigente_hasta", "estado", "cupo_maximo", "condiciones"},
    "participacion_corporativa": {"estacionamiento_id", "estado", "condiciones", "actor_usuario_id"},
    "conductores": {"id", "cliente_usuario_id", "nombre", "estado"},
    "vehiculos": {"id", "cliente_usuario_id", "patente", "estado"},
    "autorizaciones_empresa": {"id", "convenio_id", "conductor_id", "vehiculo_id", "estado", "registrado_por"},
    "solicitudes_reserva": {"id", "cliente_usuario_id", "convenio_id", "conductor_id", "vehiculo_id", "autorizacion_id", "inicio", "termino", "estado", "monto"},
    "asignaciones_reserva": {"id", "reserva_id", "estacionamiento_id", "inicio", "termino", "fin_reasignacion"},
    "eventos_oferta": {"id", "estacionamiento_id", "inicio", "termino", "ofrecido", "registrado_en"},
    "validaciones_acceso": {"id", "reserva_id", "conductor_id", "vehiculo_id", "resultado", "registrado_en"},
    "eventos_operacion": {"id", "entity_type", "entity_id", "evento", "registrado_en"},
    "idempotencia_operacion": {"id", "clave", "actor_usuario_id", "operation_name", "payload_hash"},
}


def _migracion_corporativa_aplicada(conn):
    version_columns = {row["name"] for row in conn.execute("PRAGMA table_info(schema_migrations)")}
    if not {"version", "applied_at"} <= version_columns:
        return False
    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version = 1").fetchone():
        return False
    for table, required in _CORPORATE_COLUMNS.items():
        actual = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        if not required <= actual:
            return False
    reservation_columns = {row["name"] for row in conn.execute("PRAGMA table_info(reservas)")}
    if "solicitud_id" not in reservation_columns:
        return False
    indexes = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    return {"uq_reserva_solicitud", "uq_asignacion_activa"} <= indexes


def _migracion_particular_aplicada(conn):
    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version=2").fetchone():
        return False
    tables = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "solicitudes_particulares" not in tables:
        return False
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(reservas)")}
    indexes = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    return (
        "solicitud_particular_id" in columns
        and "uq_reserva_solicitud_particular" in indexes
        and "validaciones_acceso_particular" in tables
    )


def inicializar(path=DEFAULT_DB):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    needs_migration = path.exists() and path.stat().st_size > 0
    if needs_migration:
        with closing(sqlite3.connect(path)) as probe, probe:
            probe.row_factory = sqlite3.Row
            applied = _migracion_corporativa_aplicada(probe)
        if not applied:
            backup = path.with_name(f'{path.stem}.pre-migration-1{path.suffix}')
            if not backup.exists():
                src = sqlite3.connect(path)
                dst = sqlite3.connect(backup)
                try:
                    src.backup(dst)
                finally:
                    dst.close(); src.close()
    with conexion(path, escritura=True) as conn:
        # Existing owner schema is preserved; each DDL executes inside this transaction.
        for statement in SCHEMA.split(';'):
            if statement.strip():
                conn.execute(statement)
        columnas = {fila['name'] for fila in conn.execute('PRAGMA table_info(propietarios)')}
        if 'usuario_id' not in columnas:
            conn.execute('ALTER TABLE propietarios ADD COLUMN usuario_id INTEGER REFERENCES usuarios(id)')
        conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS propietario_usuario_unico ON propietarios(usuario_id)')
        conn.executemany('INSERT OR IGNORE INTO propietarios(id, nombre) VALUES (?, ?)', [(1, 'Propietario 1'), (2, 'Propietario de prueba')])
        conn.execute('CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)')
        if not _migracion_corporativa_aplicada(conn):
            for statement in CORPORATE_DDL:
                conn.execute(statement)
            columnas_reserva = {fila['name'] for fila in conn.execute('PRAGMA table_info(reservas)')}
            if 'solicitud_id' not in columnas_reserva:
                conn.execute('ALTER TABLE reservas ADD COLUMN solicitud_id INTEGER REFERENCES solicitudes_reserva(id)')
            conn.execute('CREATE UNIQUE INDEX uq_reserva_solicitud ON reservas(solicitud_id) WHERE solicitud_id IS NOT NULL')
            conn.execute('INSERT INTO schema_migrations(version,applied_at) VALUES(1,?)', (datetime.now().isoformat(timespec='seconds'),))
        if not _migracion_particular_aplicada(conn):
            for statement in PARTICULAR_DDL[:3]:
                conn.execute(statement)
            columnas_reserva = {fila['name'] for fila in conn.execute('PRAGMA table_info(reservas)')}
            if 'solicitud_particular_id' not in columnas_reserva:
                conn.execute('ALTER TABLE reservas ADD COLUMN solicitud_particular_id INTEGER REFERENCES solicitudes_particulares(id)')
            conn.execute(PARTICULAR_DDL[3])
            conn.execute('INSERT INTO schema_migrations(version,applied_at) VALUES(2,?)', (datetime.now().isoformat(timespec='seconds'),))


def listar_propietarios(path=DEFAULT_DB):
    with conexion(path) as conn:
        return [dict(row) for row in conn.execute("SELECT * FROM propietarios ORDER BY id")]


def listar_estacionamientos(propietario_id, path=DEFAULT_DB):
    with conexion(path) as conn:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM estacionamientos WHERE propietario_id = ? ORDER BY identificador",
            (propietario_id,),
        )]


def consultar_propietario(propietario_id, path=DEFAULT_DB):
    """Lecturas acotadas a los espacios del propietario seleccionado."""
    with conexion(path) as conn:
        periodos = conn.execute(
            """SELECT d.estacionamiento_id, d.inicio, d.disponible
               FROM disponibilidad d JOIN estacionamientos e
                 ON e.identificador = d.estacionamiento_id
               WHERE e.propietario_id = ? ORDER BY d.inicio, d.estacionamiento_id""",
            (propietario_id,),
        ).fetchall()
        reservas = conn.execute(
            """SELECT r.* FROM reservas r JOIN estacionamientos e
                 ON e.identificador = r.estacionamiento_id
               WHERE e.propietario_id = ? ORDER BY r.inicio""",
            (propietario_id,),
        ).fetchall()
        historial = conn.execute(
            """SELECT h.*, r.monto AS reembolso FROM historial h
               LEFT JOIN reembolsos r ON r.reserva_id = h.reserva_id
                 AND h.accion = 'cancelar_reserva'
               WHERE h.propietario_id = ? ORDER BY h.id DESC""",
            (propietario_id,),
        ).fetchall()
    return {
        "periodos": [dict(row) for row in periodos],
        "reservas": [dict(row) for row in reservas],
        "historial": [dict(row) for row in historial],
    }
