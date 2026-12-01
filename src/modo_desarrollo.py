"""Opt-in local y designación de cuentas en una SQLite separada, sin credenciales extra."""
from contextlib import closing
import hmac
from ipaddress import ip_address
import json
import os
from pathlib import Path
import secrets
import sqlite3
from urllib.parse import urlsplit

from src.database import DEFAULT_DB, conexion, inicializar
from src.usuarios import _datos_alta, _insertar_cuenta

FLAG = 'ESTACIONAMIENTOS_DESARROLLO'
_TABLA = 'cuentas_desarrollo'
_LLAVE_SESION = secrets.token_bytes(32)
_DDL = f'''CREATE TABLE {_TABLA} (
    usuario_id INTEGER PRIMARY KEY REFERENCES usuarios(id) ON DELETE CASCADE,
    nombre_usuario TEXT NOT NULL,
    rol TEXT NOT NULL CHECK(rol IN ('cliente','propietario','administrador'))
)'''


def _ruta_separada(path):
    path = Path(path).expanduser().resolve()
    if path == DEFAULT_DB.resolve() or (path.exists() and DEFAULT_DB.exists() and path.samefile(DEFAULT_DB)):
        raise ValueError('Usa una base de desarrollo separada de la base operativa.')
    if not path.parent.is_dir():
        raise ValueError('El directorio para la base de desarrollo debe existir.')
    return path


def _marcada(path):
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as conn:
        return conn.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?", (_TABLA,)).fetchone() is not None


def preparar_base(path, *, nueva=False):
    """Marca solo una base nueva; nunca convierte una base existente en base de pruebas."""
    path = _ruta_separada(path)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        if nueva:
            raise FileExistsError(f'La base ya existe; no se sobrescribió: {path}') from None
        if not _marcada(path):
            raise ValueError('La base existente no fue preparada para Developer Mode. Elige una ruta nueva.') from None
    else:
        os.close(fd)
        inicializar(path)
        with conexion(path, escritura=True) as conn:
            conn.execute(_DDL)
    return path


def aprovisionar(path, rol, nombre, nombre_usuario, clave):
    """Alta y designación atómicas; repetir no cambia una cuenta ni su clave."""
    path = _ruta_separada(path)
    if not path.is_file() or not _marcada(path):
        raise ValueError('Primero prepara una base nueva para Developer Mode.')
    datos = _datos_alta(nombre, nombre_usuario, clave, rol)
    with conexion(path, escritura=True) as conn:
        fila = conn.execute('''SELECT u.id, u.rol, d.rol AS designacion,
                              d.nombre_usuario AS nombre_designado
                              FROM usuarios u LEFT JOIN cuentas_desarrollo d ON d.usuario_id=u.id
                              WHERE u.nombre_usuario=?''', (datos[1],)).fetchone()
        if fila:
            if fila['rol'] == fila['designacion'] == rol and fila['nombre_designado'] == datos[1]:
                return fila['id']
            raise ValueError('El usuario ya existe y no tiene la misma designación de prueba.')
        usuario_id = _insertar_cuenta(conn, *datos)
        conn.execute('INSERT INTO cuentas_desarrollo VALUES (?, ?, ?)', (usuario_id, datos[1], rol))
        return usuario_id


def cuentas_designadas(path, *, con_revision=False):
    path = _ruta_separada(path)
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        filas = conn.execute('''
            SELECT u.id, u.nombre_usuario, u.nombre, u.rol, u.password_hash, p.id AS propietario_id
            FROM cuentas_desarrollo d JOIN usuarios u ON u.id=d.usuario_id
            LEFT JOIN propietarios p ON p.usuario_id=u.id
            WHERE u.rol=d.rol AND u.nombre_usuario=d.nombre_usuario
              AND (u.rol <> 'propietario' OR p.id IS NOT NULL)
            ORDER BY u.rol, u.nombre_usuario
        ''').fetchall()
    cuentas = []
    for fila in filas:
        cuenta = {k: fila[k] for k in ('id', 'nombre_usuario', 'nombre', 'rol')}
        if con_revision:
            # Vincula la autorización a esta base, identidad y credencial sin retener el hash.
            datos = json.dumps([str(path), fila['id'], fila['nombre_usuario'], fila['rol'],
                                fila['propietario_id'], fila['password_hash']]).encode()
            cuenta['revision'] = hmac.digest(_LLAVE_SESION, datos, 'sha256').hex()
            cuenta['propietario_id'] = fila['propietario_id'] if fila['rol'] == 'propietario' else None
        cuentas.append(cuenta)
    return cuentas


def _loopback(host):
    if host == 'localhost':
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


def _url_local(url):
    parsed = urlsplit(url)
    return parsed.scheme in {'http', 'https'} and not parsed.username and not parsed.password and _loopback(parsed.hostname)


def permitido(path, *, flag, bind, url, headers, ip=None):
    """El bind del servidor es la barrera; contexto y cabeceras solo restringen más."""
    if flag != '1' or bind not in {'127.0.0.1', '::1'} or ip is not None or not url:
        return False
    try:
        if not _url_local(url):
            return False
        entradas = {key.lower(): value for key, value in headers.items()}
        if any(key.startswith(('x-forwarded-', 'x-original-')) or key in {'forwarded', 'via'}
               for key in entradas):
            return False
        if 'host' in entradas and not _url_local('http://' + entradas['host']):
            return False
        if 'origin' in entradas and not _url_local(entradas['origin']):
            return False
        return _marcada(_ruta_separada(path))
    except (OSError, ValueError, sqlite3.Error):
        return False
