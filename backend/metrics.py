import json

from .models import AISPosition, AnomalyAlert, DarkVesselAlert, SARDetection, Vessel


def compute_run_metrics(db, run_id) -> dict:
    truth_dark_mmsis = {v.mmsi for v in db.query(Vessel).filter(Vessel.run_id == run_id, Vessel.is_truth_dark_actor == True).all()}  # noqa: E712
    alerts = db.query(DarkVesselAlert).filter(DarkVesselAlert.run_id == run_id).all()
    true_positive = 0
    false_positive = 0
    detected_truth = set()
    for alert in alerts:
        evidence = json.loads(alert.evidence_json)
        truth_mmsi = evidence.get("matched_truth_mmsi")
        if truth_mmsi in truth_dark_mmsis and not evidence.get("is_false_positive"):
            true_positive += 1
            detected_truth.add(truth_mmsi)
        else:
            false_positive += 1
    false_negative = len(truth_dark_mmsis - detected_truth)
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "generated_dark_vessels": len(truth_dark_mmsis),
        "detected_dark_vessel_alerts": len(alerts),
        "true_positive_dark_detections": true_positive,
        "false_positive_dark_detections": false_positive,
        "false_negative_dark_vessels": false_negative,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "total_vessels": db.query(Vessel).filter(Vessel.run_id == run_id).count(),
        "total_ais_positions": db.query(AISPosition).filter(AISPosition.run_id == run_id).count(),
        "total_sar_detections": db.query(SARDetection).filter(SARDetection.run_id == run_id).count(),
        "total_anomaly_alerts": db.query(AnomalyAlert).filter(AnomalyAlert.run_id == run_id).count(),
        "total_dark_alerts": len(alerts),
    }
