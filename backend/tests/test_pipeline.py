from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from backend.anomaly import detect_anomalies
from backend.darkvessel import detect_dark_vessels
from backend.db import Base, SessionLocal, engine
from backend.main import app
from backend.models import AISPosition, RestrictedZone, SARDetection, SimulationRun, Vessel


def reset_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def seed_basic_run():
    reset_db()
    db = SessionLocal()
    run = SimulationRun(created_at=datetime.utcnow(), seed=1, vessel_count=1, dark_vessel_count=1, sar_detection_count=1)
    db.add(run)
    db.flush()
    vessel = Vessel(run_id=run.id, mmsi="419000001", name="TEST", vessel_type="fishing", flag="IN", length_m=30, is_truth_dark_actor=True)
    db.add(vessel)
    db.add(RestrictedZone(run_id=run.id, name="Z", min_lat=9, max_lat=10, min_lon=72, max_lon=73, zone_type="restricted"))
    db.flush()
    return db, run.id, vessel.id


def test_ais_gap_detection():
    db, run_id, vessel_id = seed_basic_run()
    t = datetime(2026, 1, 1, 0, 0)
    db.add_all([
        AISPosition(run_id=run_id, vessel_id=vessel_id, mmsi="419000001", timestamp=t, lat=9.5, lon=72.5, sog=4, cog=90),
        AISPosition(run_id=run_id, vessel_id=vessel_id, mmsi="419000001", timestamp=t + timedelta(minutes=60), lat=9.55, lon=72.55, sog=4, cog=90),
    ])
    db.commit()
    alerts = detect_anomalies(db, run_id)
    assert any(a["alert_type"] == "AIS_GAP_IN_RESTRICTED_ZONE" for a in alerts)
    db.close()


def test_impossible_speed_jump():
    db, run_id, vessel_id = seed_basic_run()
    t = datetime(2026, 1, 1, 0, 0)
    db.add_all([
        AISPosition(run_id=run_id, vessel_id=vessel_id, mmsi="419000001", timestamp=t, lat=9.1, lon=72.1, sog=4, cog=90),
        AISPosition(run_id=run_id, vessel_id=vessel_id, mmsi="419000001", timestamp=t + timedelta(minutes=5), lat=10.8, lon=73.8, sog=4, cog=90),
    ])
    db.commit()
    alerts = detect_anomalies(db, run_id)
    assert any(a["alert_type"] == "IMPOSSIBLE_SPEED_JUMP" for a in alerts)
    db.close()


def test_dark_vessel_unmatched_sar():
    db, run_id, vessel_id = seed_basic_run()
    t = datetime(2026, 1, 1, 0, 0)
    db.add(AISPosition(run_id=run_id, vessel_id=vessel_id, mmsi="419000001", timestamp=t, lat=8.0, lon=71.0, sog=4, cog=90))
    db.add(SARDetection(run_id=run_id, timestamp=t, lat=9.5, lon=72.5, confidence=0.9, estimated_length_m=30, matched_truth_mmsi="419000001"))
    db.commit()
    alerts = detect_dark_vessels(db, run_id)
    assert len(alerts) == 1
    db.close()


def test_matched_sar_not_dark():
    db, run_id, vessel_id = seed_basic_run()
    t = datetime(2026, 1, 1, 0, 0)
    db.add(AISPosition(run_id=run_id, vessel_id=vessel_id, mmsi="419000001", timestamp=t, lat=9.5, lon=72.5, sog=4, cog=90))
    db.add(SARDetection(run_id=run_id, timestamp=t, lat=9.51, lon=72.51, confidence=0.9, estimated_length_m=30, matched_truth_mmsi="419000001"))
    db.commit()
    alerts = detect_dark_vessels(db, run_id)
    assert alerts == []
    db.close()


def test_health_api():
    reset_db()
    client = TestClient(app)
    assert client.get("/health").json()["status"] == "ok"


def test_simulate_run_api():
    reset_db()
    client = TestClient(app)
    response = client.post("/simulate/run", json={"seed": 7, "vessel_count": 12, "hours": 4})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["summary"]["dark_vessel_alerts"] >= 0
