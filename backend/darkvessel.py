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
