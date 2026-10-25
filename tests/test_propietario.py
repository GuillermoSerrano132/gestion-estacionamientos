import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from src.database import conexion, inicializar
from src.propietario import ValidacionError, cambiar_disponibilidad, registrar_estacionamiento


class PropietarioTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "prueba.sqlite3"
        inicializar(self.db)
        self.ahora = datetime(2030, 1, 1, 8)
        self.inicio = datetime(2030, 1, 2, 9)
        self.fin = self.inicio + timedelta(hours=1)
        self.registrar("E01", 1)

    def registrar(self, codigo, propietario=1, tipo="Estándar"):
        return registrar_estacionamiento(propietario, codigo, "Nivel -1", tipo,
                                        path=self.db, ahora=self.ahora)

    def cambiar(self, codigo="E01", accion="liberar", inicio=None, fin=None, propietario=1, ahora=None):
        return cambiar_disponibilidad(
            propietario, codigo, inicio or self.inicio, fin or self.fin,
            accion, path=self.db, ahora=ahora or self.ahora,
        )

    def filas(self, sql, parametros=()):
        with conexion(self.db) as conn:
            return [dict(row) for row in conn.execute(sql, parametros)]

    def reserva(self, codigo="E01", inicio=None, fin=None, monto=2000):
        with conexion(self.db, escritura=True) as conn:
            return conn.execute(
                """INSERT INTO reservas(cliente, estacionamiento_id, inicio, termino, monto)
                   VALUES ('Cliente', ?, ?, ?, ?)""",
                (codigo, (inicio or self.inicio).isoformat(), (fin or self.fin).isoformat(), monto),
            ).lastrowid

    def test_registro_sin_disponibilidad_y_duplicado_global(self):
        self.assertEqual(self.filas("SELECT * FROM disponibilidad"), [])
        with self.assertRaisesRegex(ValidacionError, "Ya existe"):
            self.registrar(" e01 ", 2)
        self.assertEqual(self.filas("SELECT propietario_id FROM estacionamientos"), [{"propietario_id": 1}])

    def test_registro_rechaza_campos_incompletos_propietario_y_tipo(self):
        for propietario, codigo, ubicacion, tipo in [
            (1, " ", "Nivel 1", "Estándar"), (1, "E02", " ", "Estándar"),
            (999, "E02", "Nivel 1", "Estándar"), (1, "E02", "Nivel 1", "Otro"),
            (1, "E/02", "Nivel 1", "Estándar"),
        ]:
            with self.subTest(codigo=codigo, propietario=propietario, tipo=tipo):
                with self.assertRaises(ValidacionError):
                    registrar_estacionamiento(propietario, codigo, ubicacion, tipo, path=self.db)
        self.assertEqual(self.filas("SELECT identificador FROM estacionamientos"), [{"identificador": "E01"}])

    def test_solo_el_dueno_puede_modificar_y_periodos_invalidos_no_mutan(self):
        for argumentos in [
            {"propietario": 2}, {"codigo": "NO-EXISTE"},
            {"fin": self.inicio}, {"fin": self.inicio - timedelta(minutes=30)},
            {"inicio": self.inicio + timedelta(minutes=1)},
            {"fin": self.fin + timedelta(seconds=1)},
            {"ahora": self.inicio + timedelta(seconds=1)}, {"accion": "otro"},
        ]:
            with self.subTest(argumentos=argumentos):
                with self.assertRaises(ValidacionError):
                    self.cambiar(**argumentos)
        self.assertEqual(self.filas("SELECT * FROM disponibilidad"), [])
        self.assertEqual(self.filas("SELECT accion FROM historial"), [{"accion": "registrar"}])

    def test_liberar_bloquear_y_reabrir_solo_el_subperiodo(self):
        self.cambiar(fin=self.fin + timedelta(minutes=30))
        self.cambiar(accion="bloquear", inicio=self.inicio + timedelta(minutes=30))
        self.assertEqual([r["disponible"] for r in self.filas(
            "SELECT disponible FROM disponibilidad ORDER BY inicio"
        )], [1, 0, 1])
        self.cambiar(inicio=self.inicio + timedelta(minutes=30))
        self.assertEqual([r["disponible"] for r in self.filas(
            "SELECT disponible FROM disponibilidad ORDER BY inicio"
        )], [1, 1, 1])
        # Persistencia tras cerrar y reabrir conexiones.
        inicializar(self.db)
        self.assertEqual(self.filas("SELECT count(*) AS n FROM disponibilidad"), [{"n": 3}])

    def test_reubicacion_conserva_reserva_y_registra_origen_destino(self):
        self.registrar("E02", 2)
        self.cambiar("E02", propietario=2)
        reserva_id = self.reserva()
        resultado = self.cambiar(accion="bloquear")
        self.assertEqual(resultado["reubicadas"], [{"reserva_id": reserva_id, "destino": "E02"}])
        self.assertEqual(self.filas("SELECT estacionamiento_id, estado, monto, inicio, termino FROM reservas"), [{
            "estacionamiento_id": "E02", "estado": "vigente", "monto": 2000,
            "inicio": self.inicio.isoformat(), "termino": self.fin.isoformat(),
        }])
        self.assertEqual(self.filas("SELECT estacionamiento_id, destino_id FROM historial WHERE accion='reubicar_reserva'"),
                         [{"estacionamiento_id": "E01", "destino_id": "E02"}])
        self.assertEqual(self.filas("SELECT * FROM reembolsos"), [])

    def test_destino_debe_cubrir_todo_el_periodo_no_solo_el_bloqueo(self):
        self.registrar("E02", 2)
        self.cambiar("E02", propietario=2, fin=self.inicio + timedelta(minutes=30))
        self.reserva()
        resultado = self.cambiar(accion="bloquear", fin=self.inicio + timedelta(minutes=30))
        self.assertEqual(resultado["reembolso_total"], 2000)
        self.assertEqual(self.filas("SELECT estado FROM reservas"), [{"estado": "cancelada"}])

    def test_destino_incompatible_o_reservado_no_se_utiliza(self):
        self.registrar("E02", 2, "Accesible")
        self.registrar("E03", 2)
        for codigo in ("E02", "E03"):
            self.cambiar(codigo, propietario=2)
        self.reserva("E03")
        afectada = self.reserva()
        resultado = self.cambiar(accion="bloquear")
        self.assertEqual(resultado["canceladas"], [{"reserva_id": afectada, "reembolso": 2000}])
        self.assertEqual(self.filas("SELECT estado FROM reservas WHERE estacionamiento_id='E03'"), [{"estado": "vigente"}])

    def test_reservas_consecutivas_pueden_compartir_destino_sin_superponerse(self):
        self.registrar("E02", 2)
        self.cambiar("E02", propietario=2, fin=self.fin + timedelta(hours=1))
        primera = self.reserva()
        segunda = self.reserva(inicio=self.fin, fin=self.fin + timedelta(hours=1))
        resultado = self.cambiar(accion="bloquear", fin=self.fin + timedelta(hours=1))
        self.assertEqual(resultado["reubicadas"], [
            {"reserva_id": primera, "destino": "E02"},
            {"reserva_id": segunda, "destino": "E02"},
        ])
        self.assertEqual(resultado["canceladas"], [])

    def test_reserva_adyacente_no_se_cancela_y_repetir_no_duplica_devolucion(self):
        self.reserva(inicio=self.fin, fin=self.fin + timedelta(hours=1))
        afectada = self.reserva()
        self.cambiar(accion="bloquear")
        self.cambiar(accion="bloquear")
        self.assertEqual(self.filas("SELECT reserva_id, monto FROM reembolsos"), [{"reserva_id": afectada, "monto": 2000}])
        self.assertEqual(self.filas("SELECT estado FROM reservas ORDER BY id"), [{"estado": "vigente"}, {"estado": "cancelada"}])

    def test_devolucion_en_curso_es_proporcional_y_redondeada_al_peso(self):
        self.reserva(monto=1001)
        ahora = self.inicio + timedelta(minutes=30)
        resultado = self.cambiar(accion="bloquear", inicio=ahora, ahora=ahora)
        self.assertEqual(resultado["reembolso_total"], 501)
        self.assertEqual(self.filas("SELECT monto FROM reembolsos"), [{"monto": 501}])

    def test_reubicacion_en_curso_no_exige_disponibilidad_pasada(self):
        self.registrar("E02", 2)
        actual = self.inicio + timedelta(minutes=30)
        self.cambiar("E02", propietario=2, inicio=actual)
        reserva_id = self.reserva()
        resultado = self.cambiar(accion="bloquear", inicio=actual, ahora=actual)
        self.assertEqual(resultado["reubicadas"], [{"reserva_id": reserva_id, "destino": "E02"}])

    def test_fallo_en_contingencia_revierte_reubicacion_bloqueo_e_historial(self):
        self.registrar("E02", 2)
        self.cambiar("E02", propietario=2)
        self.cambiar()
        self.reserva()
        self.reserva(inicio=self.fin, fin=self.fin + timedelta(hours=1))
        antes = self.filas("SELECT * FROM historial")
        with conexion(self.db, escritura=True) as conn:
            conn.execute("""CREATE TRIGGER rechazar_reembolso BEFORE INSERT ON reembolsos
                            BEGIN SELECT RAISE(ABORT, 'Fallo simulado'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "Fallo simulado"):
            self.cambiar(accion="bloquear", fin=self.fin + timedelta(hours=1))
        self.assertEqual(self.filas("SELECT estacionamiento_id, estado FROM reservas"),
                         [{"estacionamiento_id": "E01", "estado": "vigente"}] * 2)
        self.assertEqual(self.filas("SELECT * FROM historial"), antes)
        self.assertEqual(self.filas("SELECT DISTINCT disponible FROM disponibilidad"), [{"disponible": 1}])
        self.assertEqual(self.filas("SELECT * FROM reembolsos"), [])


if __name__ == "__main__":
    unittest.main()
