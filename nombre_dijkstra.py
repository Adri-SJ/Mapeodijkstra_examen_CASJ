# -*- coding: utf-8 -*-
"""
Este programa calcula la ruta más corta entre dos puntos en Oaxaca,
usando el algoritmo de Dijkstra. Permite elegir si das las ubicaciones
por dirección o por coordenadas, muestra el tiempo y distancia del recorrido,
y genera un mapa interactivo con la ruta.
Autor: Carlos Adrián
"""

import osmnx as ox        # Para obtener datos de calles y ubicaciones desde OpenStreetMap
import networkx as nx      # Para aplicar el algoritmo de Dijkstra en el grafo
import folium              # Para crear un mapa interactivo del resultado
import re                  # Para procesar cadenas (extraer números como velocidades)
import webbrowser           # Para abrir el mapa en el navegador
import tkinter as tk       # Para la interfaz gráfica
from tkinter import messagebox  # Para mostrar errores o mensajes emergentes

# ------------------------------------------------------------
# CONFIGURACIÓN INICIAL
# ------------------------------------------------------------
# Aquí defino las zonas que cubrirá el mapa. Solo uso áreas cercanas a Oaxaca
#en lugar de todo México, para que la descarga de datos sea más rápida.
ZONAS_INTERES = [
    "Oaxaca de Juárez, Oaxaca, Mexico",
    "Santa Cruz Xoxocotlán, Oaxaca, Mexico",
    "San Raymundo Jalpan, Oaxaca, Mexico",
]

# Si alguna vía no tiene velocidad máxima registrada, tomo una por defecto.
VELOCIDAD_PROM_KMH = 20.0

# Estas opciones ayudan a acelerar futuras cargas de datos.
ox.settings.use_cache = True
ox.settings.log_console = False

# ------------------------------------------------------------
# FUNCIONES AUXILIARES O DE APOYO
# ------------------------------------------------------------

def convertir_maxspeed(valor):
    """Aquí reviso el dato de 'maxspeed' del mapa y lo convierto a km/h"""
    if valor is None:
        return None
    # A veces maxspeed puede ser una lista, como ['30', '50']
    if isinstance(valor, (list, tuple)):
        velocidades = [convertir_maxspeed(v) for v in valor if v]
        return min(velocidades) if velocidades else None

    texto = str(valor).lower()
    match = re.search(r"(\d+(\.\d+)?)", texto)
    if not match:
        return None
    velocidad = float(match.group(1))
    
    # Si está en millas, la convierto a kilómetros.
    if 'mph' in texto:
        velocidad *= 1.60934
    return velocidad


def kmh_a_mps(kmh):
    """Solo convierto de km/h a m/s (esto facilita calcular tiempos)"""
    return kmh * 1000 / 3600


def añadir_tiempo_viaje(G):
    """Aquí recorro todas las calles del grafo para agregarles el tiempo estimado de tránsito"""
    for u, v, k, datos in G.edges(keys=True, data=True):
        dist = float(datos.get('length', 0.0))  # obtengo la distancia en metros
        kmh = convertir_maxspeed(datos.get('maxspeed', None)) or VELOCIDAD_PROM_KMH
        mps = kmh_a_mps(kmh)
        # Calculo el tiempo en segundos que tarda recorrer ese tramo
        datos['tiempo_seg'] = dist / mps if mps > 0 else 0.0


def nodo_mas_cercano(G, lat, lon):
    """Esta función busca el nodo de la red (esquina o intersección)
    más cercano a una latitud/longitud específica."""
    return ox.distance.nearest_nodes(G, X=lon, Y=lat)


def formatear_tiempo(seg):
    """Solo le doy formato al tiempo: minutos o segundos según convenga."""
    if seg < 60:
        return f"{seg:.0f} s"
    return f"{seg / 60:.1f} min"


def preparar_grafo():
    """Aquí construyo el grafo a partir de los lugares que definí arriba.
    Combino las zonas, descargo las calles, y calculo peso por tiempo."""
    gdf = ox.geocode_to_gdf(ZONAS_INTERES)
    union = gdf.unary_union
    grafo = ox.graph_from_polygon(union, network_type='drive', simplify=True)
    grafo = ox.project_graph(grafo, to_crs='EPSG:4326')
    añadir_tiempo_viaje(grafo)
    return grafo

