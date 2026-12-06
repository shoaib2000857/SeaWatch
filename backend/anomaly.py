"""
Anomaly detection engine.

Two layers, deliberately kept separate:

1. RULE-BASED (cheap, explainable, catches known patterns):
   - AIS_GAP: no ping for longer than a threshold -> possible dark event
   - SPEED_JUMP: implausible position jump given elapsed time -> spoofing candidate
   - LOITERING: sustained low speed inside the restricted zone -> possible
     illegal fishing

2. ML (IsolationForest over per-vessel trajectory features): catches
   anomalies that don't match a hand-written rule - irregular turn rates,
   erratic speed variance, gap frequency. This is intentionally a
   generalist "notice weirdness" layer, not a spoofing classifier -
   real spoofing detection needs multi-receiver TDOA signal analysis,
   which is out of scope for this MVP (see project README).
"""
import math
from datetime import timedelta
from collections import defaultdict
import numpy as np
from sklearn.ensemble import IsolationForest

MAX_PLAUSIBLE_SPEED_KNOTS = 45.0   # anything faster implies a bad fix or spoofing
AIS_GAP_THRESHOLD_MINUTES = 45     # normal reporting interval is ~2-10 min
LOITER_SPEED_KNOTS = 2.0
LOITER_MIN_DURATION_MINUTES = 90


def _haversine_nm(lat1, lon1, lat2, lon2):
    R_nm = 3440.065
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * R_nm * math.asin(math.sqrt(a))


def detect_rule_based_anomalies(positions_by_mmsi):
    """positions_by_mmsi: dict[mmsi] -> list of position dicts sorted by timestamp"""
    anomalies = []

    for mmsi, track in positions_by_mmsi.items():
        loiter_start = None
        for i in range(1, len(track)):
            prev, cur = track[i - 1], track[i]
            dt_minutes = (cur["timestamp"] - prev["timestamp"]).total_seconds() / 60.0

            # --- AIS gap ---
            if dt_minutes > AIS_GAP_THRESHOLD_MINUTES:
                anomalies.append({
                    "mmsi": mmsi, "timestamp": cur["timestamp"], "anomaly_type": "AIS_GAP",
                    "severity": "HIGH" if dt_minutes > 90 else "MEDIUM",
                    "lat": cur["lat"], "lon": cur["lon"],
                    "details": f"AIS silent for {dt_minutes:.0f} min before this ping",
                })

            # --- implausible speed jump ---
            dist_nm = _haversine_nm(prev["lat"], prev["lon"], cur["lat"], cur["lon"])
            implied_speed = dist_nm / (dt_minutes / 60.0) if dt_minutes > 0 else 0
            if implied_speed > MAX_PLAUSIBLE_SPEED_KNOTS:
                anomalies.append({
                    "mmsi": mmsi, "timestamp": cur["timestamp"], "anomaly_type": "SPEED_JUMP",
                    "severity": "HIGH",
                    "lat": cur["lat"], "lon": cur["lon"],
                    "details": f"Implied speed {implied_speed:.0f} kn between consecutive fixes "
                               f"(physically implausible - possible spoofed position)",
                })

            # --- loitering ---
            if cur["sog"] < LOITER_SPEED_KNOTS:
                if loiter_start is None:
                    loiter_start = prev["timestamp"]
            else:
                if loiter_start is not None:
                    duration = (prev["timestamp"] - loiter_start).total_seconds() / 60.0
                    if duration > LOITER_MIN_DURATION_MINUTES:
                        anomalies.append({
                            "mmsi": mmsi, "timestamp": prev["timestamp"], "anomaly_type": "LOITERING",
                            "severity": "MEDIUM",
                            "lat": prev["lat"], "lon": prev["lon"],
                            "details": f"Sustained low speed for {duration:.0f} min - possible unauthorized fishing",
                        })
                loiter_start = None

    return anomalies


def _trajectory_features(track):
    """Summarize a vessel's track into a fixed-length feature vector for IsolationForest."""
    if len(track) < 3:
        return None
    speeds = [p["sog"] for p in track]
    cogs = [p["cog"] for p in track]
    gaps = []
    turn_rates = []
    for i in range(1, len(track)):
        dt_min = (track[i]["timestamp"] - track[i - 1]["timestamp"]).total_seconds() / 60.0
        gaps.append(dt_min)
        turn = abs(((cogs[i] - cogs[i - 1] + 180) % 360) - 180)
        turn_rates.append(turn)

    return [
        float(np.mean(speeds)), float(np.std(speeds)),
        float(np.mean(turn_rates)), float(np.std(turn_rates)),
        float(np.mean(gaps)), float(np.max(gaps)),
    ]


def detect_ml_anomalies(positions_by_mmsi, contamination=0.12):
    """Fits IsolationForest across all vessels' trajectory feature vectors,
    flags the vessels scored as outliers relative to the fleet."""
    feature_rows, mmsi_order = [], []
    for mmsi, track in positions_by_mmsi.items():
        feats = _trajectory_features(track)
        if feats is not None:
            feature_rows.append(feats)
            mmsi_order.append(mmsi)

    if len(feature_rows) < 5:
        return []  # not enough vessels to fit a meaningful model

    X = np.array(feature_rows)
    model = IsolationForest(contamination=contamination, random_state=42)
    preds = model.fit_predict(X)
    scores = model.decision_function(X)

    anomalies = []
    for mmsi, pred, score in zip(mmsi_order, preds, scores):
        if pred == -1:
            last_pos = positions_by_mmsi[mmsi][-1]
            anomalies.append({
                "mmsi": mmsi, "timestamp": last_pos["timestamp"], "anomaly_type": "ML_OUTLIER",
                "severity": "MEDIUM" if score > -0.15 else "HIGH",
                "lat": last_pos["lat"], "lon": last_pos["lon"],
                "details": f"IsolationForest flagged trajectory as anomalous vs fleet (score={score:.3f})",
            })
    return anomalies


