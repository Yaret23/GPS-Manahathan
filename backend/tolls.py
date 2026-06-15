import csv
import io
import math
import requests
from functools import lru_cache
from calculations import haversine_distance_km


SCT_CASETAS_CSV_URL = (
    "http://data.sct.gob.mx:8082/datos/datos/abiertos/"
    "21402_CasetasDeCobro_Ubica.csv"
)

OVERPASS_API_URLS = [
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]

LOCAL_PRICE_FALLBACK = {
    "la venta": {"moto": 51, "auto": 102, "camion": 204, "camioneta": 204},
    "la marquesa": {"moto": 51, "auto": 102, "camion": 204, "camioneta": 204},
    "el dorado": {"moto": 50, "auto": 100, "camion": 200, "camioneta": 200},
    "ojo de agua": {"moto": 32, "auto": 65, "camion": 130, "camioneta": 130},
    "san cristobal": {"moto": 48, "auto": 97, "camion": 194, "camioneta": 194},
    "san marcos": {"moto": 82, "auto": 165, "camion": 330, "camioneta": 330},
    "mexico puebla": {"moto": 108, "auto": 216, "camion": 432, "camioneta": 432},
    "tlalpan": {"moto": 70, "auto": 140, "camion": 280, "camioneta": 280},
    "tepotzotlan": {"moto": 51, "auto": 102, "camion": 204, "camioneta": 204},
    "palmillas": {"moto": 51, "auto": 102, "camion": 204, "camioneta": 204},
    "ixtlahuaca": {"moto": 32, "auto": 65, "camion": 130, "camioneta": 130},
}

# Una caseta real esta SOBRE la carretera, asi que la ruta debe pasar
# muy cerca de ella. 8 km (el valor original) capta plazas, escuelas,
# negocios y casi cualquier cosa de la ciudad mas cercana.
DEFAULT_MAX_DISTANCE_KM = 2


def normalize_text(text):
    return (
        str(text or "")
        .lower()
        .replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
        .replace("ñ", "n")
        .replace(".", "")
        .replace(",", "")
        .replace("-", " ")
        .strip()
    )


def is_valid_toll_candidate(toll):
    """
    Un registro solo se considera una caseta real si:
      - viene del CSV de la SCT (ese dataset es, por definicion, solo casetas), o
      - vino de OSM marcado explicitamente con barrier=toll_booth o toll=yes
        en un nodo (punto), nunca por coincidencia de texto en el nombre.
    """
    return bool(toll.get("is_booth"))


def find_header(headers, possible_names):
    normalized = [normalize_text(h) for h in headers]

    for name in possible_names:
        name = normalize_text(name)

        for index, header in enumerate(normalized):
            if name in header:
                return index

    return -1


def parse_float(value):
    try:
        return float(str(value).replace(",", "."))
    except Exception:
        return None


def get_price(toll_name, vehicle_type="auto"):
    name = normalize_text(toll_name)
    name_words = set(name.split())

    best_price = 0
    best_score = 0

    for key, prices in LOCAL_PRICE_FALLBACK.items():
        key_normalized = normalize_text(key)
        key_words = set(key_normalized.split())

        if key_normalized in name or name in key_normalized:
            return prices.get(vehicle_type, prices.get("auto", 0))

        score = len(name_words & key_words)

        if score > best_score:
            best_score = score
            best_price = prices.get(vehicle_type, prices.get("auto", 0))

    if best_score >= 1:
        return best_price

    return 0


