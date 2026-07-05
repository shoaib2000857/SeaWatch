import math


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    radius_km = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius_km * math.asin(math.sqrt(a))


def point_in_bbox(lat, lon, zone) -> bool:
    return zone["min_lat"] <= lat <= zone["max_lat"] and zone["min_lon"] <= lon <= zone["max_lon"]


def project_position(lat, lon, speed_knots, cog_degrees, minutes) -> tuple[float, float]:
    distance_km = speed_knots * (minutes / 60) * 1.852
    bearing = math.radians(cog_degrees)
    radius_km = 6371.0
    phi1 = math.radians(lat)
    lambda1 = math.radians(lon)
    angular = distance_km / radius_km
    phi2 = math.asin(math.sin(phi1) * math.cos(angular) + math.cos(phi1) * math.sin(angular) * math.cos(bearing))
    lambda2 = lambda1 + math.atan2(
        math.sin(bearing) * math.sin(angular) * math.cos(phi1),
        math.cos(angular) - math.sin(phi1) * math.sin(phi2),
    )
    return math.degrees(phi2), ((math.degrees(lambda2) + 540) % 360) - 180


def bearing_delta_degrees(a, b) -> float:
    return abs(((b - a + 180) % 360) - 180)
