"""Nucleo matematico del GPS acustico 1D, un parlante.

NO recupera distancia absoluta de un unico tiempo de llegada sin sincronizacion.
Se calibra la frecuencia efectiva y la referencia de distancia con varias
emisiones iniciales mientras el microfono permanece inmovil.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np
from scipy.signal import fftconvolve, find_peaks

from .config import FS_ADC_NOMINAL, PERIODO_S
from .emision import sonido_chirp
from .metodos import refinar_lagrange


@dataclass
class Deteccion:
    indice: int
    indice_lagrange: float
    score: float
    numero_emision: int = 0
    tiempo_s: float = 0.0
    distancia_lagrange: float = float('nan')
    estado: str = 'Detectado'


def cargar_raw(base: Path):
    """Carga diferida; evita poner todos los datos en RAM."""
    base = Path(base).with_suffix('')
    meta = json.loads(base.with_suffix('.json').read_text(encoding='utf-8'))
    y = np.memmap(base.with_suffix('.raw'), mode='r', dtype='<u2')
    return y, meta


def correlacion_normalizada(y: np.ndarray, referencia: np.ndarray) -> np.ndarray:
    """NCC (coeficiente de correlacion normalizado por energia local)."""
    y = np.asarray(y,dtype=np.float64)
    y -= y.mean()
    r = np.asarray(referencia,dtype=np.float64)
    r = r-r.mean()
    prod = fftconvolve(y, r[::-1], mode='valid')
    energia = np.concatenate(([0.], np.cumsum(y*y)))
    local = energia[len(r):] - energia[:-len(r)]
    normalizador = np.sqrt(np.maximum(local,0)*np.sum(r*r)+1e-14)
    c = np.abs(prod) / normalizador
    return np.clip(c,0.,1.)


def detectar_chirps(y, fs=FS_ADC_NOMINAL, umbral=.47, segundos_bloque=2.5):
    """Correlacion por bloques; encuentra tiempos sin crear matrices enormes."""
    n = len(y)
    referencia = sonido_chirp(int(round(fs)))
    M = len(referencia)
    bloque = max(M+1, int(round(segundos_bloque*fs)))
    hallados = []
    inicio = 0
    while inicio < n-M:
        fin = min(n, inicio+bloque+M-1)
        segmento = np.asarray(y[inicio:fin],dtype=np.float64).copy()
        if len(segmento)<=M: break
        c = correlacion_normalizada(segmento, referencia)
        # Sin la superposicion, cada tiempo de llegada se evalua una sola vez.
        picos, props = find_peaks(c, height=umbral,
                  prominence=max(0.09, umbral*0.20),
                  distance=max(1,int(fs*PERIODO_S*0.60)))
        for local in picos:
            global_k = inicio+int(local)
            if global_k >= min(n-M, inicio+bloque):
                continue
            hallados.append(Deteccion(
                indice=global_k,
                indice_lagrange=inicio+refinar_lagrange(c,int(local)),
                score=float(c[local])
            ))
        inicio += bloque
    hallados.sort(key=lambda d:d.indice)
    # Fusiona falsos duplicados de la misma emision.
    lim = int(fs*PERIODO_S*0.62)
    finales=[]
    for d in hallados:
        if finales and d.indice-finales[-1].indice<lim:
            if d.score>finales[-1].score: finales[-1]=d
        else: finales.append(d)
    return finales


def calcular_posiciones(detecciones, fs_nominal: float, distancia_inicial: float,
                         temperatura_c: float=20.0, segundos_calibracion: float=3.1,
                         umbral_error_calibracion_s:float=.004):
    """Reconstruye distancias relativas calibrando frecuencia del receptor IN SITU.

    Primeros ~3s de CHIRPS detectados en quietud a distancia d0 conocida.
    El retardo absoluto emisor/USB se cancela tomando diferencias.
    """
    detecciones = list(detecciones)
    if len(detecciones)<4:
        return None, 'Se necesitan al menos cuatro chirps detectados para calibrar.'
    primero = detecciones[0]
    # Usa tiempo nominal para asignar un indice k de emision, admitiendo huecos.
    for d in detecciones:
        d.numero_emision = int(round((d.indice_lagrange - primero.indice_lagrange) /
                                     (fs_nominal*PERIODO_S)))
        d.tiempo_s = d.indice / fs_nominal
    cal = [d for d in detecciones if d.tiempo_s - primero.tiempo_s <= segundos_calibracion]
    cal = list({d.numero_emision:d for d in cal}.values())
    cal.sort(key=lambda d:d.numero_emision)
    if len(cal)<4:
        return None, 'Menos de cuatro emisiones durante la calibracion inicial inmovil.'
    ks = np.array([d.numero_emision for d in cal],dtype=float)
    ns = np.array([d.indice_lagrange for d in cal],dtype=float)
    p = np.polyfit(ks,ns,1)
    fs_efectivo = float(p[0]/PERIODO_S)
    if not (0.96*fs_nominal <= fs_efectivo <= 1.04*fs_nominal):
        return None, f'Fs calibrada anomala ({fs_efectivo:.1f} Hz). Revisa detecciones.'
    error_s = float(np.max(np.abs(ns - np.polyval(p,ks)))/fs_efectivo)
    if error_s>umbral_error_calibracion_s:
        return None, (f'La calibracion no fue estable (residuo {error_s*1000:.1f} ms). '
                      'No muevas el receptor en los primeros 3 segundos.')
    velocidad = 331.3 + 0.606*temperatura_c
    for d in detecciones:
        emision = d.numero_emision - primero.numero_emision
        dt_l = (d.indice_lagrange - primero.indice_lagrange)/fs_efectivo - emision*PERIODO_S
        d.distancia_lagrange = distancia_inicial + velocidad*dt_l
        if d.distancia_lagrange<0:
            d.estado = 'Fuera de rango (negativa)'
        elif d.distancia_lagrange>200:
            d.estado = 'Fuera de rango (>200m)'
        else:
            d.estado = 'Estimada (relativa)'
    return {'fs_calibrada_hz':fs_efectivo,
            'residuo_calibracion_ms':error_s*1000,
            'velocidad_sonido_m_s':velocidad,
            'numero_calibracion':len(cal)}, None


def analizar_archivo(base: Path, d0=2.0, temperatura=20.0,
                    umbral=.47, dur_cal=3.1):
    y,meta = cargar_raw(base)
    fs = float(meta.get('fs_nominal_hz',FS_ADC_NOMINAL))
    detecciones = detectar_chirps(y,fs,umbral)
    advertencias=[]
    if detecciones:
        inicio = detecciones[0].indice_lagrange
        for d in detecciones:
            d.tiempo_s = d.indice / fs
            d.numero_emision = round((d.indice_lagrange - inicio)/(fs*PERIODO_S))
    if (not meta.get('temporizacion_valida_sin_perdidas', False)
            or meta.get('tramas_perdidas') or meta.get('desbordamientos_adc')
            or meta.get('error_captura')):
        advertencias.append('Captura incompleta o sin metadatos de continuidad: no se muestran distancias.')
        return y, meta, detecciones, None, advertencias
    if meta.get('fs_real_hz') is None:
        advertencias.append('Fs nominal; calibracion relativa en primeras emisiones.')
    calibracion,error = calcular_posiciones(detecciones,fs,d0,temperatura,dur_cal)
    if error:
        advertencias.append(error)
    return y,meta,detecciones,calibracion,advertencias
