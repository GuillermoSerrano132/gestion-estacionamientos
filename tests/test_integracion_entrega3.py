"""Historial sintético reproducible, aislado y compatible con Developer Mode."""
from datetime import date, timedelta
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.generar_historial_entrega3 import generar
from src.dashboard_analitico import consultar_dashboard
from src.database import conexion
from src.modo_desarrollo import cuentas_designadas
from src.usuarios import autenticar


class HistorialEntrega3Test(unittest.TestCase):
    def test_historial_reproducible_con_duraciones_variadas_y_cuentas_designadas(self):
        corte = date(2026, 11, 30)
        with tempfile.TemporaryDirectory() as temp:
            paths = [Path(temp) / f'demo{i}.sqlite3' for i in range(2)]
            metricas = []
            for path in paths:
                resultado = generar(path, as_of=corte)
                cuentas = cuentas_designadas(path)
                self.assertEqual({c['rol']: c['nombre_usuario'] for c in cuentas},
                                 {'administrador': 'demo3_admin', 'propietario': 'demo3_owner', 'cliente': 'demo3_cliente'})
                for cuenta in cuentas:
                    identidad = autenticar(cuenta['nombre_usuario'], resultado['demo_password'], path=path)
                    self.assertIsNotNone(identidad)
                    assert identidad is not None
                    self.assertEqual(identidad['id'], cuenta['id'])
                with conexion(path) as conn:
                    self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
                    self.assertFalse(conn.execute('PRAGMA foreign_key_check').fetchall())
                    duraciones = {row[0] for row in conn.execute('''SELECT round((julianday(termino)-julianday(inicio))*24, 2)
                                                                  FROM reservas WHERE estado='finalizada' ''')}
                    self.assertGreaterEqual(len(duraciones), 4)
                    self.assertFalse(conn.execute('''SELECT 1 FROM asignaciones_reserva a JOIN asignaciones_reserva b
                        ON b.id>a.id AND a.estacionamiento_id=b.estacionamiento_id
                        JOIN reservas ra ON ra.id=a.reserva_id JOIN reservas rb ON rb.id=b.reserva_id
                        WHERE ra.estado IN ('vigente','finalizada') AND rb.estado IN ('vigente','finalizada')
                          AND a.inicio < min(b.termino, coalesce(b.fin_reasignacion,b.termino))
                          AND b.inicio < min(a.termino, coalesce(a.fin_reasignacion,a.termino)) LIMIT 1''').fetchone())
                metricas.append(consultar_dashboard(path, corte-timedelta(days=90), corte-timedelta(days=1)))
                # El resumen de la CLI usa el mismo criterio que el KPI Contingencias.
                self.assertEqual(resultado['contingencias'], metricas[-1]['contingencias'])
                antes = path.read_bytes()
                with self.assertRaises(FileExistsError):
                    generar(path, as_of=corte)
                self.assertEqual(path.read_bytes(), antes)
            self.assertEqual(metricas[0], metricas[1])
            self.assertTrue(metricas[0]['capacidad_cobertura_completa'])
            self.assertGreater(metricas[0]['contingencias'], 0)

    def test_cli_no_crea_base_si_no_puede_pedir_clave_en_privado(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'demo.sqlite3'
            resultado = subprocess.run([sys.executable, '-B', '-m', 'scripts.generar_historial_entrega3', '--db', str(path)],
                                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
            self.assertEqual(resultado.returncode, 1)
            self.assertIn('terminal interactiva', resultado.stderr)
            self.assertFalse(path.exists())
