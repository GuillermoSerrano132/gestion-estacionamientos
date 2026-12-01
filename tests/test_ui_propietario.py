"""Recorridos de propietario en Streamlit con SQLite aislado."""
from datetime import date, time, timedelta
import tempfile
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest
from src.database import inicializar, conexion
from src.usuarios import crear_usuario, autenticar

ROOT = Path(__file__).resolve().parents[1]


def _render(user, db):
    from src.ui_propietario import mostrar_propietario
    mostrar_propietario(user, db)


class PropietarioUITest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "propietario.sqlite3"
        inicializar(self.db)
        crear_usuario("Propietaria UI", "prop_ui", "Clave prueba 123", path=self.db)
        self.user = autenticar("prop_ui", "Clave prueba 123", path=self.db)
        self.app = AppTest.from_function(_render, args=(self.user, self.db), default_timeout=20).run()
        self.assertEqual(len(self.app.exception), 0)

    def click(self, label):
        next(button for button in self.app.button if button.label == label).click().run()
        self.assertEqual(len(self.app.exception), 0)

    def navigate(self, page):
        self.click(page)
        self.assertEqual(self.app.title[0].value, page)

    def test_registro_consulta_y_participacion(self):
        self.navigate("Mis estacionamientos")
        self.app.text_input(key="prop_nuevo_id").set_value("P-UI-01")
        self.app.text_input(key="prop_nueva_ubicacion").set_value("Nivel 1 · Sector B")
        self.click("Registrar estacionamiento")
        self.assertTrue(any("P-UI-01" in str(item.value) for item in self.app.dataframe))
        self.navigate("Participación corporativa")
        self.app.selectbox(key="prop_b2b_estado").set_value("activa")
        self.click("Guardar participación")
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT estado FROM participacion_corporativa WHERE estacionamiento_id='P-UI-01'").fetchone()[0], "activa")

    def test_inicio_accion_rapida_abre_el_flujo(self):
        self.click('Registrar mi primer espacio')
        self.app.text_input(key='prop_nuevo_id').set_value('P-RAPIDO')
        self.app.text_input(key='prop_nueva_ubicacion').set_value('Nivel 1')
        self.click('Registrar estacionamiento')
        self.navigate('Inicio')
        self.click("Liberar disponibilidad")
        self.assertEqual(self.app.title[0].value, "Gestionar disponibilidad")
        self.assertTrue(self.app.progress)

    def test_libera_bloquea_y_muestra_cuadricula_horaria(self):
        self.navigate("Mis estacionamientos")
        self.app.text_input(key="prop_nuevo_id").set_value("P-UI-02")
        self.app.text_input(key="prop_nueva_ubicacion").set_value("Nivel 2")
        self.click("Registrar estacionamiento")
        self.navigate("Gestionar disponibilidad")
        self.assertTrue(self.app.progress)
        self.app.selectbox(key="prop_wizard_space").select_index(0)
        self.click("Continuar")
        self.app.radio(key="prop_wizard_action").set_value("Liberar")
        self.click("Continuar")
        tomorrow = date.today() + timedelta(days=1)
        next(item for item in self.app.date_input if item.label == "Fecha").set_value(tomorrow)
        next(item for item in self.app.time_input if item.label == "Hora de inicio").set_value(time(9, 0))
        next(item for item in self.app.time_input if item.label == "Hora de término").set_value(time(10, 0))
        self.click("Revisar")
        self.click("Confirmar liberación")
        with conexion(self.db) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM disponibilidad WHERE estacionamiento_id='P-UI-02' AND disponible=1").fetchone()[0], 2)
        self.app.date_input(key="prop_grid_date").set_value(tomorrow).run()
        self.assertIn("Disponible", self.app.dataframe[0].value.to_string())
        self.click("Actualizar estados")

    def test_libera_periodo_que_cruza_medianoche(self):
        self.navigate("Mis estacionamientos")
        self.app.text_input(key="prop_nuevo_id").set_value("P-NOCHE")
        self.app.text_input(key="prop_nueva_ubicacion").set_value("Nivel 2")
        self.click("Registrar estacionamiento")
        self.navigate("Gestionar disponibilidad")
        self.click("Continuar")
        self.click("Continuar")
        tomorrow = date.today() + timedelta(days=1)
        self.app.date_input(key="prop_wizard_date").set_value(tomorrow)
        self.app.date_input(key="prop_wizard_end_date").set_value(tomorrow + timedelta(days=1))
        self.app.time_input(key="prop_wizard_start").set_value(time(23, 30))
        self.app.time_input(key="prop_wizard_end").set_value(time(0, 30))
        self.click("Revisar")
        self.click("Confirmar liberación")
        with conexion(self.db) as conn:
            blocks = [row[0] for row in conn.execute(
                "SELECT inicio FROM disponibilidad WHERE estacionamiento_id='P-NOCHE' AND disponible=1 ORDER BY inicio")]
        self.assertEqual(blocks, [f"{tomorrow}T23:30:00", f"{tomorrow + timedelta(days=1)}T00:00:00"])