# ------------------------------------------------------------
# FUNCIÓN PRINCIPAL
# ------------------------------------------------------------

def calcular_ruta():
    """Esta parte se ejecuta al presionar el botón de calcular.
    Según el modo, leo las ubicaciones o coordenadas, hago el cálculo,
    y genero el mapa con la ruta."""
    modo = modo_var.get()

    try:
        if modo == 'direcciones':
            # Si el usuario escribió direcciones, las convierto a coordenadas.
            o_txt = entrada_origen_dir.get()
            d_txt = entrada_destino_dir.get()
            o_lat, o_lon = ox.geocode(o_txt + ', Oaxaca, Mexico')
            d_lat, d_lon = ox.geocode(d_txt + ', Oaxaca, Mexico')
        else:
            # Si el usuario eligió modo coordenadas, solo convierto los textos a float.
            o_lat = float(entrada_origen_lat.get())
            o_lon = float(entrada_origen_lon.get())
            d_lat = float(entrada_destino_lat.get())
            d_lon = float(entrada_destino_lon.get())
    except Exception as e:
        messagebox.showerror('Error', f'Formato inválido: {e}')
        return

    # Desactivo mientras calcula para que el usuario no toque repetidamente el botón.
    boton_calcular.config(state='disabled', text='Procesando...')
    root.update()

    try:
        # Aquí construyo el grafo de la ciudad y preparo los datos.
        G = preparar_grafo()
        edges = ox.graph_to_gdfs(G, nodes=False, edges=True)
        bbox = edges.total_bounds
        c_lat = (bbox[1] + bbox[3]) / 2
        c_lon = (bbox[0] + bbox[2]) / 2

        # Encuentro los nodos más cercanos al origen y destino dados.
        n_origen = nodo_mas_cercano(G, o_lat, o_lon)
        n_dest = nodo_mas_cercano(G, d_lat, d_lon)

        # Aquí uso Dijkstra para obtener la ruta más rápida (no la más corta).
        camino = nx.shortest_path(G, n_origen, n_dest, weight='tiempo_seg', method='dijkstra')

        # Calculo distancia y tiempo totales.
        aristas = [G[u][v][0] for u, v in zip(camino[:-1], camino[1:])]
        dist_km = sum(a.get('length', 0.0) for a in aristas) / 1000
        tiempo_total = sum(a.get('tiempo_seg', 0.0) for a in aristas)

        # Muestro los resultados en la interfaz.
        resultado_lbl.config(
            text=f'Distancia total: {dist_km:.2f} km\nTiempo estimado: {formatear_tiempo(tiempo_total)}',
            fg='green'
        )

        # Creo el mapa con Folium, lo centro en Oaxaca.
        mapa = folium.Map(location=[c_lat, c_lon], zoom_start=13, tiles='OpenStreetMap')

        # Pinto cada tramo de la ruta, cambiando el color según la duración.
        for u, v in zip(camino[:-1], camino[1:]):
            datos = G[u][v][0]
            puntos = [(G.nodes[u]['y'], G.nodes[u]['x']), (G.nodes[v]['y'], G.nodes[v]['x'])]
            t = datos.get('tiempo_seg', 0)
            color = 'green' if t < 30 else 'orange' if t < 60 else 'red'
            folium.PolyLine(puntos, color=color, weight=5, tooltip=f'{t:.1f} s').add_to(mapa)

        # Marco los puntos de inicio y fin.
        folium.Marker((o_lat, o_lon), tooltip='Origen', icon=folium.Icon(color='green')).add_to(mapa)
        folium.Marker((d_lat, d_lon), tooltip='Destino', icon=folium.Icon(color='red')).add_to(mapa)

        # Guardo el resultado en archivo y lo abro automáticamente.
        mapa.save('ruta_optima.html')
        webbrowser.open('ruta_optima.html')

    except Exception as e:
        messagebox.showerror('Error', str(e))
    finally:
        boton_calcular.config(state='normal', text='Calcular ruta')

