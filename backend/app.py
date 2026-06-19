from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
from algorithms import optimize_routes

app = Flask(__name__)

CORS(
    app,
    resources={
        r"/*": {
            "origins": [
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "https://grand-cheesecake-03a770.netlify.app",
                "https://gp-mahattan-frontend.netlify.app",
                "https://spontaneous-lolly-e07bc5.netlify.app",
            ]
        }
    },
)


@app.route('/health')
def health():
    return jsonify({"status": "ok"})


def request_osrm(points):
    coords = ";".join([f"{p['lng']},{p['lat']}" for p in points])

    url = (
        f"https://router.project-osrm.org/route/v1/driving/{coords}"
        "?overview=full&geometries=geojson&alternatives=true&steps=false"
    )

    response = requests.get(url, timeout=15)

    if response.status_code != 200:
        return None

    osrm_data = response.json()

    if osrm_data.get("code") != "Ok" or not osrm_data.get("routes"):
        return None

    return osrm_data["routes"]


def polygon_center(polygon):
    lat = sum(p["lat"] for p in polygon) / len(polygon)
    lng = sum(p["lng"] for p in polygon) / len(polygon)

    return {
        "lat": lat,
        "lng": lng
    }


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


@app.route('/calculate-route', methods=['POST', 'OPTIONS'])
def calculate_route():
    if request.method == 'OPTIONS':
        return jsonify({"status": "ok"}), 200

    try:
        data = request.json

        origin = data.get('origin')
        destination = data.get('destination')
        red_zones = data.get("red_zones", [])

        if not origin or not destination:
            return jsonify({"error": "Origen y destino son obligatorios"}), 400

        config = {
            "liters_per_100km": data.get("liters_per_100km", 7.5),
            "fuel_price": data.get("fuel_price", 24.50),
            "operator_cost_per_hour": data.get("operator_cost_per_hour", 80)
        }

        routes = request_osrm([origin, destination])

        if not routes:
            return jsonify({"error": "No se pudo obtener la ruta desde OSRM"}), 500

        optimized_result = optimize_routes(
            routes,
            origin,
            destination,
            config,
            red_zones
        )

        best_route = optimized_result["optimized"]

        if best_route["analysis"].get("crosses_red_zone") and len(red_zones) > 0:
            detour_routes = []

            for zone in red_zones:
                for detour in create_detour_points(zone):
                    new_routes = request_osrm([origin, detour, destination])

                    if new_routes:
                        detour_routes.extend(new_routes)

            if detour_routes:
                optimized_result = optimize_routes(
                    detour_routes,
                    origin,
                    destination,
                    config,
                    red_zones
                )

        return jsonify({
            "route": optimized_result["optimized"],
            "all_routes": optimized_result["all_routes"],
            "safe_routes_found": optimized_result.get("safe_routes_found", 0),
            "blocked_routes_found": optimized_result.get("blocked_routes_found", 0),
            "message": "Ruta optimizada evitando zonas rojas"
        })

    except Exception as e:
        print("Error calculando ruta:", e)
        return jsonify({"error": "Error interno al calcular la ruta"}), 500


if __name__ == '__main__':
    app.run(debug=True)