@lru_cache(maxsize=1)
def fetch_sct_tolls():
    try:
        response = requests.get(SCT_CASETAS_CSV_URL, timeout=8)

        if response.status_code != 200:
            print("[tolls] SCT respondió:", response.status_code)
            return []

        text = response.content.decode("latin-1", errors="ignore")
        reader = csv.reader(io.StringIO(text))
        rows = list(reader)

        if len(rows) < 2:
            print("[tolls] CSV SCT vacío")
            return []

        headers = rows[0]

        name_idx = find_header(headers, ["caseta", "nombre", "plaza"])
        lat_idx = find_header(headers, ["latitud", "lat"])
        lng_idx = find_header(headers, ["longitud", "lon", "lng"])
        road_idx = find_header(headers, ["autopista", "carretera", "tramo"])

        if name_idx == -1 or lat_idx == -1 or lng_idx == -1:
            print("[tolls] Encabezados SCT no reconocidos:", headers)
            return []

        tolls = []

        for row in rows[1:]:
            if len(row) <= max(name_idx, lat_idx, lng_idx):
                continue

            name = row[name_idx]
            lat = parse_float(row[lat_idx])
            lng = parse_float(row[lng_idx])

            if lat is None or lng is None:
                continue

            road = (
                row[road_idx]
                if road_idx != -1 and len(row) > road_idx
                else "Carretera no especificada"
            )

            tolls.append({
                "name": name,
                "road": road,
                "lat": lat,
                "lng": lng,
                "source": "SCT/SICT",
                # El dataset de la SCT es exclusivamente de casetas de cobro,
                # asi que todo lo que venga de aqui es valido por definicion.
                "is_booth": True,
            })

        print("[tolls] SCT cargadas:", len(tolls))
        return tolls

    except Exception as e:
        print("[tolls] SCT CSV no disponible:", e)
        return []


def build_overpass_query(south, west, north, east):
    bbox = f"{south},{west},{north},{east}"

    # IMPORTANTE: solo nodos (puntos), nunca "way" para toll=yes.
    # Las autopistas de cuota completas estan tageadas como toll=yes
    # sobre el CAMINO (way), y Overpass las parte en decenas de
    # segmentos -> cada segmento se reportaria como una caseta distinta.
    # barrier=toll_booth si puede venir como way pequeño (la caseta fisica),
    # asi que ese si lo incluimos en ambas formas.
    return f"""
[out:json][timeout:30];
(
  node["barrier"="toll_booth"]({bbox});
  way["barrier"="toll_booth"]({bbox});
  node["toll"="yes"]({bbox});
);
out center tags;
"""


def fetch_osm_tolls_along_route(route_points, buffer_km=5):
    if not route_points:
        return []

    lats = [p["lat"] for p in route_points]
    lngs = [p["lng"] for p in route_points]

    margin = buffer_km / 111.0
    south = min(lats) - margin
    north = max(lats) + margin
    west = min(lngs) - margin
    east = max(lngs) + margin

    query = build_overpass_query(south, west, north, east)

    for url in OVERPASS_API_URLS:
        try:
            response = requests.post(
                url,
                data=query.encode("utf-8"),
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "User-Agent": "RutaMoradaGPS/1.0",
                },
                timeout=35,
            )

            if response.status_code != 200:
                print("[tolls] Overpass respondió:", response.status_code, "en", url)
                continue

            data = response.json()
            tolls = []

            for element in data.get("elements", []):
                tags = element.get("tags", {})

                is_booth = (
                    tags.get("barrier") == "toll_booth"
                    or tags.get("toll") == "yes"
                )

                if not is_booth:
                    continue

                lat = element.get("lat")
                lng = element.get("lon")

                if lat is None or lng is None:
                    center = element.get("center", {})
                    lat = center.get("lat")
                    lng = center.get("lon")

                if lat is None or lng is None:
                    continue

                name = (
                    tags.get("name")
                    or tags.get("name:es")
                    or tags.get("ref")
                    or tags.get("operator")
                    or "Caseta sin nombre"
                )

                road = (
                    tags.get("road")
                    or tags.get("highway")
                    or tags.get("route")
                    or tags.get("operator")
                    or tags.get("ref")
                    or ""
                )

                tolls.append({
                    "name": name,
                    "road": road,
                    "lat": float(lat),
                    "lng": float(lng),
                    "source": "OpenStreetMap",
                    "is_booth": True,
                })

            print("[tolls] OSM cargadas:", len(tolls), "desde", url)
            return tolls

        except Exception as e:
            print("[tolls] Overpass API no disponible:", url, e)

    return []


