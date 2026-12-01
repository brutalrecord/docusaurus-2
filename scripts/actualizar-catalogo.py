#!/usr/bin/env python3
"""Lee todos los videos y Shorts del canal con la API oficial de YouTube
(YouTube Data API v3) y escribe catalogo.json en cada carpeta de web.

Necesita la variable de entorno YOUTUBE_API_KEY (en GitHub, un secreto del repositorio).
Uso: YOUTUBE_API_KEY=... python3 scripts/actualizar-catalogo.py
Si algo falla, sale con error y deja el catalogo.json anterior intacto.
"""
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request

HANDLE = "@VocesEnElCaminoTV"
CARPETAS = ["voces-en-el-camino", "luz-en-el-camino"]
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://www.googleapis.com/youtube/v3/"


def api(recurso, **params):
    url = API + recurso + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"X-Goog-Api-Key": os.environ["YOUTUBE_API_KEY"]})
    for intento in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (400, 403, 404) or intento == 3:
                sys.exit(f"Error de la API de YouTube ({e.code}): {e.read().decode()[:400]}")
        except Exception as e:
            if intento == 3:
                raise
            print("  reintento por error:", e, file=sys.stderr)
        time.sleep(2 ** intento)


def lista(playlist_id):
    """Devuelve [(id, título, fecha)] de una lista de reproducción, en orden (más nuevos primero)."""
    salida, token = [], None
    while True:
        params = {"part": "snippet,contentDetails", "playlistId": playlist_id, "maxResults": 50}
        if token:
            params["pageToken"] = token
        try:
            r = api("playlistItems", **params)
        except SystemExit:
            if not salida:
                return []  # la lista no existe (por ejemplo, un canal sin Shorts)
            raise
        for it in r.get("items", []):
            sn = it["snippet"]
            vid = sn.get("resourceId", {}).get("videoId")
            if vid and sn.get("title") not in ("Private video", "Deleted video"):
                fecha = (it.get("contentDetails", {}).get("videoPublishedAt") or sn.get("publishedAt") or "")[:10]
                salida.append((vid, sn["title"], fecha))
        token = r.get("nextPageToken")
        if not token:
            return salida


def duraciones(ids):
    """ISO 8601 (PT1H2M3S) -> '1:02:03'."""
    salida = {}
    for i in range(0, len(ids), 50):
        r = api("videos", part="contentDetails", id=",".join(ids[i:i + 50]), maxResults=50)
        for it in r.get("items", []):
            m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", it["contentDetails"].get("duration", ""))
            if not m:
                continue
            d, h, mi, s = (int(x or 0) for x in m.groups())
            h += d * 24
            salida[it["id"]] = f"{h}:{mi:02d}:{s:02d}" if h else f"{mi}:{s:02d}"
    return salida


