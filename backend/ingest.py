from .models import AISPosition, RestrictedZone, SARDetection, SimulationRun, Vessel


def ingest_scenario(db, scenario: dict) -> int:
    meta = scenario["run_metadata"]
    run = SimulationRun(**meta)
    db.add(run)
    db.flush()
    vessel_by_mmsi = {}
    for vessel in scenario["vessels"]:
        clean = {k: v for k, v in vessel.items() if k != "behavior"}
        row = Vessel(run_id=run.id, **clean)
        db.add(row)
        db.flush()
        vessel_by_mmsi[row.mmsi] = row.id
    db.add(RestrictedZone(run_id=run.id, **scenario["restricted_zone"]))
    for pos in scenario["ais_positions"]:
        db.add(AISPosition(run_id=run.id, vessel_id=vessel_by_mmsi.get(pos["mmsi"]), **pos))
    for det in scenario["sar_detections"]:
        db.add(SARDetection(run_id=run.id, **det))
    db.commit()
    return run.id
