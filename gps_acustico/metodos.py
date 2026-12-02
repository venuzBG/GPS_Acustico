"""Unico metodo de refinamiento submuestra: interpolacion de Lagrange."""
import numpy as np


def refinar_lagrange(c: np.ndarray, k: int) -> float:
    """Estima el vertice de la parabola de Lagrange en C[k-1], C[k], C[k+1].

    Devuelve el indice con una fraccion de muestra. Si los puntos no definen
    un maximo concavo fiable, conserva el pico discreto.
    """
    if not 1 <= k < len(c)-1:
        return float(k)
    izq, centro, der = float(c[k-1]), float(c[k]), float(c[k+1])
    denominador = izq - 2.0*centro + der
    if not np.isfinite(denominador) or denominador >= -1e-12:
        return float(k)
    delta = 0.5 * (izq - der) / denominador
    if not np.isfinite(delta):
        return float(k)
    return float(k + np.clip(delta, -0.5, 0.5))
