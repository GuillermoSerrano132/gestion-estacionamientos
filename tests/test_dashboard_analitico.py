import tempfile
import unittest
from datetime import date, datetime, timedelta
import json
import os
import re
from pathlib import Path
from unittest.mock import patch

from src.database import conexion, inicializar
from src.dashboard_analitico import consultar_dashboard


class DashboardAnaliticoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "demo.sqlite3"
        inicializar(self.db)
        with conexion(self.db, escritura=True) as conn:
            conn.execute("INSERT INTO propietarios(id,nombre) VALUES(20,'Dueño uno'),(21,'Dueño dos')")
            conn.execute("INSERT INTO usuarios(id,nombre,nombre_usuario,password_hash,rol) VALUES(20,'Admin','admin','x','administrador'),(21,'Dueño uno','owner1','x','propietario'),(22,'Dueño dos','owner2','x','propietario')")
            conn.execute("UPDATE propietarios SET usuario_id=21 WHERE id=20")
            conn.execute("UPDATE propietarios SET usuario_id=22 WHERE id=21")
            conn.execute("INSERT INTO estacionamientos VALUES('A',20,'A','Estándar','2026-01-01')")
            conn.execute("INSERT INTO estacionamientos VALUES('B',21,'B','Estándar','2026-01-01')")
            conn.execute("INSERT INTO participacion_corporativa VALUES(1,'A','activa','', '2026-01-01','2026-01-01',20)")
            conn.execute("INSERT INTO participacion_corporativa VALUES(2,'B','activa','', '2026-01-01','2026-01-01',22)")
            conn.execute("INSERT INTO eventos_oferta(estacionamiento_id,inicio,termino,ofrecido,registrado_en,actor_usuario_id,origen_operacion) VALUES('A','2026-05-01T10:00:00','2026-05-01T11:00:00',1,'2026-05-01T09:00:00',20,'test')")
            conn.execute("INSERT INTO historial(fecha,propietario_id,accion,estacionamiento_id,inicio,termino,detalle) VALUES('2026-04-30T09:00:00',20,'liberar','A','2026-05-01T10:00:00','2026-05-01T11:00:00','fixture oferta')")
            conn.execute("INSERT INTO reservas(id,cliente,estacionamiento_id,inicio,termino,estado,monto) VALUES(1,'x','A','2026-05-01T10:00:00','2026-05-01T10:30:00','finalizada',1000),(2,'x','A','2026-05-02T10:00:00','2026-05-02T11:00:00','cancelada',500),(3,'x','B','2026-05-01T10:00:00','2026-05-01T11:00:00','vigente',900)")
            conn.execute("INSERT INTO reservas(id,cliente,estacionamiento_id,inicio,termino,estado,monto) VALUES(4,'x','A','2026-04-30T23:00:00','2026-05-01T00:00:00','finalizada',800)")
            conn.execute("INSERT INTO asignaciones_reserva(reserva_id,estacionamiento_id,inicio,termino,asignado_en,actor_usuario_id) VALUES(1,'A','2026-05-01T10:00:00','2026-05-01T10:30:00','2026-04-30T10:00:00',20),(2,'A','2026-05-02T10:00:00','2026-05-02T11:00:00','2026-05-01T09:00:00',20),(3,'B','2026-05-01T10:00:00','2026-05-01T11:00:00','2026-04-30T10:00:00',20)")
            conn.execute("INSERT INTO asignaciones_reserva(reserva_id,estacionamiento_id,inicio,termino,asignado_en,actor_usuario_id) VALUES(4,'A','2026-04-30T23:00:00','2026-05-01T00:00:00','2026-04-30T08:00:00',20)")
            conn.execute("INSERT INTO asignaciones_reserva(reserva_id,estacionamiento_id,inicio,termino,asignado_en,fin_reasignacion,actor_usuario_id) VALUES(1,'A','2026-05-01T10:15:00','2026-05-01T10:30:00','2026-04-30T11:00:00','2026-05-01T10:30:00',20)")
            conn.execute("INSERT INTO eventos_operacion(entity_type,entity_id,evento,registrado_en,payload) VALUES('estacionamiento','A','contingencia','2026-05-01T12:00:00','{}')")

    def tearDown(self):
        self.tmp.cleanup()

    def test_kpi_y_filtros_usan_fuentes_y_permiso_propietario(self):
        data = consultar_dashboard(self.db, "2026-05-01", "2026-05-31", rol="propietario", propietario_id=20)
        self.assertAlmostEqual(data["utilizacion_pct"], 50.0)
        self.assertEqual(data["ingresos_estimados"], 0)
        self.assertEqual(data["duracion_promedio_horas"], 0.5)
        self.assertIsNone(data["tasa_cancelacion_pct"])
        self.assertEqual(data["contingencias"], 1)
        self.assertEqual(data["capacidad_ofrecida_horas"], 1.0)
        self.assertEqual(data["capacidad_reservada_horas"], 0.5)
        self.assertEqual(set(data["reservas_por_estado"]), {"finalizada", "cancelada"})

    def test_denominadores_cero_y_periodo_vacio(self):
        data = consultar_dashboard(self.db, "2025-01-01", "2025-01-31", rol="administrador")
        self.assertIsNone(data["utilizacion_pct"])
        self.assertIsNone(data["tasa_cancelacion_pct"])
        self.assertIsNone(data["duracion_promedio_horas"])
        self.assertEqual(data["ingresos_estimados"], 0)
        self.assertEqual(data["contingencias"], 0)

    def test_no_infiere_oferta_historica_de_disponibilidad_actual(self):
        with conexion(self.db, escritura=True) as conn:
            conn.execute("INSERT INTO disponibilidad(estacionamiento_id,inicio,disponible) VALUES('A','2026-05-10T10:00:00',1)")
        data = consultar_dashboard(self.db, "2026-05-01", "2026-05-31",
            rol="propietario", propietario_id=20)
        self.assertIsNone(data["utilizacion_pct"])
        self.assertFalse(data["capacidad_cobertura_completa"])
        self.assertIn("historial completo", data["utilizacion_limitacion"])

    def test_modalidad_no_finge_atribucion_para_reservas_legacy(self):
        data = consultar_dashboard(self.db, "2026-05-01", "2026-05-31", rol="administrador", modalidad="B2C")
        self.assertEqual(data["reservas_por_estado"], {})
        self.assertEqual(data["ingresos_estimados"], 0)
        self.assertEqual(data["capacidad_ofrecida_horas"], 1.0)
        self.assertEqual(data["capacidad_reservada_horas"], 0)
        self.assertEqual(data["utilizacion_pct"], 0.0)

    def test_operacion_valida_actualiza_kpi_y_serie_de_capacidad(self):
        from src.propietario import cambiar_disponibilidad

        before = consultar_dashboard(self.db, "2026-05-01", "2026-05-31",
            rol="propietario", propietario_id=20)
        self.assertEqual(before["capacidad_ofrecida_horas"], 1.0)
        self.assertAlmostEqual(before["utilizacion_pct"], 50.0)
        self.assertEqual(before["capacidad_por_dia"]["2026-05-05"]["Ofrecida (h)"], 0.0)
        cambiar_disponibilidad(20, "A", datetime(2026, 5, 5, 10),
            datetime(2026, 5, 5, 11), "liberar", path=self.db,
            ahora=datetime(2026, 5, 4, 8))
        after = consultar_dashboard(self.db, "2026-05-01", "2026-05-31",
            rol="propietario", propietario_id=20)
        self.assertEqual(after["capacidad_ofrecida_horas"], 2.0)
        self.assertAlmostEqual(after["utilizacion_pct"], 25.0)
        self.assertEqual(after["capacidad_por_dia"]["2026-05-05"]["Ofrecida (h)"], 1.0)
        cambiar_disponibilidad(20, "A", datetime(2026, 5, 5, 10),
            datetime(2026, 5, 5, 11), "bloquear", path=self.db,
            ahora=datetime(2026, 5, 4, 9))
        blocked = consultar_dashboard(self.db, "2026-05-01", "2026-05-31",
            rol="propietario", propietario_id=20)
        self.assertEqual(blocked["capacidad_ofrecida_horas"], 1.0)
        self.assertEqual(blocked["capacidad_por_dia"]["2026-05-05"]["Ofrecida (h)"], 0.0)

    def test_vista_independiente_requiere_login_y_renderiza_dashboard(self):
        from streamlit.testing.v1 import AppTest
        from src.usuarios import crear_usuario

        crear_usuario("Admin temporal", "admin_temporal", "Demo-password-123",
            "administrador", path=self.db)
        with conexion(self.db, escritura=True) as conn:
            conn.execute("INSERT INTO eventos_operacion(entity_type,entity_id,evento,registrado_en,payload) VALUES('dataset','entrega3','historial_sintetico_generado','2026-05-01T00:00:00','{}')")
        script = Path(__file__).resolve().parents[1] / "scripts" / "dashboard_independiente.py"
        with patch.dict(os.environ, {"ESTACIONAMIENTOS_DB": str(self.db)}):
            app = AppTest.from_file(str(script), default_timeout=30).run()
            self.assertTrue(any(widget.label == "Iniciar sesión" for widget in app.button))
            app.text_input[0].set_value("admin_temporal")
            app.text_input[1].set_value("Demo-password-123")
            app.button[0].click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual([item.value for item in app.title], ["Analítica"])
        self.assertIn("Sesión: Admin temporal · Administrador", [item.value for item in app.caption])
        self.assertTrue(any("Dashboard operacional" in item.value for item in app.markdown))
        self.assertTrue(any("ingresos estimados" in item.value.lower() for item in app.subheader))
        self.assertTrue(any("Capacidad ofrecida y reservada" in item.value for item in app.subheader))
        self.assertTrue(any("Distribución de reservas por estado" in item.value for item in app.subheader))
        self.assertTrue(any("Datos sintéticos" in item.value for item in app.warning))
        html = "".join(item.proto.body for item in app.get("html"))
        self.assertIn('aria-label="Indicadores analíticos"', html)
        self.assertEqual(re.findall(r"<dt>(.*?)</dt>", html), [
            "Utilización de capacidad reservada (%)", "Ingresos estimados (CLP)",
            "Duración promedio programada (h)", "Tasa de cancelación por cohorte (%)",
            "Contingencias (eventos)"])
        self.assertEqual([item.label for item in app.expander], ["Cómo se calculan los indicadores"])
        definiciones = " ".join(item.value for item in app.expander[0].markdown)
        for fuente in ("asignaciones_reserva", "historial", "solicitudes_particulares", "eventos_operacion"):
            self.assertIn(fuente, definiciones)
        with patch.dict(os.environ, {"ESTACIONAMIENTOS_DB": str(self.db)}):
            app.date_input(key="dash_fechas").set_value((date(2026, 5, 1), date(2026, 5, 31))).run()
        self.assertEqual(len(app.exception), 0)
        specs = [json.loads(chart.proto.spec) for chart in app.get("vega_lite_chart")]
        # La base de prueba no tiene reservas vinculadas a solicitudes: ingresos queda en estado vacío.
        self.assertIn("No hay importes atribuibles", "".join(item.proto.body for item in app.get("html")))
        self.assertEqual(len(specs), 2)
        for spec in specs:
            titulos = {item["title"] for item in spec["encoding"]["tooltip"]}
            self.assertFalse(titulos & {"value", "color"})
        capacidad, estados = specs
        self.assertEqual(capacidad["encoding"]["color"]["field"], "Serie")
        self.assertEqual(capacidad["encoding"]["x"]["axis"]["format"], "%d/%m")
        self.assertEqual(estados["encoding"]["y"]["field"], "Estado")


if __name__ == "__main__":
    unittest.main()
