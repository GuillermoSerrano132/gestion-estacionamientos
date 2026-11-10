"""Ensaya la sección 11 por los formularios reales con Streamlit AppTest.

Usa una copia temporal de la base indicada; no modifica los datos de entrega.
Ejecutar desde la raíz: python preparacion_entrega/verificar_recorrido.py
"""

import argparse
from datetime import datetime, time
import hashlib
import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest
from src.database import conexion, inicializar


def verificar(origen):
    huella = hashlib.sha256(origen.read_bytes()).hexdigest()
    pasos = []
    with tempfile.TemporaryDirectory() as carpeta:
        db = Path(carpeta) / "ensayo.sqlite3"
        shutil.copy2(origen, db)

        def consulta(sql, args=()):
            with conexion(db) as conn:
                return conn.execute(sql, args).fetchall()

        def uno(sql, args=()):
            return consulta(sql, args)[0][0]

        fecha = datetime.fromisoformat(uno("SELECT inicio FROM solicitudes_reserva WHERE estado='pending_assignment'")).date()
        assert fecha > datetime.now().date(), "Genera datos nuevos: la fecha de revisión ya pasó."
        with patch.dict(os.environ, {"ESTACIONAMIENTOS_DB": str(db)}):
            app = AppTest.from_file(str(ROOT / "main.py"), default_timeout=30).run()

            def campo(tipo, etiqueta):
                encontrados = [w for w in getattr(app, tipo) if w.label == etiqueta]
                assert len(encontrados) == 1, (tipo, etiqueta, len(encontrados))
                return encontrados[0]

            def pulsar(etiqueta):
                campo("button", etiqueta).click().run()
                assert not app.exception, [e.value for e in app.exception]
                assert not app.error, [e.value for e in app.error]

            def entrar(rol):
                if any(b.label == "Cerrar sesión" for b in app.button):
                    pulsar("Cerrar sesión")
                app.text_input(key="login_usuario").set_value(f"demo_{rol}")
                claves = {"admin": "DemoAdmin2026!", "cliente": "DemoCliente2026!", "propietario": "DemoPropietario2026!"}
                app.text_input(key="login_clave").set_value(claves[rol])
                pulsar("Ingresar")

            def espacio(identificador):
                next(w for w in app.selectbox if w.label == "Estacionamiento" and w.key != "b2b_espacio").set_value(identificador).run()

            def periodo(inicio, fin, bloquear=False):
                campo("radio", "Operación").set_value("Bloquear" if bloquear else "Liberar").run()
                campo("date_input", "Fecha de inicio").set_value(fecha)
                campo("date_input", "Fecha de término").set_value(fecha)
                campo("time_input", "Hora de inicio").set_value(inicio)
                campo("time_input", "Hora de término").set_value(fin)
                if bloquear:
                    app.checkbox[0].check()
                pulsar("Aplicar período")

            entrar("propietario")
            espacio("DEMO-B2B-01")
            periodo(time(15), time(16))
            periodo(time(15, 30), time(16), True)
            assert uno("SELECT disponible FROM disponibilidad WHERE estacionamiento_id='DEMO-B2B-01' AND inicio=?", (f"{fecha}T15:30:00",)) == 0
            periodo(time(15, 30), time(16))
            assert uno("SELECT disponible FROM disponibilidad WHERE estacionamiento_id='DEMO-B2B-01' AND inicio=?", (f"{fecha}T15:30:00",)) == 1
            pasos.append("1 OK: liberar, bloquear y volver a liberar desde formularios de propietario.")

            app.selectbox(key="b2b_espacio").set_value("DEMO-B2B-01")
            for estado in ("inactiva", "activa"):
                app.selectbox(key="b2b_estado").set_value(estado)
                pulsar("Guardar participación")
                assert uno("SELECT estado FROM participacion_corporativa WHERE estacionamiento_id='DEMO-B2B-01'") == estado
            pasos.append("2 OK: desactivar y activar participación corporativa.")

            entrar("cliente")
            app.radio(key="cliente_modalidad_reserva").set_value("Corporativa (B2B)").run()
            app.text_input(key="cliente_nuevo_conductor").set_value("Conductora de revisión")
            pulsar("Agregar conductor")
            app.text_input(key="cliente_nuevo_vehiculo").set_value("REV123")
            pulsar("Agregar vehículo")
            conductor = uno("SELECT id FROM conductores WHERE nombre='Conductora de revisión'")
            vehiculo = uno("SELECT id FROM vehiculos WHERE patente='REV123'")
            app.selectbox(key="cliente_conductor_autorizacion").set_value(conductor)
            app.selectbox(key="cliente_vehiculo_autorizacion").set_value(vehiculo)
            pulsar("Solicitar autorización")
            autorizacion = uno("SELECT id FROM autorizaciones_empresa WHERE vehiculo_id=?", (vehiculo,))
            assert uno("SELECT estado FROM autorizaciones_empresa WHERE id=?", (autorizacion,)) == "pending"
            pasos.append("3 OK: crear conductor, vehículo y autorización pendiente desde cliente.")

            entrar("admin")
            campo("text_input", "Nombre de la empresa").set_value("Empresa de revisión")
            pulsar("Crear empresa")
            empresa = uno("SELECT id FROM empresas WHERE nombre='Empresa de revisión'")
            app.selectbox(key="admin_convenio_empresa").set_value(empresa)
            campo("text_input", "Nombre del convenio").set_value("Convenio de revisión")
            pulsar("Crear borrador")
            convenio = uno("SELECT id FROM convenios WHERE nombre='Convenio de revisión'")
            app.selectbox(key="admin_convenio_gestion_id").set_value(convenio).run()
            pulsar("Aplicar cambio de estado")
            assert uno("SELECT estado FROM convenios WHERE id=?", (convenio,)) == "vigente"
            campo("selectbox", "Autorización").set_value(autorizacion)
            campo("text_input", "Referencia externa verificable").set_value("REVISION-FICTICIA-001")
            pulsar("Registrar respuesta externa")
            assert uno("SELECT estado FROM autorizaciones_empresa WHERE id=?", (autorizacion,)) == "active"
            pasos.append("4 OK: crear y activar convenio y registrar aprobación externa desde administrador.")

            entrar("cliente")
            app.radio(key="cliente_modalidad_reserva").set_value("Corporativa (B2B)").run()
            app.selectbox(key="cliente_autorizacion_reserva").set_value(autorizacion)
            campo("time_input", "Hora de inicio").set_value(time(15))
            campo("time_input", "Hora de término").set_value(time(16))
            pulsar("Solicitar reserva")
            nueva_b2b = uno("SELECT id FROM solicitudes_reserva WHERE vehiculo_id=?", (vehiculo,))
            assert uno("SELECT estado FROM solicitudes_reserva WHERE id=?", (nueva_b2b,)) == "pending_assignment"
            app.radio(key="cliente_modalidad_reserva").set_value("Particular (B2C)").run()
            particular = uno("SELECT id FROM vehiculos WHERE patente='PART123'")
            campo("selectbox", "Vehículo").set_value(particular)
            campo("time_input", "Hora de inicio").set_value(time(15))
            campo("selectbox", "Duración").set_value(60)
            pulsar("Solicitar reserva particular")
            pasos.append("5 OK: crear solicitudes B2B y B2C; permanecen pendientes de asignación.")

            entrar("admin")
            pendiente = uno("SELECT id FROM solicitudes_reserva WHERE estado='pending_assignment' ORDER BY id LIMIT 1")
            campo("selectbox", "Solicitud pendiente de asignación").set_value(pendiente)
            pulsar("Buscar espacio y asignar")
            reserva = uno("SELECT id FROM reservas WHERE solicitud_id=?", (pendiente,))
            origen_espacio = uno("SELECT estacionamiento_id FROM reservas WHERE id=?", (reserva,))
            destino = "DEMO-B2B-02" if origen_espacio == "DEMO-B2B-01" else "DEMO-B2B-01"
            campo("selectbox", "Reserva a reasignar").set_value(reserva)
            campo("selectbox", "Nuevo estacionamiento").set_value(destino)
            campo("text_area", "Motivo de reasignación").set_value("Ensayo de la sección 11")
            pulsar("Reasignar reserva")
            assert uno("SELECT estacionamiento_id FROM reservas WHERE id=?", (reserva,)) == destino
            campo("selectbox", "Solicitud particular pendiente").set_value(1)
            pulsar("Buscar espacio y asignar reserva particular")
            assert uno("SELECT estado FROM solicitudes_particulares WHERE id=1") == "confirmed"
            pasos.append("6 OK: asignar B2B, reasignar a otro espacio y asignar B2C.")

            entrar("cliente")
            app.radio(key="cliente_modalidad_reserva").set_value("Particular (B2C)").run()
            reserva_b2c = uno("SELECT id FROM reservas WHERE solicitud_particular_id=2")
            campo("selectbox", "Reserva particular vigente").set_value(reserva_b2c)
            campo("text_input", "Motivo de cancelación de reserva").set_value("Cancelación ficticia de ensayo")
            pulsar("Cancelar reserva particular")
            assert uno("SELECT estado FROM reservas WHERE id=?", (reserva_b2c,)) == "cancelada"
            campo("text_input", "Motivo").set_value("Cambio de planes de prueba")
            pulsar("Cancelar solicitud")
            pasos.append("7 OK: cancelar reserva confirmada y solicitud pendiente desde cliente.")

            entrar("admin")
            campo("selectbox", "Reserva").set_value(1)
            campo("number_input", "ID del conductor presentado").set_value(1)
            for patente, esperado in (("DEMO123", "allowed"), ("ERROR123", "denied")):
                campo("text_input", "Patente presentada").set_value(patente)
                pulsar("Validar ingreso")
                assert uno("SELECT resultado FROM validaciones_acceso ORDER BY id DESC LIMIT 1") == esperado
            pasos.append("8 OK: acceso admitido y patente incorrecta rechazada desde administrador.")

            entrar("propietario")
            espacio(destino)
            periodo(time(10), time(11), True)
            assert uno("SELECT estacionamiento_id FROM reservas WHERE id=?", (reserva,)) == origen_espacio
            espacio(origen_espacio)
            periodo(time(10), time(11), True)
            assert uno("SELECT estado FROM reservas WHERE id=?", (reserva,)) == "cancelada"
            pasos.append("9 OK: bloqueo reubica la reserva; segundo bloqueo cancela por falta de alternativa.")

            antes = tuple(uno(f"SELECT count(*) FROM {t}") for t in ("reservas", "historial", "eventos_operacion"))
            inicializar(db)
            app = AppTest.from_file(str(ROOT / "main.py"), default_timeout=30).run()
            entrar("admin")
            despues = tuple(uno(f"SELECT count(*) FROM {t}") for t in ("reservas", "historial", "eventos_operacion"))
            assert antes == despues
            assert uno("SELECT estado FROM reservas WHERE id=?", (reserva,)) == "cancelada"
            assert uno("PRAGMA integrity_check") == "ok"
            assert not consulta("PRAGMA foreign_key_check")
            pasos.append("10 OK: sesión nueva e inicialización conservan estados e historial; SQLite íntegro.")
    assert hashlib.sha256(origen.read_bytes()).hexdigest() == huella
    print("Ensayo de la sección 11 mediante formularios Streamlit AppTest")
    print(f"Fecha del ensayo: {datetime.now():%Y-%m-%d %H:%M:%S}")
    print("\n".join(pasos))
    print("RESULTADO: 10 pasos aprobados. Base de entrega original sin cambios.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=ROOT / "preparacion_entrega/datos_entrega.sqlite3")
    verificar(parser.parse_args().db.resolve())
