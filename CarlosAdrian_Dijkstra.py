# -*- coding: utf-8 -*-
"""
Aplicación para determinar la ruta más eficiente entre dos puntos en Oaxaca.
La lógica usa una versión propia del algoritmo de Dijkstra escrita desde cero.
El usuario puede ingresar direcciones o coordenadas, y el sistema genera
un mapa interactivo con la distancia y tiempo estimados.
Autor: Carlos Adrián
"""

import osmnx as ox
import folium
import re
import heapq
import webbrowser
import tkinter as tk
from tkinter import messagebox

# -------------------------------------------------
# CONFIGURACIÓN Y CONSTANTES
# -------------------------------------------------
ZONAS_OBJETIVO = [
    "Oaxaca de Juárez, Oaxaca, Mexico",
    "Santa Cruz Xoxocotlán, Oaxaca, Mexico",
    "San Raymundo Jalpan, Oaxaca, Mexico",
]

VELOCIDAD_BASE = 20.0  # km/h promedio
ox.settings.use_cache = True
ox.settings.log_console = False


# -------------------------------------------------
# FUNCIONES DE SOPORTE
# -------------------------------------------------
def extraer_velocidad(valor):
    """Analiza el campo 'maxspeed' y lo convierte a km/h."""
    if not valor:
        return None
    if isinstance(valor, (list, tuple)):
        convertidos = [extraer_velocidad(v) for v in valor if v]
        return min(convertidos) if convertidos else None

    texto = str(valor).lower()
    coincidencia = re.search(r"(\d+(?:\.\d+)?)", texto)
    if not coincidencia:
        return None
    vel = float(coincidencia.group(1))
    if "mph" in texto:
        vel *= 1.60934
    return vel


def kmh_a_mps(kmh):
    """Convierte km/h a m/s."""
    return kmh * 1000 / 3600


def asignar_tiempos_viaje(mapa_red):
    """Añade a cada arista su tiempo estimado de recorrido."""
    for u, v, k, datos in mapa_red.edges(keys=True, data=True):
        distancia = datos.get("length", 0.0)
        kmh = extraer_velocidad(datos.get("maxspeed")) or VELOCIDAD_BASE
        mps = kmh_a_mps(kmh)
        datos["segundos"] = distancia / mps if mps > 0 else 0.0


def obtener_nodo(G, lat, lon):
    """Encuentra el nodo más próximo al punto especificado."""
    return ox.distance.nearest_nodes(G, X=lon, Y=lat)


def tiempo_legible(seg):
    """Transforma segundos a formato legible."""
    return f"{seg:.0f} s" if seg < 60 else f"{seg / 60:.1f} min"


def construir_mapa_base():
    """Descarga la red vial de Oaxaca y la prepara."""
    poligono = ox.geocode_to_gdf(ZONAS_OBJETIVO).unary_union
    red = ox.graph_from_polygon(poligono, network_type="drive", simplify=True)
    red = ox.project_graph(red, to_crs="EPSG:4326")
    asignar_tiempos_viaje(red)
    return red


# -------------------------------------------------
# DIJKSTRA DESDE CERO
# -------------------------------------------------
def dijkstra_propio(grafo, origen, destino):
    """Implementación pura del algoritmo de Dijkstra."""
    dist = {n: float("inf") for n in grafo.nodes()}
    previo = {}
    dist[origen] = 0
    cola = [(0, origen)]

    while cola:
        actual_dist, nodo = heapq.heappop(cola)
        if actual_dist > dist[nodo]:
            continue
        if nodo == destino:
            break
        for vecino, datos in grafo[nodo].items():
            peso = list(datos.values())[0].get("segundos", 1.0)
            nueva_dist = actual_dist + peso
            if nueva_dist < dist.get(vecino, float("inf")):
                dist[vecino] = nueva_dist
                previo[vecino] = nodo
                heapq.heappush(cola, (nueva_dist, vecino))

    # Reconstrucción del camino
    ruta = []
    nodo = destino
    while nodo in previo or nodo == origen:
        ruta.insert(0, nodo)
        nodo = previo.get(nodo)
        if nodo is None:
            break
    return ruta


