"""Dos graficas: grabacion completa y distancia-tiempo con Pt1, Pt2, ..."""
from dataclasses import dataclass
import math

from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
import numpy as np

from .config import CHIRP_DUR_S

COLORES = {'Se aleja': '#A2E6A0', 'Se acerca': '#8ADDFA',
           'Sin cambio apreciable': '#CED7E1', 'Inicio': '#CED7E1'}
TOL_MOVIMIENTO_M = 0.02


@dataclass(frozen=True)
class Punto:
    id: str
    deteccion: object
    movimiento: str

    @property
    def distancia(self):
        return self.deteccion.distancia_lagrange

    def fila(self):
        d = self.deteccion
        return (self.id, f'{d.tiempo_s:.3f}', f'{self.distancia:.6f}',
                self.movimiento, f'{d.score:.3f}')


def construir_puntos(detecciones):
    puntos = []
    anterior = None
    for d in detecciones:
        if d.estado != 'Estimada (relativa)' or not math.isfinite(d.distancia_lagrange):
            continue
        delta = d.distancia_lagrange - anterior if anterior is not None else 0
        estado = ('Inicio' if anterior is None else 'Se aleja' if delta > TOL_MOVIMIENTO_M
                  else 'Se acerca' if delta < -TOL_MOVIMIENTO_M else 'Sin cambio apreciable')
        puntos.append(Punto(f'Pt{len(puntos) + 1}', d, estado))
        anterior = d.distancia_lagrange
    return puntos