# ------------------------------------------------------------
# FUNCIÓN PARA CAMBIAR ENTRE MODOS (dirección / coordenadas)
# ------------------------------------------------------------
def alternar_campos():
    """Muestra y oculta los campos según el modo elegido."""
    if modo_var.get() == 'direcciones':
        frame_coords.pack_forget()
        frame_dirs.pack(pady=10)
    else:
        frame_dirs.pack_forget()
        frame_coords.pack(pady=10)

# ------------------------------------------------------------
# INTERFAZ GRÁFICA (Tkinter)
# ------------------------------------------------------------
root = tk.Tk()
root.title('Buscador de rutas - Dijkstra')
root.geometry('480x520')
root.resizable(False, False)

# Título principal
tk.Label(root, text='Cálculo de Ruta Óptima', font=('Arial', 15, 'bold')).pack(pady=10)
tk.Label(root, text='Selecciona el modo de entrada:').pack()

# Botones para cambiar de modo
modo_var = tk.StringVar(value='direcciones')
frame_modo = tk.Frame(root)
frame_modo.pack()

tk.Radiobutton(frame_modo, text='Direcciones', variable=modo_var, value='direcciones', command=alternar_campos).grid(row=0, column=0, padx=5)
tk.Radiobutton(frame_modo, text='Coordenadas', variable=modo_var, value='coordenadas', command=alternar_campos).grid(row=0, column=1, padx=5)

# Campos para escribir direcciones
frame_dirs = tk.Frame(root)
tk.Label(frame_dirs, text='Origen:').grid(row=0, column=0, sticky='e', padx=5)
entrada_origen_dir = tk.Entry(frame_dirs, width=40)
entrada_origen_dir.grid(row=0, column=1)
entrada_origen_dir.insert(0, 'Zócalo de Oaxaca')

tk.Label(frame_dirs, text='Destino:').grid(row=1, column=0, sticky='e', padx=5)
entrada_destino_dir = tk.Entry(frame_dirs, width=40)
entrada_destino_dir.grid(row=1, column=1)
entrada_destino_dir.insert(0, 'San Raymundo Jalpan')

frame_dirs.pack(pady=10)

# Campos para coordenadas cuando el usuario quiere ingresar latitud/longitud directamente.
frame_coords = tk.Frame(root)
tk.Label(frame_coords, text='Origen (lat, lon):').grid(row=0, column=0, sticky='e', padx=5)
entrada_origen_lat = tk.Entry(frame_coords, width=10)
entrada_origen_lat.grid(row=0, column=1)
entrada_origen_lat.insert(0, '17.0603')
entrada_origen_lon = tk.Entry(frame_coords, width=10)
entrada_origen_lon.grid(row=0, column=2)
entrada_origen_lon.insert(0, '-96.7253')

tk.Label(frame_coords, text='Destino (lat, lon):').grid(row=1, column=0, sticky='e', padx=5)
entrada_destino_lat = tk.Entry(frame_coords, width=10)
entrada_destino_lat.grid(row=1, column=1)
entrada_destino_lat.insert(0, '17.0200')
entrada_destino_lon = tk.Entry(frame_coords, width=10)
entrada_destino_lon.grid(row=1, column=2)
entrada_destino_lon.insert(0, '-96.7130')

# Botón principal: inicia el cálculo cuando el usuario lo presiona.
boton_calcular = tk.Button(root, text='Calcular ruta', font=('Arial', 12, 'bold'), bg='#0078D7', fg='white', command=calcular_ruta)
boton_calcular.pack(pady=15)

# Aquí se mostrará el resultado (distancia y tiempo)
resultado_lbl = tk.Label(root, text='', font=('Arial', 12))
resultado_lbl.pack(pady=10)

tk.Label(root, text='Desarrollado por Carlos Adrián', font=('Arial', 9, 'italic'), fg='gray').pack(side='bottom', pady=5)

# Finalmente ejecuto la ventana principal.
root.mainloop()
