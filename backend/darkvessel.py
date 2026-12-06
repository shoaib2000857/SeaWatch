"""
Dark-vessel correlation: fuse SAR detections against known AIS tracks.

Logic: for each SAR detection, find any AIS position within a
space/time tolerance window. If a match exists, the detection is just
a normal AIS-reporting vessel seen from orbit - not interesting. If NO
AIS position falls within tolerance, the detection is an unexplained
vessel: it's either (a) a vessel with its transponder off, or (b) a
sensor false positive. We keep confidence from the SAR detector to let
the dashboard rank which unmatched detections are worth boarding first.

Tolerance: satellites have known geolocation error (typically
50-300m for SAR) and AIS positions are interpolated between pings, so
a naive exact-match will always fail. We use a generous window
(default: 15 min, ~3.5 km) and this is the #1 parameter you'd tune
against real xView3 data - too tight = false dark-vessel alarms on
every AIS vessel, too loose = missed correlations.
"""
import math
from datetime import timedelta

MATCH_TIME_WINDOW_MINUTES = 15
MATCH_DIST_KM = 3.5


def _haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def correlate_sar_with_ais(sar_detections, ais_positions):
    """
    sar_detections: list of dicts with timestamp/lat/lon/confidence/length_m
    ais_positions: flat list of AIS position dicts (mmsi/timestamp/lat/lon)

    Returns the sar_detections list annotated with matched_mmsi (or None)
    and is_dark_vessel (bool).
    """
    # index AIS positions by rough time bucket for speed (10-min buckets)
    from collections import defaultdict
    buckets = defaultdict(list)
    for p in ais_positions:
        bucket_key = p["timestamp"].replace(minute=(p["timestamp"].minute // 10) * 10, second=0, microsecond=0)
        buckets[bucket_key].append(p)

    results = []
    for det in sar_detections:
        best_match, best_dist = None, None
        center = det["timestamp"].replace(minute=(det["timestamp"].minute // 10) * 10, second=0, microsecond=0)
        candidate_buckets = [center + timedelta(minutes=10 * off) for off in (-2, -1, 0, 1, 2)]

        for bkey in candidate_buckets:
            for p in buckets.get(bkey, []):
                dt = abs((p["timestamp"] - det["timestamp"]).total_seconds()) / 60.0
                if dt > MATCH_TIME_WINDOW_MINUTES:
                    continue
                dist_km = _haversine_km(det["lat"], det["lon"], p["lat"], p["lon"])
                if dist_km <= MATCH_DIST_KM and (best_dist is None or dist_km < best_dist):
                    best_match, best_dist = p, dist_km

        annotated = dict(det)
        if best_match is not None:
            annotated["matched_mmsi"] = best_match["mmsi"]
            annotated["is_dark_vessel"] = False
        else:
            annotated["matched_mmsi"] = None
            # low-confidence unmatched detections are more likely sensor noise
            # than a real dark vessel - only flag as dark vessel above a
            # confidence floor, otherwise it's an "unverified detection"
            annotated["is_dark_vessel"] = det["confidence"] >= 0.6
        results.append(annotated)

    return results


def detect_dark_vessels(db, run_id) -> list[dict]:
    """Create SAR detections that cannot be matched to AIS as dark-vessel alerts."""
    import json
    from .config import settings
    from .geo import haversine_km, point_in_bbox
    from .models import AISPosition, DarkVesselAlert, RestrictedZone, SARDetection

    db.query(DarkVesselAlert).filter(DarkVesselAlert.run_id == run_id).delete()
    zone = db.query(RestrictedZone).filter(RestrictedZone.run_id == run_id).first()
    zone_dict = {"min_lat": zone.min_lat, "max_lat": zone.max_lat, "min_lon": zone.min_lon, "max_lon": zone.max_lon}
    detections = db.query(SARDetection).filter(SARDetection.run_id == run_id).all()
    created = []
    for det in detections:
        start = det.timestamp - timedelta(minutes=settings.sar_match_window_minutes)
        end = det.timestamp + timedelta(minutes=settings.sar_match_window_minutes)
        candidates = db.query(AISPosition).filter(AISPosition.run_id == run_id, AISPosition.timestamp >= start, AISPosition.timestamp <= end).all()
        nearest = None
        nearest_distance = None
        nearest_by_mmsi = {}
        for pos in candidates:
            dist = haversine_km(det.lat, det.lon, pos.lat, pos.lon)
            if pos.mmsi not in nearest_by_mmsi or dist < nearest_by_mmsi[pos.mmsi][0]:
                nearest_by_mmsi[pos.mmsi] = (dist, pos)
            if nearest_distance is None or dist < nearest_distance:
                nearest_distance = dist
                nearest = pos
        matched = any(dist <= settings.sar_match_distance_km for dist, _ in nearest_by_mmsi.values())
        if matched or det.confidence < settings.dark_confidence_floor:
            continue
        inside_zone = point_in_bbox(det.lat, det.lon, zone_dict)
        distance_bonus = min(nearest_distance / 20, 0.15) if nearest_distance is not None else 0.10
        confidence = min(0.99, det.confidence + (0.10 if inside_zone else 0) + distance_bonus)
        nearest_text = f"Nearest AIS vessel was MMSI {nearest.mmsi} at {nearest_distance:.1f} km." if nearest else "No AIS vessel was observed in the correlation time window."
        zone_text = " Detection lies inside the restricted zone." if inside_zone else ""
        reason = (
            f"SAR detection confidence {det.confidence:.2f} at {det.lat:.3f}, {det.lon:.3f} had no AIS match "
            f"within {settings.sar_match_distance_km:g} km and +/-{settings.sar_match_window_minutes} min. "
            f"{nearest_text}{zone_text} Flagged as probable dark vessel."
        )
        evidence = {
            "sar_detection_id": det.id,
            "sar_confidence": det.confidence,
            "inside_restricted_zone": inside_zone,
            "nearest_ais_distance_km": nearest_distance,
            "nearest_ais_mmsi": nearest.mmsi if nearest else None,
            "matched_truth_mmsi": det.matched_truth_mmsi,
            "is_false_positive": det.is_false_positive,
        }
        db.add(DarkVesselAlert(
            run_id=run_id,
            sar_detection_id=det.id,
            predicted_mmsi=None,
            timestamp=det.timestamp,
            lat=det.lat,
            lon=det.lon,
            confidence=confidence,
            reason=reason,
            nearest_ais_distance_km=nearest_distance,
            nearest_ais_mmsi=nearest.mmsi if nearest else None,
            evidence_json=json.dumps(evidence),
        ))
        created.append({"sar_detection_id": det.id, "timestamp": det.timestamp, "lat": det.lat, "lon": det.lon, "confidence": confidence, "reason": reason, "nearest_ais_distance_km": nearest_distance, "nearest_ais_mmsi": nearest.mmsi if nearest else None, "evidence": evidence})
    db.commit()
    return created