def plano(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


# Reglas para clasificar por título. La primera que coincide gana.
REGLAS = [
    (r"oracion.*manana|manana.*oracion", "oraciones", "Oración de la mañana"),
    (r"oracion.*noche|noche.*oracion", "oraciones", "Oración de la noche"),
    (r"oracion|\bora\b|orar|plegaria", "oraciones", "Otras oraciones"),
    (r"versiculo", "fe", "Versículo del día"),
    (r"\brap\b", "musica", "Rap cristiano"),
    (r"cancion|balada|alabanza|adoracion|himno|\bmusica\b|madre, tu amor", "musica", "Canciones"),
    (r"abraham|isaac", "historias", "Abraham e Isaac"),
    (r"david|goliat|\bsaul\b|pastor contra|guerrero|gigante|atrevera a responder", "historias", "David"),
    (r"moises|faraon|egipto|mar rojo", "historias", "Moisés"),
    (r"\bjose\b", "historias", "José"),
    (r"daniel|leones", "historias", "Daniel"),
    (r"jesus|cristo|pedro|pablo|discipul|parabola|calvario|resurrec", "historias", "Jesús y los apóstoles"),
    (r"\bnoe\b|\barca\b|jonas|elias|sanson|\bruth\b|ester\b|gedeon|josue|\bjob\b", "historias", "Otras historias"),
    (r"familia|matrimonio|esposa|esposo|hijos", "reflexiones", "Familia"),
    (r"ansiedad|miedo|preocupa|angustia|depresion|tristeza|en la mente", "reflexiones", "Ansiedad"),
    (r"\bsolo\b|soledad|abandon|olvido de ti|conmigo|a tu lado", "reflexiones", "No estás solo"),
    (r"paz|descans|calma|tranquil", "reflexiones", "Paz y descanso"),
    (r"refugio|ayuda viene|socorro|pastor|clama|te escucha|proveera|ya vencio|contigo", "reflexiones", "Dios es tu refugio"),
    (r"no te rindas|fuerza|batalla|cansad|valentia|levantate|sigue adelante|casi llegas|no te rompas|seguir", "reflexiones", "Ánimo y fuerza"),
    (r"proposito|plan|obrando|trabajando|tu tiempo|proceso|todo cambiara|primero a dios|dios primero|para tu bien", "reflexiones", "El plan de Dios"),
    (r"\bfe\b|esperanza|confia|promesa|milagro", "fe", "Fe y esperanza"),
]


NOMBRES = ["Dios", "Jesús", "Cristo", "Señor", "Espíritu Santo", "Biblia", "Abraham", "Isaac", "David", "Goliat", "Moisés", "Jehová"]


def limpiar(nombre):
    """Quita espacios dobles y pasa a minúsculas los títulos escritos todo en MAYÚSCULAS."""
    nombre = re.sub(r"\s+", " ", nombre).strip()
    letras = [c for c in nombre if c.isalpha()]
    if letras and sum(c.isupper() for c in letras) / len(letras) > 0.6:
        nombre = nombre.lower()
        nombre = re.sub(r"^([^\w]*)(\w)", lambda m: m.group(1) + m.group(2).upper(), nombre)
        nombre = re.sub(r"([.!?…]\s*[¡¿]?)(\w)", lambda m: m.group(1) + m.group(2).upper(), nombre)
        for n in NOMBRES:
            nombre = re.sub(r"\b" + n.lower() + r"\b", n, nombre)
    return nombre


def clasificar(titulo):
    nombre = limpiar(titulo.split("|")[0]) or titulo.strip()
    t = plano(titulo)
    programa = "consagra2" if re.search(r"consagra ?2", t) else ("guingo" if "guingo" in t else "")
    for patron, cat, tema in REGLAS:
        if re.search(patron, t):
            return nombre, cat, tema, programa
    return nombre, "reflexiones", "Reflexiones", programa


def main():
    if not os.environ.get("YOUTUBE_API_KEY"):
        sys.exit("Falta YOUTUBE_API_KEY; dejo el catálogo anterior.")
    canal = api("channels", part="id", forHandle=HANDLE).get("items", [])
    if not canal:
        sys.exit("No encontré el canal " + HANDLE)
    base = canal[0]["id"][2:]  # UCxxxx -> xxxx
    videos = lista("UULF" + base)   # videos largos
    shorts = lista("UUSH" + base)   # Shorts
    if not videos:
        sys.exit("YouTube no devolvió videos; dejo el catálogo anterior.")
    dur = duraciones([v[0] for v in videos])
    cat = {"actualizado": time.strftime("%Y-%m-%d"), "videos": [], "shorts": []}
    for clave, items in (("videos", videos), ("shorts", shorts)):
        for vid, titulo, fecha in items:
            nombre, c, tema, prog = clasificar(titulo)
            cat[clave].append([vid, nombre, c, tema, prog, dur.get(vid, ""), fecha])
    texto = json.dumps(cat, ensure_ascii=False, separators=(",", ":"))
    for carpeta in CARPETAS:
        with open(os.path.join(RAIZ, carpeta, "catalogo.json"), "w", encoding="utf-8") as f:
            f.write(texto)
    print(f"Listo: {len(cat['videos'])} videos y {len(cat['shorts'])} Shorts.")


if __name__ == "__main__":
    main()