def envolvente(y, fs, max_puntos=8500):
    if len(y) <= max_puntos:
        return np.arange(len(y)) / fs, y
    ancho = math.ceil(len(y) / (max_puntos // 2))
    n = len(y) // ancho
    bloques = y[:n * ancho].reshape(n, ancho)
    indices = np.column_stack((bloques.argmin(axis=1), bloques.argmax(axis=1)))
    indices.sort(axis=1)
    indices = (indices + np.arange(n)[:, None] * ancho).ravel()
    if len(y) % ancho:
        resto = y[n * ancho:]
        indices = np.r_[indices, n * ancho + np.sort([resto.argmin(), resto.argmax()])]
    return indices / fs, y[indices]


class Graficas:
    def __init__(self, figura):
        self.fig = figura
        rejilla = figura.add_gridspec(2, 1, height_ratios=[1.25, 1.0],
                                     top=.93, bottom=.12, left=.09, right=.97, hspace=.49)
        self.audio = figura.add_subplot(rejilla[0])
        self.tiempo = figura.add_subplot(rejilla[1])
        self.dispersion = self.cursor = self.resalte = self.rotulo = None
        self.etiquetas = []

    def dibujar(self, raw, meta, detecciones, puntos, analizada):
        for ax in (self.audio, self.tiempo):
            ax.clear()
            ax.grid(color='#e1e8ef', lw=.75)
            ax.set_axisbelow(True)
            ax.spines[['top', 'right']].set_visible(False)
            ax.tick_params(labelsize=8)
        prefijo = 'Simulación · ' if meta.get('simulado') else ''
        self.audio.set(title=prefijo + 'Grabación completa (chirps detectados en rojo)',
                       ylabel='ADC crudo', xlabel='Tiempo nominal (s)')
        self.tiempo.set(title='Distancia al parlante vs. tiempo · Interpolación de Lagrange',
                        xlabel='Tiempo nominal (s)', ylabel='Distancia relativa (m)')
        for ax in (self.audio, self.tiempo):
            ax.title.set_fontsize(10)
            ax.xaxis.label.set_fontsize(9)
            ax.yaxis.label.set_fontsize(9)
        self.dispersion = self.cursor = self.resalte = self.rotulo = None
        self.etiquetas = []
        if raw is not None and len(raw):
            fs = float(meta.get('fs_nominal_hz', 32000))
            duracion = len(raw) / fs
            x, y = envolvente(raw, fs)
            self.audio.plot(x, y, color='#597D9B', lw=.65, label='Grabación completa')
            segmentos = []
            for d in detecciones:
                ini = d.indice
                fin = min(len(raw), ini + int(CHIRP_DUR_S * fs))
                if fin > ini:
                    t, valores = envolvente(raw[ini:fin], fs, 220)
                    segmentos.append(np.column_stack((ini / fs + t, valores)))
            if segmentos:
                self.audio.add_collection(LineCollection(segmentos, colors='#DD5246',
                                          linewidths=.95, label='Chirps detectados'))
            self.audio.set_xlim(0, duracion)
            self.audio.legend(loc='upper right', fontsize=8, ncol=2)
            self.tiempo.set_xlim(0, duracion)
        if not puntos:
            aviso = ('No hay distancias válidas para esta captura.' if analizada else
                     'Graba o abre una captura para empezar.' if raw is None else
                     'Pulsa Analizar y ubicar.')
            self.tiempo.text(.5, .5, aviso, transform=self.tiempo.transAxes,
                             ha='center', va='center', fontsize=9, color='#476077')
            return

        tiempos, distancias = [], []
        anterior = None
        for p in puntos:
            d = p.deteccion
            if anterior is not None and d.numero_emision - anterior > 1:
                tiempos.append(np.nan)
                distancias.append(np.nan)
            tiempos.append(d.tiempo_s)
            distancias.append(p.distancia)
            anterior = d.numero_emision
        self.tiempo.plot(tiempos, distancias, color='#266A9C', lw=1.3,
                         alpha=.75, label='Distancia (Lagrange)', zorder=2)
        coords_x = [p.deteccion.tiempo_s for p in puntos]
        coords_y = [p.distancia for p in puntos]
        self.dispersion = self.tiempo.scatter(
            coords_x, coords_y,
            c=[COLORES[p.movimiento] for p in puntos],
            s=48, edgecolors='#375668', linewidths=.8, zorder=4,
            picker=6)
        # Todos los puntos se identifican sobre distancia-tiempo. Si una grabación
        # tiene muchísimos puntos, se rotulan algunos para mantener legibilidad;
        # la tabla inferior conserva el nombre de TODOS los puntos.
        salto = max(1, math.ceil(len(puntos) / 45))
        for i, p in enumerate(puntos):
            if i % salto != 0 and i != len(puntos)-1:
                continue
            dy = 9 if i % 2 == 0 else -12
            self.etiquetas.append(self.tiempo.annotate(
                p.id, (p.deteccion.tiempo_s, p.distancia),
                xytext=(0, dy), textcoords='offset points',
                ha='center', va='bottom' if dy > 0 else 'top',
                fontsize=7, color='#16374d', zorder=5))
        referencias = [
            Line2D([], [], color='#266A9C', lw=1.3, label='Lagrange'),
            Line2D([], [], marker='o', ls='', markerfacecolor=COLORES['Se aleja'],
                   markeredgecolor='#375668', label='Se aleja'),
            Line2D([], [], marker='o', ls='', markerfacecolor=COLORES['Se acerca'],
                   markeredgecolor='#375668', label='Se acerca'),
            Line2D([], [], marker='o', ls='', markerfacecolor=COLORES['Inicio'],
                   markeredgecolor='#375668', label='Inicio / cambio leve')]
        self.tiempo.legend(handles=referencias, loc='best', fontsize=7, ncol=2)
        self.tiempo.margins(y=.18)
        self.cursor = self.tiempo.axvline(0, color='#144665', lw=1,
                                         ls='--', visible=False, zorder=3)
        self.resalte, = self.tiempo.plot([], [], 'o', ms=13, mfc='none',
                                        mec='#173B57', mew=1.7, zorder=7)
        self.rotulo = self.tiempo.annotate('', (0, 0), xytext=(9, 16),
                        textcoords='offset points', fontsize=8, color='white',
                        bbox={'fc': '#173B57', 'ec': 'none', 'pad': 2},
                        visible=False, zorder=8)

    def seleccionar(self, i, punto):
        x = punto.deteccion.tiempo_s
        y = punto.distancia
        self.resalte.set_data([x], [y])
        self.rotulo.xy = x, y
        self.rotulo.set_text(f'{punto.id} · {y:.6f} m')
        self.rotulo.set_visible(True)
        self.cursor.set_xdata([x, x])
        self.cursor.set_visible(True)