def run_all_anomaly_detection(positions):
    """positions: flat list of AIS position dicts. Returns combined anomaly list."""
    by_mmsi = defaultdict(list)
    for p in positions:
        by_mmsi[p["mmsi"]].append(p)
    for mmsi in by_mmsi:
        by_mmsi[mmsi].sort(key=lambda p: p["timestamp"])

    anomalies = []
    anomalies.extend(detect_rule_based_anomalies(by_mmsi))
    anomalies.extend(detect_ml_anomalies(by_mmsi))
    return anomalies


def detect_anomalies(db, run_id) -> list[dict]:
    """Create explainable AIS anomaly alerts for one stored run."""
    import json
    from .config import settings
    from .features import compute_all_features
    from .geo import haversine_km, point_in_bbox
    from .models import AISPosition, AnomalyAlert, RestrictedZone

    db.query(AnomalyAlert).filter(AnomalyAlert.run_id == run_id).delete()
    zone = db.query(RestrictedZone).filter(RestrictedZone.run_id == run_id).first()
    z = {"min_lat": zone.min_lat, "max_lat": zone.max_lat, "min_lon": zone.min_lon, "max_lon": zone.max_lon}
    positions = db.query(AISPosition).filter(AISPosition.run_id == run_id).order_by(AISPosition.timestamp).all()
    by_mmsi = defaultdict(list)
    for pos in positions:
        by_mmsi[pos.mmsi].append(pos)
    created = []

    def add(payload):
        row = AnomalyAlert(run_id=run_id, evidence_json=json.dumps(payload.pop("evidence", {})), **payload)
        db.add(row)
        created.append(payload)

    for mmsi, track in by_mmsi.items():
        for prev, cur in zip(track, track[1:]):
            dt_minutes = (cur.timestamp - prev.timestamp).total_seconds() / 60
            if dt_minutes <= 0:
                continue
            distance_km = haversine_km(prev.lat, prev.lon, cur.lat, cur.lon)
            required_knots = distance_km / 1.852 / (dt_minutes / 60)
            near_zone = point_in_bbox(cur.lat, cur.lon, z) or point_in_bbox(prev.lat, prev.lon, z)
            if dt_minutes > settings.ais_gap_minutes:
                add({
                    "mmsi": mmsi,
                    "alert_type": "AIS_GAP_IN_RESTRICTED_ZONE" if near_zone else "AIS_GAP",
                    "severity": "high" if near_zone else "medium",
                    "confidence": 0.84 if near_zone else 0.70,
                    "timestamp": cur.timestamp,
                    "lat": cur.lat,
                    "lon": cur.lon,
                    "explanation": f"AIS silent for {dt_minutes:.0f} minutes before this ping.",
                    "evidence": {"gap_minutes": round(dt_minutes, 1), "near_restricted_zone": near_zone},
                })
            if required_knots > settings.max_plausible_speed_knots:
                add({
                    "mmsi": mmsi,
                    "alert_type": "IMPOSSIBLE_SPEED_JUMP",
                    "severity": "high",
                    "confidence": min(0.98, required_knots / 100),
                    "timestamp": cur.timestamp,
                    "lat": cur.lat,
                    "lon": cur.lon,
                    "explanation": f"Consecutive AIS fixes require {required_knots:.1f} knots over {distance_km:.1f} km in {dt_minutes:.1f} minutes.",
                    "evidence": {"distance_km": round(distance_km, 2), "delta_minutes": round(dt_minutes, 2), "required_knots": round(required_knots, 2)},
                })

    features = compute_all_features(db, run_id)
    for feat in features:
        if feat["loitering_score"] >= 0.9 and feat["zone_minutes"] >= 40:
            last = by_mmsi[feat["mmsi"]][-1]
            add({
                "mmsi": feat["mmsi"],
                "alert_type": "LOITERING_NEAR_RESTRICTED_ZONE",
                "severity": "medium",
                "confidence": min(0.95, feat["loitering_score"]),
                "timestamp": last.timestamp,
                "lat": last.lat,
                "lon": last.lon,
                "explanation": "Track shows high path distance with low displacement near the restricted zone.",
                "evidence": feat,
            })

    if len(features) >= 10:
        keys = ["avg_sog", "max_sog", "std_sog", "avg_turn_rate", "max_turn_rate", "gap_count", "max_gap_minutes", "zone_minutes", "sinuosity", "loitering_score"]
        matrix = np.array([[feat[k] for k in keys] for feat in features], dtype=float)
        model = IsolationForest(contamination=0.14, random_state=42)
        preds = model.fit_predict(matrix)
        scores = model.decision_function(matrix)
        for feat, pred, score in zip(features, preds, scores):
            if pred == -1:
                last = by_mmsi[feat["mmsi"]][-1]
                add({
                    "mmsi": feat["mmsi"],
                    "alert_type": "ML_TRAJECTORY_ANOMALY",
                    "severity": "medium" if score > -0.08 else "high",
                    "confidence": min(0.93, 0.62 + abs(float(score))),
                    "timestamp": last.timestamp,
                    "lat": last.lat,
                    "lon": last.lon,
                    "explanation": f"IsolationForest scored this vessel as unusual relative to the fleet (score={score:.3f}).",
                    "evidence": feat,
                })
    db.commit()
    return created
