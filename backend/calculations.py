import math


def manhattan_distance_km(origin, destination):
    lat_to_km = 111
    avg_lat = (origin["lat"] + destination["lat"]) / 2
    lng_to_km = 111 * math.cos(math.radians(avg_lat))

    lat_diff = abs(destination["lat"] - origin["lat"])
    lng_diff = abs(destination["lng"] - origin["lng"])

    return (lat_diff * lat_to_km) + (lng_diff * lng_to_km)


def calculate_fuel_liters(distance_km, liters_per_100km):
    return (distance_km * liters_per_100km) / 100


def calculate_fuel_cost(fuel_liters, fuel_price):
    return fuel_liters * fuel_price


def calculate_operator_time_cost(duration_minutes, cost_per_hour):
    hours = duration_minutes / 60
    return hours * cost_per_hour


def calculate_critical_zone_penalty(critical_zones_count):
    return critical_zones_count * 10000


def calculate_slope_penalty(elevation_gain_meters):
    return round(elevation_gain_meters * 0.05, 2)


def estimate_elevation_gain(route):
    points = route["geometry"]["coordinates"]

    if len(points) < 2:
        return 0

    total_gain = 0

    for i in range(1, len(points)):
        lng1, lat1 = points[i - 1]
        lng2, lat2 = points[i]

        diff = abs(lat2 - lat1) + abs(lng2 - lng1)

        if diff > 0.001:
            total_gain += diff * 1000

    return round(total_gain, 2)


def calculate_route_dimensions(route, origin, destination, config):
    distance_km = route["distance"] / 1000
    duration_minutes = route["duration"] / 60

    fuel_liters = calculate_fuel_liters(
        distance_km,
        config["liters_per_100km"]
    )

    fuel_cost = calculate_fuel_cost(
        fuel_liters,
        config["fuel_price"]
    )

    tolls_cost = route.get("tolls_cost", 0)
    critical_zones = route.get("critical_zones", 0)
    elevation_gain = route.get("elevation_gain", estimate_elevation_gain(route))

    operator_cost = calculate_operator_time_cost(
        duration_minutes,
        config["operator_cost_per_hour"]
    )

    critical_zone_penalty = calculate_critical_zone_penalty(critical_zones)
    slope_penalty = calculate_slope_penalty(elevation_gain)
    manhattan_km = manhattan_distance_km(origin, destination)

    return {
        "distance_km": round(distance_km, 2),
        "duration_minutes": round(duration_minutes, 2),
        "fuel_liters": round(fuel_liters, 2),
        "fuel_cost": round(fuel_cost, 2),
        "tolls_cost": round(tolls_cost, 2),
        "operator_time_cost": round(operator_cost, 2),
        "critical_zones": critical_zones,
        "critical_zone_penalty": round(critical_zone_penalty, 2),
        "elevation_gain": elevation_gain,
        "slope_penalty": round(slope_penalty, 2),
        "manhattan_km": round(manhattan_km, 2),
    }


def point_in_polygon(point, polygon):
    x = point["lng"]
    y = point["lat"]
    inside = False
    j = len(polygon) - 1

    for i in range(len(polygon)):
        xi = polygon[i]["lng"]
        yi = polygon[i]["lat"]
        xj = polygon[j]["lng"]
        yj = polygon[j]["lat"]

        if (yi > y) != (yj > y):
            x_intersect = ((xj - xi) * (y - yi)) / ((yj - yi) or 0.000001) + xi

            if x < x_intersect:
                inside = not inside

        j = i

    return inside


def on_segment(p, q, r):
    return (
        min(p["lng"], r["lng"]) <= q["lng"] <= max(p["lng"], r["lng"]) and
        min(p["lat"], r["lat"]) <= q["lat"] <= max(p["lat"], r["lat"])
    )


def orientation(p, q, r):
    value = (
        (q["lng"] - p["lng"]) * (r["lat"] - p["lat"]) -
        (q["lat"] - p["lat"]) * (r["lng"] - p["lng"])
    )

    if abs(value) < 0.000000001:
        return 0

    return 1 if value > 0 else 2


def segments_intersect(a, b, c, d):
    o1 = orientation(a, b, c)
    o2 = orientation(a, b, d)
    o3 = orientation(c, d, a)
    o4 = orientation(c, d, b)

    if o1 != o2 and o3 != o4:
        return True

    if o1 == 0 and on_segment(a, c, b):
        return True

    if o2 == 0 and on_segment(a, d, b):
        return True

    if o3 == 0 and on_segment(c, a, d):
        return True

    if o4 == 0 and on_segment(c, b, d):
        return True

    return False


def route_crosses_red_zone(route, red_zones):
    if not red_zones:
        return False

    points = [
        {"lat": lat, "lng": lng}
        for lng, lat in route["geometry"]["coordinates"]
    ]

    for zone in red_zones:
        polygon = zone.get("polygon", [])

        if len(polygon) < 3:
            continue

        for point in points:
            if point_in_polygon(point, polygon):
                return True

        for i in range(len(points) - 1):
            route_a = points[i]
            route_b = points[i + 1]

            for j in range(len(polygon)):
                poly_a = polygon[j]
                poly_b = polygon[(j + 1) % len(polygon)]

                if segments_intersect(route_a, route_b, poly_a, poly_b):
                    return True

    return False


def polygon_center(polygon):
    lat = sum(p["lat"] for p in polygon) / len(polygon)
    lng = sum(p["lng"] for p in polygon) / len(polygon)

    return {
        "lat": lat,
        "lng": lng
    }


def create_detour_point(zone, offset=0.035):
    center = polygon_center(zone["polygon"])

    return {
        "lat": center["lat"] + offset,
        "lng": center["lng"] + offset
    }

def haversine_distance_km(a, b):
    R = 6371

    lat1 = math.radians(a["lat"])
    lon1 = math.radians(a["lng"])

    lat2 = math.radians(b["lat"])
    lon2 = math.radians(b["lng"])

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    h = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    return 2 * R * math.asin(math.sqrt(h))

def create_detour_points(zone):
    center = polygon_center(zone["polygon"])

    offsets = [
        {"lat": 0.030, "lng": 0.000},
        {"lat": -0.030, "lng": 0.000},
        {"lat": 0.000, "lng": 0.030},
        {"lat": 0.000, "lng": -0.030},
        {"lat": 0.045, "lng": 0.045},
        {"lat": 0.045, "lng": -0.045},
        {"lat": -0.045, "lng": 0.045},
        {"lat": -0.045, "lng": -0.045},
        {"lat": 0.070, "lng": 0.000},
        {"lat": -0.070, "lng": 0.000},
        {"lat": 0.000, "lng": 0.070},
        {"lat": 0.000, "lng": -0.070},
    ]

    return [
        {
            "lat": center["lat"] + offset["lat"],
            "lng": center["lng"] + offset["lng"]
        }
        for offset in offsets
    ]