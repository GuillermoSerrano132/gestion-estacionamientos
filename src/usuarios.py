"""Cuentas del prototipo, independientes de la interfaz.

crear_usuario es una operación de aprovisionamiento de confianza: la
pantalla pública no debe permitir elegir el rol administrador libremente.
"""

import hashlib
import hmac
import re
import secrets

from src.database import DEFAULT_DB, conexion

ROLES = ('propietario', 'cliente', 'administrador')
ITERACIONES = 600_000


class UsuarioError(ValueError):
    """Datos de cuenta inválidos."""


def _nombre_usuario(valor):
    if not isinstance(valor, str):
        raise UsuarioError('Indica un nombre de usuario válido.')
    valor = valor.strip().lower()
    if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{2,39}', valor):
        raise UsuarioError('El usuario debe tener entre 3 y 40 letras, números, puntos, guiones o guiones bajos.')
    return valor


def _hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, ITERACIONES)
    return f'pbkdf2_sha256${ITERACIONES}${salt.hex()}${digest.hex()}'


def _verificar_password(password, guardado):
    try:
        algoritmo, vueltas, salt, digest = guardado.split('$')
        vueltas = int(vueltas)
        if algoritmo != 'pbkdf2_sha256' or vueltas != ITERACIONES:
            return False
        salt, digest = bytes.fromhex(salt), bytes.fromhex(digest)
        if len(salt) != 16 or len(digest) != 32:
            return False
        obtenido = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, vueltas)
        return hmac.compare_digest(obtenido, digest)
    except (ValueError, TypeError, AttributeError):
        return False


# Evita omitir el cálculo de contraseña cuando la cuenta no existe.
_HASH_AUSENTE = f'pbkdf2_sha256${ITERACIONES}$' + '00' * 16 + '$' + '00' * 32


def crear_usuario(nombre, nombre_usuario, password, rol='propietario', *, path=DEFAULT_DB):
    """Crea cuenta y, para propietario, perfil nuevo en una sola transacción.

    No reclama perfiles antiguos ni modifica sus estacionamientos.
    Devuelve el ID de la cuenta. La base debe estar inicializada.
    """
    alta = _datos_alta(nombre, nombre_usuario, password, rol)
    with conexion(path, escritura=True) as conn:
        return _insertar_cuenta(conn, *alta)


def _datos_alta(nombre, nombre_usuario, password, rol):
    nombre_usuario = _nombre_usuario(nombre_usuario)
    if not isinstance(nombre, str) or not 1 <= len(nombre.strip()) <= 100:
        raise UsuarioError('El nombre debe tener entre 1 y 100 caracteres.')
    if rol not in ROLES:
        raise UsuarioError('Selecciona un rol válido.')
    if not isinstance(password, str) or not 12 <= len(password) <= 128 or not password.strip():
        raise UsuarioError('La contraseña debe tener entre 12 y 128 caracteres y no estar vacía.')
    return nombre.strip(), nombre_usuario, _hash_password(password), rol


def _insertar_cuenta(conn, nombre, nombre_usuario, password_hash, rol):
    """Comparte el alta con operaciones internas que ya tienen una transacción."""
    if conn.execute('SELECT 1 FROM usuarios WHERE nombre_usuario = ?', (nombre_usuario,)).fetchone():
        raise UsuarioError('Ese nombre de usuario ya existe.')
    usuario_id = conn.execute(
        'INSERT INTO usuarios(nombre, nombre_usuario, password_hash, rol) VALUES (?, ?, ?, ?)',
        (nombre, nombre_usuario, password_hash, rol),
    ).lastrowid
    if rol == 'propietario':
        conn.execute('INSERT INTO propietarios(nombre, usuario_id) VALUES (?, ?)', (nombre, usuario_id))
    return usuario_id


def autenticar(nombre_usuario, password, *, path=DEFAULT_DB):
    """Devuelve identidad sin contraseña/hash, o None si las credenciales fallan.

    Verifica credenciales; la interfaz mantiene la sesión y comprueba el rol.
    """
    if not isinstance(password, str) or len(password) > 128:
        return None
    try:
        nombre_usuario = _nombre_usuario(nombre_usuario)
    except UsuarioError:
        _verificar_password(password, _HASH_AUSENTE)
        return None
    with conexion(path) as conn:
        fila = conn.execute('''
            SELECT u.*, p.id AS propietario_id FROM usuarios u
            LEFT JOIN propietarios p ON p.usuario_id = u.id
            WHERE u.nombre_usuario = ?
        ''', (nombre_usuario,)).fetchone()
    valida = _verificar_password(password, fila['password_hash'] if fila else _HASH_AUSENTE)
    if not valida or fila is None:
        return None
    if fila['rol'] == 'propietario' and fila['propietario_id'] is None:
        return None
    return {clave: fila[clave] for clave in ('id', 'nombre', 'nombre_usuario', 'rol')} | {
        'propietario_id': fila['propietario_id'] if fila['rol'] == 'propietario' else None,
    }


def obtener_usuario(usuario_id, *, path=DEFAULT_DB):
    """Relee la identidad de sesión y el vínculo actual sin exponer el hash."""
    with conexion(path) as conn:
        fila = conn.execute("""
            SELECT u.id, u.nombre, u.nombre_usuario, u.rol, p.id AS propietario_id
            FROM usuarios u LEFT JOIN propietarios p ON p.usuario_id = u.id
            WHERE u.id = ?
        """, (usuario_id,)).fetchone()
    if fila is None or (fila['rol'] == 'propietario' and fila['propietario_id'] is None):
        return None
    resultado = dict(fila)
    if resultado['rol'] != 'propietario':
        resultado['propietario_id'] = None
    return resultado


def registrar_cuenta(nombre, nombre_usuario, password, rol='propietario', *, path=DEFAULT_DB):
    """Registro público del prototipo: nunca concede permisos de administrador."""
    if rol not in ('propietario', 'cliente'):
        raise UsuarioError('Solo puedes registrar una cuenta de propietario o cliente.')
    return crear_usuario(nombre, nombre_usuario, password, rol, path=path)
