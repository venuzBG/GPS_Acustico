"""Ventana de escritorio y coordinación de tareas en segundo plano."""
from bisect import bisect_right
from pathlib import Path
import math
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .analisis import analizar_archivo, cargar_raw
from .captura import grabar
from .graficas import Graficas, construir_puntos

PROYECTO = Path(__file__).resolve().parent.parent


class Ventana:
    def __init__(self, raiz):
        self.raiz = raiz
        raiz.title('GPS acústico | Un parlante')
        raiz.geometry('1120x790')
        raiz.minsize(780, 600)
        self.cola = queue.Queue()
        self.base = None
        self.puntos = []
        self.tiempos = []
        self.reproduccion = None
        self.ajustando = False
        self._crear()
        self._mostrar(None, {}, [], None)
        self.raiz.after(100, self._leer_cola)

    def _crear(self):
        estilo = ttk.Style(self.raiz)
        estilo.theme_use('clam')
        estilo.configure('TFrame', background='#F3F7FA')
        estilo.configure('TLabel', background='#F3F7FA', foreground='#294960')
        estilo.configure('TLabelframe', background='#F3F7FA')
        estilo.configure('TLabelframe.Label', background='#F3F7FA', foreground='#21465F')
        estilo.configure('Principal.TButton', background='#176385', foreground='white',
                          padding=(17, 6), font=('Segoe UI', 10, 'bold'))
        estilo.map('Principal.TButton', background=[('disabled','#91A6B2'), ('active','#0F506E')])
        estilo.configure('Treeview', rowheight=23, font=('Segoe UI', 9))
        self.raiz.configure(bg='#F3F7FA')
        portada = ttk.Frame(self.raiz, padding=(14, 8, 14, 2))
        portada.pack(fill='x')
        ttk.Label(portada, text='GPS acústico · Un parlante',
                  font=('Segoe UI', 16, 'bold')).pack(anchor='w')
        ttk.Label(portada, text='ESP32-S3 por USB  ·  Chirp por la salida de sonido de Windows').pack(anchor='w')

        config = ttk.Frame(self.raiz, padding=(10, 3))
        config.pack(fill='x')
        self.puerto = tk.StringVar(value='COM7')
        self.duracion = tk.StringVar(value='20')
        self.d0 = tk.StringVar(value='2.0')
        self.temp = tk.StringVar(value='20')
        self.umbral = tk.StringVar(value='0.47')
        for i, (titulo, variable) in enumerate([
                ('Puerto COM', self.puerto), ('Duración (s)', self.duracion),
                ('Distancia inicial (m)', self.d0), ('Temperatura (°C)', self.temp),
                ('Correlación mínima', self.umbral)]):
            ttk.Label(config, text=titulo).grid(row=0, column=i, sticky='w', padx=5)
            ttk.Entry(config, textvariable=variable, width=12).grid(row=1, column=i, sticky='we', padx=5)

        acciones = ttk.Frame(self.raiz, padding=(12, 4, 12, 1))
        acciones.pack(fill='x')
        self.b_grabar = ttk.Button(acciones, text='Grabar', command=self.grabar, style='Principal.TButton')
        self.b_abrir = ttk.Button(acciones, text='Abrir grabación', command=self.abrir)
        self.b_analizar = ttk.Button(acciones, text='Analizar y ubicar', command=self.analizar, state='disabled')
        for b in (self.b_grabar, self.b_abrir, self.b_analizar):
            b.pack(side='left', padx=(2, 6))
        self.estado = tk.StringVar(value='Listo. Selecciona el parlante Bluetooth como salida de Windows.')
        ttk.Label(self.raiz, padding=(14, 2, 14, 5), textvariable=self.estado,
                  wraplength=745).pack(fill='x')

        figura = Figure(figsize=(10, 5), dpi=100, facecolor='#FFFFFF')
        self.graficas = Graficas(figura)
        self.lienzo = FigureCanvasTkAgg(figura, master=self.raiz)
        self.lienzo.get_tk_widget().pack(fill='both', expand=True, padx=10)
        self.lienzo.mpl_connect('pick_event', self._clic_punto)

        recorrido = ttk.Frame(self.raiz, padding=(12, 4, 12, 2))
        recorrido.pack(fill='x')
        self.b_play = ttk.Button(recorrido, text='Reproducir recorrido', command=self._play, state='disabled')
        self.b_play.pack(side='left', padx=(0, 8))
        self.escala = ttk.Scale(recorrido, from_=0, to=1, command=self._mover_slider, state='disabled')
        self.escala.pack(side='left', fill='x', expand=True)
        self.indicador = ttk.Label(recorrido, text='Sin posiciones', width=26, anchor='e')
        self.indicador.pack(side='right', padx=(6, 0))

        marco = ttk.LabelFrame(self.raiz, text='Distancias por punto · 6 decimales',
                              padding=(7, 2, 7, 5))
        marco.pack(fill='x', padx=12, pady=(0, 8))
        columnas = [('punto','Punto',67), ('t','Tiempo (s)',100),
                    ('l','Distancia Lagrange (m)',180),
                    ('mov','Movimiento',145), ('c','Correlación',100)]
        self.tabla = ttk.Treeview(marco, columns=[c[0] for c in columnas], show='headings',
                                  height=4, selectmode='browse')
        for clave, titulo, ancho in columnas:
            self.tabla.heading(clave, text=titulo)
            self.tabla.column(clave, width=ancho, anchor='center')
        self.tabla.tag_configure('Se aleja', background='#ECF9EC')
        self.tabla.tag_configure('Se acerca', background='#E8F8FE')
        self.tabla.bind('<<TreeviewSelect>>', self._seleccion_tabla)
        scroll = ttk.Scrollbar(marco, orient='vertical', command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=scroll.set)
        self.tabla.pack(side='left', fill='x', expand=True)
        scroll.pack(side='right', fill='y')

    def _valores(self):
        d0, temp, umbral = (float(x.get().strip().replace(',', '.'))
                            for x in (self.d0, self.temp, self.umbral))
        if not all(math.isfinite(x) for x in (d0, temp, umbral)) or not (
                d0 >= 0 and -30 <= temp <= 65 and .05 <= umbral <= .95):
            raise ValueError('Indica una distancia ≥ 0 m, temperatura de −30 a 65 °C y correlación de 0.05 a 0.95.')
        return d0, temp, umbral

    def _ocupar(self, ocupada):
        for b in (self.b_grabar, self.b_abrir, self.b_analizar):
            b.configure(state='disabled' if ocupada else 'normal')
        if not ocupada and self.base is None:
            self.b_analizar.configure(state='disabled')

    def _lanzar(self, clase, funcion):
        self._ocupar(True)

        def trabajo():
            try:
                self.cola.put((clase, funcion()))
            except Exception as exc:
                self.cola.put(('error', f'{type(exc).__name__}: {exc}'))

        threading.Thread(target=trabajo, daemon=True).start()

    def grabar(self):
        try:
            parametros = self._valores()
            dur = float(self.duracion.get().replace(',', '.'))
            puerto = self.puerto.get().strip()
            if not 8 <= dur <= 600 or not puerto:
                raise ValueError('Indica un puerto COM y una duración de 8 a 600 segundos.')
        except ValueError as exc:
            messagebox.showerror('Configuración', str(exc))
            return
        self._pausa()
        self.estado.set('Preparando la salida de audio…')

        def trabajo():
            base, meta = grabar(puerto, dur, PROYECTO / 'grabaciones',
                               lambda s: self.cola.put(('estado', s)))
            if not meta['muestras_recibidas']:
                raise RuntimeError(meta['error_captura'] or 'No llegaron muestras del receptor.')
            self.cola.put(('estado', 'Detectando chirps y calculando distancias…'))
            return base, analizar_archivo(base, *parametros)

        self._lanzar('analizada', trabajo)

    def abrir(self):
        carpeta = PROYECTO / 'grabaciones'
        ruta = filedialog.askopenfilename(title='Abrir grabación', initialdir=carpeta if carpeta.exists() else PROYECTO,
                                          filetypes=[('Grabación RAW', '*.raw')])
        if not ruta:
            return
        base = Path(ruta).with_suffix('')
        self.estado.set('Abriendo grabación…')
        self._lanzar('abierta', lambda: (base, cargar_raw(base)))

    def analizar(self):
        if self.base is None:
            return
        try:
            parametros = self._valores()
        except ValueError as exc:
            messagebox.showerror('Configuración', str(exc))
            return
        base = self.base
        self.estado.set('Detectando chirps y calculando distancias…')
        self._lanzar('analizada', lambda: (base, analizar_archivo(base, *parametros)))

    def _leer_cola(self):
        try:
            while True:
                evento, dato = self.cola.get_nowait()
                if evento == 'estado':
                    self.estado.set(dato)
                    continue
                if evento == 'error':
                    self.estado.set(dato)
                    self._ocupar(False)
                    messagebox.showerror('GPS acústico', dato)
                    continue
                self.base, datos = dato
                if evento == 'abierta':
                    raw, meta = datos
                    self._mostrar(raw, meta, [], None)
                    tipo = 'Simulación' if meta.get('simulado') else self.base.name
                    self.estado.set(f'{tipo} · {len(raw):,} muestras. Pulsa Analizar y ubicar.')
                else:
                    raw, meta, dets, cal, avisos = datos
                    self._mostrar(raw, meta, dets, cal, analizada=True)
                    tipo = 'Simulación' if meta.get('simulado') else self.base.name
                    resumen = f'{tipo} · {len(dets)} chirps · {len(self.puntos)} posiciones'
                    if not cal and avisos:
                        resumen += ' · ' + avisos[-1]
                    elif cal and not self.puntos:
                        resumen += ' · Ninguna distancia válida.'
                    self.estado.set(resumen)
                self._ocupar(False)
        except queue.Empty:
            pass
        self.raiz.after(100, self._leer_cola)

    def _mostrar(self, raw, meta, dets, cal, analizada=False):
        self._pausa()
        self.puntos = construir_puntos(dets) if cal else []
        self.tiempos = [p.deteccion.tiempo_s for p in self.puntos]
        self.graficas.dibujar(raw, meta, dets, self.puntos, analizada)
        for i in self.tabla.get_children():
            self.tabla.delete(i)
        for p in self.puntos:
            self.tabla.insert('', 'end', iid=p.id, values=p.fila(), tags=(p.movimiento,))
        habilitado = 'normal' if self.puntos else 'disabled'
        self.b_play.configure(state=habilitado)
        self.fin_captura = len(raw) / float(meta.get('fs_nominal_hz', 32000)) if raw is not None else 1.0
        self.escala.configure(state=habilitado, to=self.fin_captura)
        if self.puntos:
            self._seleccionar(0)
        else:
            self.indicador.configure(text='Sin posiciones')
        self.lienzo.draw_idle()

    def _seleccionar(self, i, mover=True):
        p = self.puntos[i]
        if mover:
            self.ajustando = True
            self.escala.set(p.deteccion.tiempo_s)
            self.ajustando = False
        self.graficas.seleccionar(i, p)
        if self.tabla.selection() != (p.id,):
            self.tabla.selection_set(p.id)
            self.tabla.see(p.id)
        self.indicador.configure(text=f'{p.id} · {p.distancia:.6f} m')
        self.lienzo.draw_idle()

    def _seleccion_tabla(self, _evento):
        selec = self.tabla.selection()
        if selec and self.graficas.rotulo is not None and (
                not self.graficas.rotulo.get_visible() or not self.graficas.rotulo.get_text().startswith(selec[0] + ' · ')):
            self._pausa()
            self._seleccionar(int(selec[0][2:]) - 1)

    def _clic_punto(self, evento):
        if evento.artist is self.graficas.dispersion and len(evento.ind):
            self._pausa()
            self._seleccionar(int(evento.ind[0]))

    def _mover_slider(self, valor):
        if self.puntos and not self.ajustando:
            self._pausa()
            self._posicion_play(float(valor))

    def _posicion_play(self, t):
        i = bisect_right(self.tiempos, t) - 1
        if i >= 0:
            self._seleccionar(min(i, len(self.puntos)-1), mover=False)
        else:
            if self.graficas.resalte is not None:
                self.graficas.resalte.set_data([], [])
            if self.graficas.rotulo is not None:
                self.graficas.rotulo.set_visible(False)
            if self.graficas.cursor is not None:
                self.graficas.cursor.set_visible(False)
            if self.tabla.selection():
                self.tabla.selection_remove(*self.tabla.selection())
            self.indicador.configure(text='Antes del primer punto')
            self.lienzo.draw_idle()

    def _play(self):
        if self.reproduccion is not None:
            self._pausa()
            return
        self.b_play.configure(text='Pausar recorrido')
        desde = float(self.escala.get())
        if desde <= self.tiempos[0] + .01 or desde >= self.fin_captura - .05:
            desde = 0.0
        inicio = time.monotonic() - desde

        def paso():
            t = min(self.fin_captura, time.monotonic() - inicio)
            self.ajustando = True
            self.escala.set(t)
            self.ajustando = False
            self._posicion_play(t)
            if t < self.fin_captura:
                self.reproduccion = self.raiz.after(85, paso)
            else:
                self.reproduccion = None
                self.b_play.configure(text='Reproducir recorrido')

        paso()

    def _pausa(self):
        if self.reproduccion is not None:
            self.raiz.after_cancel(self.reproduccion)
            self.reproduccion = None
        self.b_play.configure(text='Reproducir recorrido')


def main():
    raiz = tk.Tk()
    Ventana(raiz)
    raiz.mainloop()
