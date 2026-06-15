from calculations import calculate_route_dimensions, route_crosses_red_zone
from tolls import detect_tolls


def calculate_route_score(dimensions):
    score = (
        dimensions["distance_km"] * 0.25 +
        dimensions["duration_minutes"] * 0.20 +
        dimensions["fuel_cost"] * 0.15 +
        dimensions["tolls_cost"] * 0.15 +
        dimensions["fuel_liters"] * 0.10 +
        dimensions["operator_time_cost"] * 0.10 +
        dimensions["critical_zone_penalty"] * 0.15 +
        dimensions["slope_penalty"] * 0.10 +
        dimensions["manhattan_km"] * 0.20
    )

    return round(score, 2)


def optimize_routes(routes, origin, destination, config, red_zones=None):
    red_zones = red_zones or []

    safe_routes = []
    blocked_routes = []

    for route in routes:
        crosses_zone = route_crosses_red_zone(route, red_zones)

        if crosses_zone:
            blocked_routes.append(route)
        else:
            safe_routes.append(route)

    if safe_routes:
        candidate_routes = safe_routes
        using_safe_route = True
    else:
        candidate_routes = routes
        using_safe_route = False

    analyzed_routes = []

    for index, route in enumerate(candidate_routes):
        dimensions = calculate_route_dimensions(
            route,
            origin,
            destination,
            config
        )
        tolls, tolls_total = detect_tolls(route)

        dimensions["tolls"] = tolls
        dimensions["tolls_cost"] = tolls_total
        dimensions["total_trip_cost"] = round(
            dimensions["fuel_cost"] + tolls_total + dimensions["operator_time_cost"],
            2
        )

        crosses_zone = route_crosses_red_zone(route, red_zones)

        if crosses_zone:
            dimensions["critical_zones"] = len(red_zones)
            dimensions["critical_zone_penalty"] = len(red_zones) * 10000
        else:
            dimensions["critical_zones"] = 0
            dimensions["critical_zone_penalty"] = 0

        score = calculate_route_score(dimensions)

        route["analysis"] = {
            "route_number": index + 1,
            "dimensions": dimensions,
            "score": score,
            "crosses_red_zone": crosses_zone,
            "using_safe_route": using_safe_route,
            "safe_routes_found": len(safe_routes),
            "blocked_routes_found": len(blocked_routes),
            "algorithm": "Optimización evitando zonas rojas con Manhattan final"
        }

        analyzed_routes.append(route)

    best_route = min(
        analyzed_routes,
        key=lambda route: route["analysis"]["score"]
    )

    return {
        "optimized": best_route,
        "all_routes": analyzed_routes,
        "safe_routes_found": len(safe_routes),
        "blocked_routes_found": len(blocked_routes),
        "using_safe_route": using_safe_route
    }