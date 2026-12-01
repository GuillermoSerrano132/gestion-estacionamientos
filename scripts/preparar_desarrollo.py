"""Prepara una SQLite separada y aprovisiona cuentas designadas para desarrollo local."""
import argparse
from getpass import GetPassWarning, getpass
from pathlib import Path
import sqlite3
import sys
import warnings

from src.modo_desarrollo import aprovisionar, preparar_base
from src.usuarios import ROLES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True, type=Path, help='Ruta SQLite nueva o preparada por esta utilidad.')
    parser.add_argument('--rol', choices=ROLES)
    parser.add_argument('--usuario', help='Usuario designado de prueba (no es una contraseña).')
    parser.add_argument('--nombre', help='Nombre visible de prueba.')
    args = parser.parse_args()
    if any((args.rol, args.usuario, args.nombre)) and not all((args.rol, args.usuario, args.nombre)):
        parser.error('Para aprovisionar, indica --rol, --usuario y --nombre juntos.')
    try:
        clave = ''
        if args.rol:
            if not sys.stdin.isatty():
                raise GetPassWarning()
            with warnings.catch_warnings():
                warnings.simplefilter('error', GetPassWarning)
                clave = getpass('Contraseña para una cuenta nueva (no se mostrará): ')
                if clave != getpass('Confirma la contraseña: '):
                    parser.error('Las contraseñas no coinciden.')
        db = preparar_base(args.db)
        if args.rol:
            aprovisionar(db, args.rol, args.nombre, args.usuario, clave)
            print('Cuenta de prueba disponible. Si ya estaba designada, se mantuvo intacta.')
        else:
            print('Base de desarrollo preparada, sin cuentas nuevas.')
    except (GetPassWarning, EOFError):
        parser.exit(1, 'Usa una terminal interactiva que permita introducir la contraseña sin mostrarla.\n')
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
