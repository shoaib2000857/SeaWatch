import statistics
from collections import defaultdict

from .geo import bearing_delta_degrees, haversine_km, point_in_bbox
from .models import AISPosition, RestrictedZone


def compute_vessel_features(positions, restricted_zone) -> dict:
    track = sorted(positions, key=lambda p: p.timestamp)
    if not track:
        return {}
    speeds = [p.sog for p in track]
    gaps, turn_rates, path_distance, zone_minutes = [], [], 0.0, 0.0
    for prev, cur in zip(track, track[1:]):
        dt_min = (cur.timestamp - prev.timestamp).total_seconds() / 60
        gaps.append(dt_min)
        turn_rates.append(bearing_delta_degrees(prev.cog, cur.cog) / max(dt_min, 1))
        path_distance += haversine_km(prev.lat, prev.lon, cur.lat, cur.lon)
        if point_in_bbox(cur.lat, cur.lon, restricted_zone):
            zone_minutes += dt_min
    displacement = haversine_km(track[0].lat, track[0].lon, track[-1].lat, track[-1].lon)
    sinuosity = path_distance / max(displacement, 0.1)
    return {
        "mmsi": track[0].mmsi,
        "point_count": len(track),
        "avg_sog": statistics.fmean(speeds),
        "max_sog": max(speeds),
        "std_sog": statistics.pstdev(speeds) if len(speeds) > 1 else 0,
        "avg_turn_rate": statistics.fmean(turn_rates) if turn_rates else 0,
        "max_turn_rate": max(turn_rates) if turn_rates else 0,
        "gap_count": sum(1 for g in gaps if g > 45),
        "max_gap_minutes": max(gaps) if gaps else 0,
        "zone_minutes": zone_minutes,
        "path_distance_km": path_distance,
        "displacement_km": displacement,
        "sinuosity": sinuosity,
        "loitering_score": min(1.0, (sinuosity / 8) + (zone_minutes / 300)),
    }


def compute_all_features(db, run_id) -> list[dict]:
    zone = db.query(RestrictedZone).filter(RestrictedZone.run_id == run_id).first()
    zone_dict = {"min_lat": zone.min_lat, "max_lat": zone.max_lat, "min_lon": zone.min_lon, "max_lon": zone.max_lon}
    by_mmsi = defaultdict(list)
    for pos in db.query(AISPosition).filter(AISPosition.run_id == run_id).all():
        by_mmsi[pos.mmsi].append(pos)
    return [compute_vessel_features(track, zone_dict) for track in by_mmsi.values()]
