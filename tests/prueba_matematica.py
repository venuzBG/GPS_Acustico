"""Autoprueba reproducible sin hardware, con referencia SIMULADA."""
import csv
import math
from pathlib import Path
import numpy as np
from gps_acustico.analisis import analizar_archivo
from .generar_demo import generar

def main():
    base,verdad=generar()
    _,meta,dets,cal,warns=analizar_archivo(base,d0=2.0,umbral=.47)
    assert cal is not None,(cal,warns)
    assert len(dets)>=28,len(dets)
    te = dict((int(k),float(d)) for k,_,d in verdad)
    error=[]
    for d in dets:
        if d.numero_emision in te and math.isfinite(d.distancia_lagrange):
            error.append(d.distancia_lagrange-te[d.numero_emision])
    print('PRUEBA SIMULADA, NO DATOS FISICOS')
    print('Detecciones:',len(dets))
    print('Frecuencia calibrada:',round(cal['fs_calibrada_hz'],3),'Hz')
    print('Error absoluto promedio:',round(np.mean(np.abs(error))*1000,2),'mm')
    assert np.mean(np.abs(error))<.025,'Error excesivo en simulacion.'
    print('PRUEBA MATEMATICA OK')
if __name__=='__main__':main()
