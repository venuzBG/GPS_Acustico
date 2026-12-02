"""Pruebas de integración sin ESP32, Bluetooth ni servidor gráfico."""
import io
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from gps_acustico.analisis import analizar_archivo, Deteccion
from gps_acustico.captura import grabar, leer_trama
from gps_acustico.graficas import Graficas, construir_puntos

BASE = Path(__file__).resolve().parent / 'fixtures' / 'DEMO_SIMULADA'


class ProyectoTests(unittest.TestCase):
    def test_analisis_fixture_y_etiquetas(self):
        y, m, dets, cal, avisos = analizar_archivo(BASE)
        self.assertIsNotNone(cal, avisos)
        self.assertEqual(len(dets), 32)
        puntos = construir_puntos(dets)
        self.assertEqual([p.id for p in puntos], [f'Pt{i}' for i in range(1, 33)])
        self.assertIn('Se aleja', [p.movimiento for p in puntos])
        self.assertIn('Se acerca', [p.movimiento for p in puntos])
        for p in puntos:
            self.assertRegex(p.fila()[2], r'^\d+\.\d{6}$')
            self.assertEqual(len(p.fila()), 5)

    def test_distancia_tiempo_etiquetas_seleccion(self):
        dets = []
        for k,d in enumerate([2, 2.005, 9, 12, 10]):
            dets.append(Deteccion(k*19200,k*19200,.98,k,k*.6,d,'Estimada (relativa)'))
        puntos = construir_puntos(dets)
        self.assertEqual([p.movimiento for p in puntos],
                         ['Inicio','Sin cambio apreciable','Se aleja','Se aleja','Se acerca'])
        fig = Figure(figsize=(11, 5))
        canvas = FigureCanvasAgg(fig)
        graficas = Graficas(fig)
        graficas.dibujar(np.zeros(96000), {'fs_nominal_hz': 32000}, dets, puntos, True)
        graficas.seleccionar(3, puntos[3])
        canvas.draw()
        self.assertEqual(len(fig.axes), 2)
        self.assertEqual(float(graficas.dispersion.get_offsets()[3, 1]), 12)
        self.assertAlmostEqual(float(graficas.dispersion.get_offsets()[3, 0]), 1.8)
        self.assertIn('Pt4', graficas.rotulo.get_text())
        self.assertIn('Pt4', [e.get_text() for e in graficas.etiquetas])

    def test_captura_danada_retiene_chirps_no_posiciones(self):
        with TemporaryDirectory() as t:
            base = Path(t) / 'prueba'
            base.with_suffix('.raw').write_bytes(BASE.with_suffix('.raw').read_bytes())
            metadata = json.loads(BASE.with_suffix('.json').read_text())
            metadata['tramas_perdidas'] = 1
            base.with_suffix('.json').write_text(json.dumps(metadata))
            _, _, dets, cal, _ = analizar_archivo(base)
            self.assertEqual(len(dets), 32)
            self.assertIsNone(cal)
            self.assertEqual(construir_puntos(dets), [])
            self.assertGreater(dets[0].tiempo_s, 0)

    def test_trama_usb(self):
        paquete = b'ruidoGPA1' + struct.pack('<IIIHH',19,0,2,1500,1750)
        self.assertEqual(leer_trama(io.BytesIO(paquete)), (19,0,2,struct.pack('<HH',1500,1750)))

    def test_grabar_inicia_serie_emite_y_guarda(self):
        serie = Mock()
        clase = Mock()
        clase.return_value.__enter__ = Mock(return_value=serie)
        clase.return_value.__exit__ = Mock(return_value=False)
        sd = SimpleNamespace(query_devices=Mock(return_value={'name':'Salida simulada'}),
                             check_output_settings=Mock(), play=Mock(), stop=Mock())
        class ErrorSerie(Exception):
            pass
        mod = SimpleNamespace(Serial=clase, SerialException=ErrorSerie)
        paquete = (0, 0, 2, struct.pack('<HH',1500,1750))
        with TemporaryDirectory() as t, patch.dict('sys.modules', {'serial': mod, 'sounddevice':sd}), \
                patch('gps_acustico.captura.leer_trama', return_value=paquete), \
                patch('gps_acustico.captura.time', SimpleNamespace(sleep=lambda t:None,
                                             monotonic=Mock(side_effect=[30.0, 38.0]))):
            base, meta = grabar('COM7', 8, Path(t), Mock())
            self.assertEqual([x.args[0] for x in serie.write.call_args_list], [b'START\n', b'STOP\n'])
            self.assertEqual(base.with_suffix('.raw').read_bytes(), paquete[3])
            self.assertTrue((base.parent / meta['audio_emisor']).is_file())
            self.assertTrue(meta['temporizacion_valida_sin_perdidas'])
            sd.play.assert_called_once()
            sd.stop.assert_called_once()


if __name__ == '__main__':
    unittest.main()
