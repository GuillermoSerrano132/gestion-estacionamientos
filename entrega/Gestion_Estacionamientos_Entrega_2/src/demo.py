"""Datos opcionales para demostrar reubicación y cancelación sin implementar al cliente."""

import argparse
from getpass import getpass
from datetime import datetime, time, timedelta
from pathlib import Path

from src.database import DEFAULT_DB, conexion, inicializar
from src.usuarios import autenticar


def cargar_demo(path=DEFAULT_DB, *, propietario_id):
    inicializar(path)
    dia = datetime.now().date() + timedelta(days=1)
    inicio = datetime.combine(dia, time(9))
    fecha = datetime.now().isoformat(timespec="seconds")
    with conexion(path, escritura=True) as conn:
        if not conn.execute("""SELECT 1 FROM propietarios p JOIN usuarios u ON u.id = p.usuario_id
                               WHERE p.id = ? AND u.rol = 'propietario'""", (propietario_id,)).fetchone():
            raise ValueError("La demo necesita un propietario vinculado a una cuenta.")
        if conn.execute(
            "SELECT 1 FROM estacionamientos WHERE identificador IN ('DEMO-01', 'DEMO-02')"
        ).fetchone():
            raise ValueError("Ya existen DEMO-01 o DEMO-02. No se modificaron los datos; usa otra base para repetir el escenario.")
        destino_propietario = conn.execute(
            "INSERT INTO propietarios(nombre) VALUES ('Destino de demostración')"
        ).lastrowid
        conn.executemany(
            """INSERT INTO estacionamientos
               (identificador, propietario_id, ubicacion, tipo, creado_en) VALUES (?, ?, ?, 'Estándar', ?)""",
            [("DEMO-01", propietario_id, "Sector de demostración A", fecha),
             ("DEMO-02", destino_propietario, "Sector de demostración B", fecha)],
        )
        for espacio, cantidad in [("DEMO-01", 4), ("DEMO-02", 2)]:
            conn.executemany(
                "INSERT INTO disponibilidad(estacionamiento_id, inicio, disponible) VALUES (?, ?, 1)",
                [(espacio, (inicio + timedelta(minutes=30 * n)).isoformat(timespec="seconds"))
                 for n in range(cantidad)],
            )
        for n in range(2):
            conn.execute(
                """INSERT INTO reservas(cliente, estacionamiento_id, inicio, termino, monto)
                   VALUES (?, 'DEMO-01', ?, ?, 2000)""",
                (f"Cliente de prueba {n + 1}",
                 (inicio + timedelta(hours=n)).isoformat(timespec="seconds"),
                 (inicio + timedelta(hours=n + 1)).isoformat(timespec="seconds")),
            )
        for propietario, espacio in [(propietario_id, "DEMO-01"), (destino_propietario, "DEMO-02")]:
            conn.execute(
                """INSERT INTO historial(fecha, propietario_id, accion, estacionamiento_id, detalle)
                   VALUES (?, ?, 'cargar_demo', ?, 'Escenario ficticio de contingencia.')""",
                (fecha, propietario, espacio),
            )
    return dia


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="Archivo SQLite de destino.")
    parser.add_argument("--usuario", required=True, help="Cuenta de propietario que recibirá DEMO-01.")
    args = parser.parse_args()
    try:
        inicializar(args.db)
        identidad = autenticar(args.usuario, getpass("Contraseña: "), path=args.db)
        if identidad is None or identidad['rol'] != 'propietario':
            raise ValueError("Credenciales incorrectas o cuenta sin rol propietario.")
        dia = cargar_demo(args.db, propietario_id=identidad['propietario_id'])
    except ValueError as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Demo creada en {args.db.resolve()}")
    print(f"Inicia sesión con {args.usuario} y bloquea DEMO-01 el {dia} de 09:00 a 11:00.")
    print("Esperado: primera reserva reubicada en DEMO-02; segunda cancelada con devolución de $2.000.")
