import json
import math
from pathlib import Path
from functools import lru_cache
from calculations import haversine_distance_km


DATA_FILE = Path(__file__).parent / "data" / "casetas_mexico.json"


def _normalize_dict(source):
    if not isinstance(source, dict):
        return {}

    return {
        str(key).strip().lower(): value
        for key, value in source.items()
        if key is not None
    }


def _first_existing_value(source, *keys):
    normalized = _normalize_dict(source)

    for key in keys:
        value = normalized.get(key.lower())
        if value is not None and value != "":
            return value
    return None


def _parse_price(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _normalize_prices(prices):
    normalized = _normalize_dict(prices)

    return {
        "moto": _parse_price(normalized.get("moto", normalized.get("motocicleta", 0))),
        "auto": _parse_price(normalized.get("auto", normalized.get("automovil", 0))),
        "camioneta": _parse_price(normalized.get("camioneta", 0)),
        "camion": _parse_price(normalized.get("camion", 0)),
    }


def _normalize_toll_record(toll):
    lat = _first_existing_value(toll, "lat", "latitude", "latitud")
    lng = _first_existing_value(toll, "lng", "lon", "long", "longitud", "longitude")

    try:
        lat = float(lat)
        lng = float(lng)
    except (TypeError, ValueError):
        return None

    prices = _normalize_prices(toll.get("prices", {}))

    return {
        "name": _first_existing_value(toll, "name", "nombre", "caseta", "plaza") or "",
        "road": _first_existing_value(toll, "road", "autopista", "carretera", "tramo") or "",
        "lat": lat,
        "lng": lng,
        "prices": prices,
    }


@lru_cache(maxsize=1)
def load_tolls():
    with open(DATA_FILE, "r", encoding="utf-8") as file:
        tolls = json.load(file)

    normalized_tolls = []

    for toll in tolls:
        normalized = _normalize_toll_record(toll)

        if normalized is not None:
            normalized_tolls.append(normalized)

    return normalized_tolls


def route_points_from_route(route):
    return [
        {"lat": lat, "lng": lng}
        for lng, lat in route["geometry"]["coordinates"]
    ]


def distance_point_to_segment_km(point, start, end):
    lat_scale = 111
    avg_lat = math.radians((start["lat"] + end["lat"]) / 2)
    lng_scale = 111 * math.cos(avg_lat)

    px = point["lng"] * lng_scale
    py = point["lat"] * lat_scale

    ax = start["lng"] * lng_scale
    ay = start["lat"] * lat_scale

    bx = end["lng"] * lng_scale
    by = end["lat"] * lat_scale

    dx = bx - ax
    dy = by - ay

    if dx == 0 and dy == 0:
        return haversine_distance_km(point, start)

    t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    t = max(0, min(1, t))

    closest = {
        "lng": (ax + t * dx) / lng_scale,
        "lat": (ay + t * dy) / lat_scale,
    }

    return haversine_distance_km(point, closest)


def min_distance_to_route_km(toll_point, route_points):
    if len(route_points) < 2:
        return float("inf")

    return min(
        distance_point_to_segment_km(
            toll_point,
            route_points[i],
            route_points[i + 1],
        )
        for i in range(len(route_points) - 1)
    )


def detect_tolls(route, vehicle_type="auto", max_distance_km=3.0):
    route_points = route_points_from_route(route)
    tolls_database = load_tolls()

    detected = []
    vehicle_type = str(vehicle_type or "auto").lower()

    for toll in tolls_database:
        toll_point = {
            "lat": toll["lat"],
            "lng": toll["lng"],
        }

        distance = min_distance_to_route_km(toll_point, route_points)

        print("[tolls-check]", toll["name"], round(distance, 3), "km")

        if distance <= max_distance_km:
            prices = toll.get("prices", {})

            vehicle_type = str(vehicle_type).lower()

            if vehicle_type in prices:
                cost = prices[vehicle_type]
            else:
                cost = prices.get("auto", 0)

            detected.append({
                "name": toll["name"],
                "road": toll.get("road", ""),
                "lat": toll["lat"],
                "lng": toll["lng"],
                "cost": cost,
                "distance_to_route_km": round(distance, 3),
                "source": "Base local precisa",
            })
            print("CASETA:", toll["name"])
            print("PRICES:", toll["prices"])
            print("VEHICLE:", vehicle_type)
            print("COSTO:", cost)
            print("----------------")

    total = sum(toll["cost"] for toll in detected)

    print("[tolls] Casetas detectadas:", len(detected))
    for toll in detected:
        print(
            "[tolls]",
            toll["name"],
            toll["distance_to_route_km"],
            "km",
            "$",
            toll["cost"]
        )

    return detected, total