# -------------------------------------------------
# FUNCIÓN PRINCIPAL
# -------------------------------------------------
def calcular_camino():
    """Recoge los datos del usuario, calcula el camino y genera el mapa."""
    modo = modo_seleccion.get()
    try:
        if modo == "direcciones":
            origen_str = entrada_origen_dir.get()
            destino_str = entrada_destino_dir.get()
            o_lat, o_lon = ox.geocode(origen_str + ", Oaxaca, Mexico")
            d_lat, d_lon = ox.geocode(destino_str + ", Oaxaca, Mexico")
        else:
            o_lat, o_lon = float(in_origen_lat.get()), float(in_origen_lon.get())
            d_lat, d_lon = float(in_destino_lat.get()), float(in_destino_lon.get())
    except Exception as e:
        messagebox.showerror("Error", f"Datos no válidos: {e}")
        return

    btn_calcular.config(state="disabled", text="Procesando...")
    root.update()

    try:
        grafo = construir_mapa_base()
        limites = ox.graph_to_gdfs(grafo, nodes=False, edges=True).total_bounds
        centro_lat = (limites[1] + limites[3]) / 2
        centro_lon = (limites[0] + limites[2]) / 2

        nodo_origen = obtener_nodo(grafo, o_lat, o_lon)
        nodo_destino = obtener_nodo(grafo, d_lat, d_lon)
        camino = dijkstra_propio(grafo, nodo_origen, nodo_destino)

        if not camino:
            messagebox.showwarning("Aviso", "No se encontró una ruta válida.")
            return

        # Resultados
        aristas = [grafo[u][v][0] for u, v in zip(camino[:-1], camino[1:])]
        km_total = sum(a.get("length", 0.0) for a in aristas) / 1000
        seg_total = sum(a.get("segundos", 0.0) for a in aristas)

        lbl_resultado.config(
            text=f"🚗 Distancia: {km_total:.2f} km\n⏱ Tiempo estimado: {tiempo_legible(seg_total)}",
            fg="green",
        )

        # Construcción del mapa
        mapa = folium.Map(location=[centro_lat, centro_lon], zoom_start=13, tiles="CartoDB positron")
        for u, v in zip(camino[:-1], camino[1:]):
            arco = grafo[u][v][0]
            coord = [(grafo.nodes[u]["y"], grafo.nodes[u]["x"]), (grafo.nodes[v]["y"], grafo.nodes[v]["x"])]
            dur = arco.get("segundos", 0)
            color = "green" if dur < 30 else "orange" if dur < 60 else "red"
            folium.PolyLine(coord, color=color, weight=5, tooltip=f"{dur:.1f} s").add_to(mapa)

        # Marcadores
        folium.Marker((o_lat, o_lon), tooltip="Origen", icon=folium.Icon(color="green")).add_to(mapa)
        folium.Marker((d_lat, d_lon), tooltip="Destino", icon=folium.Icon(color="red")).add_to(mapa)

        mapa.save("trayecto_oaxaca.html")
        webbrowser.open("trayecto_oaxaca.html")

    except Exception as e:
        messagebox.showerror("Error", str(e))
    finally:
        btn_calcular.config(state="normal", text="Calcular ruta")


# -------------------------------------------------
# INTERFAZ (Tkinter)
# -------------------------------------------------
root = tk.Tk()
root.title("Trazar ruta eficiente - Dijkstra")
root.geometry("480x520")
root.resizable(False, False)

tk.Label(root, text="Búsqueda de Camino Más Eficiente", font=("Arial", 15, "bold")).pack(pady=10)
tk.Label(root, text="Selecciona modo de entrada:").pack()

modo_seleccion = tk.StringVar(value="direcciones")
modos = tk.Frame(root)
modos.pack()

tk.Radiobutton(modos, text="Direcciones", variable=modo_seleccion, value="direcciones",
               command=lambda: cambiar_modo("direcciones")).grid(row=0, column=0, padx=5)
tk.Radiobutton(modos, text="Coordenadas", variable=modo_seleccion, value="coordenadas",
               command=lambda: cambiar_modo("coordenadas")).grid(row=0, column=1, padx=5)

def cambiar_modo(modo):
    if modo == "direcciones":
        seccion_coords.pack_forget()
        seccion_dirs.pack(pady=10)
    else:
        seccion_dirs.pack_forget()
        seccion_coords.pack(pady=10)

# Entradas por dirección
seccion_dirs = tk.Frame(root)
tk.Label(seccion_dirs, text="Punto de partida:").grid(row=0, column=0, padx=5, sticky="e")
entrada_origen_dir = tk.Entry(seccion_dirs, width=40)
entrada_origen_dir.grid(row=0, column=1)
entrada_origen_dir.insert(0, "Zócalo de Oaxaca")

tk.Label(seccion_dirs, text="Destino final:").grid(row=1, column=0, padx=5, sticky="e")
entrada_destino_dir = tk.Entry(seccion_dirs, width=40)
entrada_destino_dir.grid(row=1, column=1)
entrada_destino_dir.insert(0, "San Raymundo Jalpan")
seccion_dirs.pack(pady=10)

# Entradas por coordenadas
seccion_coords = tk.Frame(root)
tk.Label(seccion_coords, text="Coordenadas de origen (lat, lon):").grid(row=0, column=0, padx=5, sticky="e")
in_origen_lat = tk.Entry(seccion_coords, width=10)
in_origen_lat.grid(row=0, column=1)
in_origen_lat.insert(0, "17.0603")
in_origen_lon = tk.Entry(seccion_coords, width=10)
in_origen_lon.grid(row=0, column=2)
in_origen_lon.insert(0, "-96.7253")

tk.Label(seccion_coords, text="Coordenadas de destino (lat, lon):").grid(row=1, column=0, padx=5, sticky="e")
in_destino_lat = tk.Entry(seccion_coords, width=10)
in_destino_lat.grid(row=1, column=1)
in_destino_lat.insert(0, "17.0200")
in_destino_lon = tk.Entry(seccion_coords, width=10)
in_destino_lon.grid(row=1, column=2)
in_destino_lon.insert(0, "-96.7130")

# Botón principal y resultados
btn_calcular = tk.Button(root, text="Calcular ruta", bg="#0078D7", fg="white", font=("Arial", 12, "bold"),
                         command=calcular_camino)
btn_calcular.pack(pady=15)
lbl_resultado = tk.Label(root, text="", font=("Arial", 12))
lbl_resultado.pack(pady=10)

tk.Label(root, text="Desarrollado por Carlos Adrián", font=("Arial", 9, "italic"), fg="gray").pack(side="bottom", pady=5)
root.mainloop()
