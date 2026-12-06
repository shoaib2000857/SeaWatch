import csv
import io
import json
from collections import defaultdict

from .models import AISPosition, AnomalyAlert, DarkVesselAlert, RestrictedZone, SARDetection, Vessel


def build_run_geojson(db, run_id) -> dict:
    features = []
    zone = db.query(RestrictedZone).filter(RestrictedZone.run_id == run_id).first()
    if zone:
        features.append({
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [[[zone.min_lon, zone.min_lat], [zone.max_lon, zone.min_lat], [zone.max_lon, zone.max_lat], [zone.min_lon, zone.max_lat], [zone.min_lon, zone.min_lat]]]},
            "properties": {"kind": "restricted_zone", "name": zone.name, "zone_type": zone.zone_type},
        })
    vessel_meta = {v.mmsi: v for v in db.query(Vessel).filter(Vessel.run_id == run_id).all()}
    tracks = defaultdict(list)
    for pos in db.query(AISPosition).filter(AISPosition.run_id == run_id).order_by(AISPosition.timestamp).all():
        tracks[pos.mmsi].append(pos)
    for mmsi, track in tracks.items():
        vessel = vessel_meta.get(mmsi)
        features.append({
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": [[p.lon, p.lat] for p in track]},
            "properties": {
                "kind": "ais_track",
                "mmsi": mmsi,
                "name": vessel.name if vessel else mmsi,
                "vessel_type": vessel.vessel_type if vessel else "unknown",
                "flag": vessel.flag if vessel else "unknown",
                "point_count": len(track),
                "is_truth_dark_actor": vessel.is_truth_dark_actor if vessel else False,
            },
        })
    for det in db.query(SARDetection).filter(SARDetection.run_id == run_id).all():
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [det.lon, det.lat]},
            "properties": {"kind": "sar_detection", "id": det.id, "timestamp": det.timestamp.isoformat(), "confidence": det.confidence, "estimated_length_m": det.estimated_length_m, "detection_type": det.detection_type, "matched_truth_mmsi": det.matched_truth_mmsi, "is_false_positive": det.is_false_positive},
        })
    for alert in db.query(AnomalyAlert).filter(AnomalyAlert.run_id == run_id).all():
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [alert.lon, alert.lat]},
            "properties": {"kind": "anomaly_alert", "id": alert.id, "mmsi": alert.mmsi, "alert_type": alert.alert_type, "severity": alert.severity, "confidence": alert.confidence, "timestamp": alert.timestamp.isoformat(), "explanation": alert.explanation, "evidence": json.loads(alert.evidence_json)},
        })
    for alert in db.query(DarkVesselAlert).filter(DarkVesselAlert.run_id == run_id).all():
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [alert.lon, alert.lat]},
            "properties": {"kind": "dark_vessel_alert", "id": alert.id, "sar_detection_id": alert.sar_detection_id, "confidence": alert.confidence, "timestamp": alert.timestamp.isoformat(), "reason": alert.reason, "nearest_ais_distance_km": alert.nearest_ais_distance_km, "nearest_ais_mmsi": alert.nearest_ais_mmsi, "evidence": json.loads(alert.evidence_json)},
        })
    return {"type": "FeatureCollection", "features": features}


def build_alerts_csv(db, run_id) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["category", "timestamp", "mmsi", "type", "severity", "confidence", "lat", "lon", "explanation"])
    for alert in db.query(AnomalyAlert).filter(AnomalyAlert.run_id == run_id).all():
        writer.writerow(["anomaly", alert.timestamp.isoformat(), alert.mmsi, alert.alert_type, alert.severity, alert.confidence, alert.lat, alert.lon, alert.explanation])
    for alert in db.query(DarkVesselAlert).filter(DarkVesselAlert.run_id == run_id).all():
        writer.writerow(["dark_vessel", alert.timestamp.isoformat(), "", "DARK_VESSEL_CANDIDATE", "high", alert.confidence, alert.lat, alert.lon, alert.reason])
    return out.getvalue()
