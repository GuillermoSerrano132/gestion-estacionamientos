"""Persistencia local compartida. Fechas ISO sin zona: hora local del prototipo."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3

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


def inicializar(path=DEFAULT_DB):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with conexion(path) as conn:
        conn.executescript(SCHEMA)
        # Migración compatible con bases anteriores: conserva los propietarios
        # sin atribuir sus espacios a una cuenta hasta vincularlos explícitamente.
        columnas = {fila["name"] for fila in conn.execute("PRAGMA table_info(propietarios)")}
        if "usuario_id" not in columnas:
            conn.execute("ALTER TABLE propietarios ADD COLUMN usuario_id INTEGER REFERENCES usuarios(id)")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS propietario_usuario_unico ON propietarios(usuario_id)")
        # Identidades ficticias para el selector; no son cuentas de acceso.
        conn.executemany(
            "INSERT OR IGNORE INTO propietarios(id, nombre) VALUES (?, ?)",
            [(1, "Propietario 1"), (2, "Propietario de prueba")],
        )
        # Anonimizar también la identidad de demostración de bases ya creadas.
        conn.execute(
            "UPDATE propietarios SET nombre = 'Propietario 1' WHERE id = 1 AND nombre = ?",
            ("Benjamin Zamora",),
        )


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
