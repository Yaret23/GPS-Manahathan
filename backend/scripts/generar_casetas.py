import csv
import json
import io
import requests
from pathlib import Path

URL = "http://data.sct.gob.mx:8082/datos/datos/abiertos/21402_CasetasDeCobro_Ubica.csv"

def norm(text):
    return str(text or "").lower().strip()

def find(headers, options):
    for i, h in enumerate(headers):
        h = norm(h)
        for opt in options:
            if opt in h:
                return i
    return -1

response = requests.get(URL, timeout=30)
response.raise_for_status()

text = response.content.decode("latin-1", errors="ignore")
rows = list(csv.reader(io.StringIO(text)))

headers = rows[0]

name_i = find(headers, ["caseta", "nombre", "plaza"])
lat_i = find(headers, ["latitud", "lat"])
lng_i = find(headers, ["longitud", "lon", "lng"])
road_i = find(headers, ["autopista", "carretera", "tramo"])

casetas = []

for row in rows[1:]:
    try:
        name = row[name_i]
        lat = float(row[lat_i].replace(",", "."))
        lng = float(row[lng_i].replace(",", "."))
        road = row[road_i] if road_i != -1 else ""

        casetas.append({
            "name": name,
            "road": road,
            "lat": lat,
            "lng": lng,
            "prices": {
                "moto": 0,
                "auto": 0,
                "camioneta": 0,
                "camion": 0
            }
        })
    except:
        pass

Path("backend/data").mkdir(exist_ok=True)

with open("backend/data/casetas_mexico.json", "w", encoding="utf-8") as f:
    json.dump(casetas, f, ensure_ascii=False, indent=2)

print(f"Casetas guardadas: {len(casetas)}")