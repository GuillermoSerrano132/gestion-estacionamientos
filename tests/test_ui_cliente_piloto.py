"""Pruebas de la experiencia cliente con SQLite aislado y AppTest."""
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from streamlit.testing.v1 import AppTest
from src.database import conexion, inicializar
from src.usuarios import crear_usuario


def _render(pagina, usuario, path):
    from src.ui_cliente_piloto import mostrar_pagina
    mostrar_pagina(pagina, usuario, path)


class PilotoClienteTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "piloto.sqlite3"
        inicializar(self.db)
        self.actor = crear_usuario("Cliente piloto", "piloto.cliente", "Clave fuerte 123", "cliente", path=self.db)
        self.user = {"id": self.actor, "nombre": "Cliente piloto", "rol": "cliente"}

    def app(self, pagina="Reservar"):
        return AppTest.from_function(_render, args=(pagina, self.user, self.db), default_timeout=15).run()

    def test_flujo_particular_registra_vehiculo_y_solicitud_pendiente(self):
        app = self.app()
        self.assertFalse(app.exception)
        self.assertIn("1 de 4", " ".join(x.value for x in app.markdown))
        app.button(key="piloto_siguiente_modalidad").click().run()
        self.assertIn("2 de 4", " ".join(x.value for x in app.markdown))
        app.text_input(key="piloto_nueva_patente").input("AB123CD")
        app.button(key="piloto_guardar_vehiculo").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(self._rows("vehiculos")), 1)
        app.date_input(key="piloto_fecha").set_value(date.today() + timedelta(days=2))
        app.button(key="piloto_siguiente_fecha").click().run()
        self.assertIn("3 de 4", " ".join(x.value for x in app.markdown))
        app.button(key="piloto_siguiente_revision").click().run()
        app.button(key="piloto_enviar").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(self._rows("solicitudes_particulares")[0]["estado"], "pending_assignment")
        self.assertEqual(len(self._rows("reservas")), 0)
        self.assertIn("pendiente de asignación", " ".join(x.value.lower() for x in app.success))

    def test_mis_reservas_cancelacion_se_refleja_sin_recarga(self):
        from src.cliente import registrar_vehiculo, solicitar_reserva_particular
        vehicle = registrar_vehiculo(self.actor, "ZZ123ZZ", path=self.db, idempotency_key="vehicle")["id"]
        start = date.today() + timedelta(days=2)
        solicitar_reserva_particular(self.actor, vehicle, f"{start}T09:00:00", f"{start}T10:00:00", path=self.db, idempotency_key="request")
        app = self.app("Mis reservas")
        self.assertIn("Pendiente de asignación", " ".join(x.value for x in app.markdown))
        app.text_input(key="piloto_motivo_particular_1").input("Cambio de planes")
        app.button(key="piloto_cancelar_particular_1").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(self._rows("solicitudes_particulares")[0]["estado"], "cancelled")
        self.assertIn("Cancelada", " ".join(x.value for x in app.markdown))

    def test_borrador_conserva_horario_al_volver_y_registrar_vehiculo(self):
        from datetime import time
        app = self.app()
        app.button(key="piloto_siguiente_modalidad").click().run()
        fecha = date.today() + timedelta(days=5)
        app.date_input(key="piloto_fecha").set_value(fecha)
        app.time_input(key="piloto_hora").set_value(time(12, 30))
        app.button(key="piloto_volver_modalidad").click().run()
        app.button(key="piloto_siguiente_modalidad").click().run()
        self.assertEqual(app.date_input(key="piloto_fecha").value, fecha)
        self.assertEqual(app.time_input(key="piloto_hora").value, time(12, 30))
        app.text_input(key="piloto_nueva_patente").input("QA123QT")
        app.button(key="piloto_guardar_vehiculo").click().run()
        self.assertEqual(app.date_input(key="piloto_fecha").value, fecha)
        self.assertEqual(app.time_input(key="piloto_hora").value, time(12, 30))
        self.assertEqual(app.selectbox(key="piloto_vehiculo").options, ["QA123QT"])

    def test_otra_sesion_refleja_cancelacion_al_actualizar(self):
        from src.cliente import registrar_vehiculo, solicitar_reserva_particular, cancelar_solicitud_particular
        vehicle = registrar_vehiculo(self.actor, "CC234DD", path=self.db, idempotency_key="vehicle-remote")["id"]
        start = date.today() + timedelta(days=2)
        solicitud = solicitar_reserva_particular(
            self.actor, vehicle, f"{start}T09:00:00", f"{start}T10:00:00",
            path=self.db, idempotency_key="request-remote")
        app = self.app("Mis reservas")
        cancelar_solicitud_particular(self.actor, solicitud["id"], "Desde otra sesión",
                                      path=self.db, idempotency_key="cancel-remote")
        app.button(key="piloto_actualizar").click().run()
        self.assertIn("Cancelada", " ".join(x.value for x in app.markdown))
        self.assertFalse([b for b in app.button if b.key == "piloto_cancelar_particular_1"])

    def test_reserva_cerrada_nunca_se_etiqueta_confirmada(self):
        from src.ui_cliente_piloto import _estado_reserva
        self.assertEqual(_estado_reserva({"estado": "confirmed", "reserva_estado": "cancelada",
                                           "termino": "2099-01-01T10:00:00"}), "Cancelada")
        self.assertEqual(_estado_reserva({"estado": "confirmed", "reserva_estado": "finalizada",
                                           "termino": "2099-01-01T10:00:00"}), "Finalizada")

    def test_asignacion_administrativa_aparece_tras_actualizar(self):
        from datetime import datetime
        from src.administrador_particular import asignar_reserva_particular
        from src.cliente import registrar_vehiculo, solicitar_reserva_particular
        admin = crear_usuario("Administrador", "piloto.admin", "Clave fuerte 123", "administrador", path=self.db)
        owner = crear_usuario("Propietario", "piloto.owner", "Clave fuerte 123", "propietario", path=self.db)
        vehiculo = registrar_vehiculo(self.actor, "XY123ZZ", path=self.db, idempotency_key="vehicle-assigned")
        start = date.today() + timedelta(days=2)
        solicitud = solicitar_reserva_particular(
            self.actor, vehiculo["id"], f"{start}T09:00:00", f"{start}T10:00:00",
            path=self.db, idempotency_key="request-assigned")
        app = self.app("Mis reservas")
        with conexion(self.db, escritura=True) as conn:
            propietario = conn.execute("SELECT id FROM propietarios WHERE usuario_id=?", (owner,)).fetchone()[0]
            conn.execute("INSERT INTO estacionamientos VALUES('PILOTO-01',?,'Nivel 1','Estándar',?)",
                         (propietario, datetime.now().isoformat(timespec="seconds")))
            conn.executemany("INSERT INTO disponibilidad(estacionamiento_id,inicio,disponible) VALUES('PILOTO-01',?,1)",
                             [(f"{start}T09:00:00",), (f"{start}T09:30:00",)])
        asignada = asignar_reserva_particular(admin, solicitud["id"], path=self.db,
                                              idempotency_key="assign-pilot")
        self.assertEqual(asignada["status"], "assigned")
        app.button(key="piloto_actualizar").click().run()
        self.assertFalse(app.exception)
        contenido = " ".join(x.value for x in app.markdown)
        self.assertIn("Confirmada", contenido)
        self.assertIn("PILOTO-01", contenido)

    def _rows(self, table):
        with conexion(self.db) as conn:
            return [dict(row) for row in conn.execute(f"SELECT * FROM {table}")]


if __name__ == "__main__":
    unittest.main()