def merge_tolls(*sources):
    merged = []

    for source in sources:
        for toll in source:
            toll_point = {
                "lat": toll["lat"],
                "lng": toll["lng"],
            }

            duplicated = False

            for existing in merged:
                existing_point = {
                    "lat": existing["lat"],
                    "lng": existing["lng"],
                }

                if haversine_distance_km(toll_point, existing_point) < 1.0:
                    duplicated = True
                    break

            if not duplicated:
                merged.append(toll)

    return merged


def route_points_from_route(route):
    return [
        {"lat": lat, "lng": lng}
        for lng, lat in route["geometry"]["coordinates"]
    ]


def distance_point_to_segment_km(point, segment_start, segment_end):
    lat_scale = 111
    avg_lat = math.radians((segment_start["lat"] + segment_end["lat"]) / 2)
    lng_scale = 111 * math.cos(avg_lat)

    px = point["lng"] * lng_scale
    py = point["lat"] * lat_scale

    ax = segment_start["lng"] * lng_scale
    ay = segment_start["lat"] * lat_scale

    bx = segment_end["lng"] * lng_scale
    by = segment_end["lat"] * lat_scale

    dx = bx - ax
    dy = by - ay

    if dx == 0 and dy == 0:
        return haversine_distance_km(point, segment_start)

    t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    t = max(0, min(1, t))

    closest = {
        "lng": (ax + t * dx) / lng_scale,
        "lat": (ay + t * dy) / lat_scale,
    }

    return haversine_distance_km(point, closest)


def min_distance_to_route_km(toll_point, route_points):
    if len(route_points) < 2:
        if not route_points:
            return float("inf")

        return min(
            haversine_distance_km(toll_point, point)
            for point in route_points
        )

    best = float("inf")

    for i in range(len(route_points) - 1):
        distance = distance_point_to_segment_km(
            toll_point,
            route_points[i],
            route_points[i + 1],
        )

        if distance < best:
            best = distance

    return best


def detect_tolls(route, vehicle_type="auto", max_distance_km=DEFAULT_MAX_DISTANCE_KM):
    route_points = route_points_from_route(route)

    sct_tolls = fetch_sct_tolls()
    osm_tolls = fetch_osm_tolls_along_route(
        route_points,
        buffer_km=max_distance_km + 3,
    )

    all_tolls = merge_tolls(
        sct_tolls,
        osm_tolls,
    )

    detected = []

    for toll in all_tolls:
        if not is_valid_toll_candidate(toll):
            continue

        toll_point = {
            "lat": toll["lat"],
            "lng": toll["lng"],
        }

        nearest_distance = min_distance_to_route_km(toll_point, route_points)

        if nearest_distance <= max_distance_km:
            cost = get_price(toll["name"], vehicle_type)

            item = {
                "name": toll["name"],
                "road": toll.get("road", ""),
                "lat": toll["lat"],
                "lng": toll["lng"],
                "cost": cost,
                "distance_to_route_km": round(nearest_distance, 2),
                "source": toll.get("source", "desconocida"),
            }

            duplicated = any(
                haversine_distance_km(
                    {"lat": existing["lat"], "lng": existing["lng"]},
                    {"lat": item["lat"], "lng": item["lng"]},
                ) < 1.0
                for existing in detected
            )

            if not duplicated:
                print(
                    "[tolls] Detectada:",
                    item["name"],
                    item["distance_to_route_km"],
                    "km",
                    "costo:",
                    item["cost"],
                )
                detected.append(item)

    total = sum(toll["cost"] for toll in detected)

    print("[tolls] SCT:", len(sct_tolls))
    print("[tolls] OSM:", len(osm_tolls))
    print("[tolls] Total combinadas:", len(all_tolls))
    print("[tolls] Detectadas:", len(detected))

    return detected, total