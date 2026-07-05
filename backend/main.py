from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .anomaly import detect_anomalies
from .darkvessel import detect_dark_vessels
from .db import get_db, init_db
from .export import build_alerts_csv, build_run_geojson
from .generate_data import generate_scenario
from .ingest import ingest_scenario
from .metrics import compute_run_metrics
from .models import AISPosition, AnomalyAlert, DarkVesselAlert, SARDetection, SimulationRun, Vessel
from .schemas import SimulationRequest

app = FastAPI(title="SeaWatch", version="0.2.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
init_db()


def _latest_run(db: Session):
    run = db.query(SimulationRun).order_by(SimulationRun.created_at.desc(), SimulationRun.id.desc()).first()
    if not run:
        raise HTTPException(status_code=404, detail="No simulation run exists yet.")
    return run


@app.get("/health")
def health():
    return {"status": "ok", "service": "seawatch-api"}


@app.post("/simulate/run")
def simulate_run(request: SimulationRequest = SimulationRequest(), db: Session = Depends(get_db)):
    scenario = generate_scenario(**request.model_dump())
    run_id = ingest_scenario(db, scenario)
    detect_anomalies(db, run_id)
    detect_dark_vessels(db, run_id)
    metrics = compute_run_metrics(db, run_id)
    return {
        "run_id": run_id,
        "status": "ok",
        "summary": {
            "total_vessels": metrics["total_vessels"],
            "ais_positions": metrics["total_ais_positions"],
            "sar_detections": metrics["total_sar_detections"],
            "anomaly_alerts": metrics["total_anomaly_alerts"],
            "dark_vessel_alerts": metrics["total_dark_alerts"],
        },
        "metrics": metrics,
    }


@app.get("/runs")
def runs(db: Session = Depends(get_db)):
    rows = db.query(SimulationRun).order_by(SimulationRun.id.desc()).all()
    return [{"id": r.id, "created_at": r.created_at.isoformat(), "seed": r.seed, "vessel_count": r.vessel_count, "dark_vessel_count": r.dark_vessel_count, "sar_detection_count": r.sar_detection_count, "notes": r.notes} for r in rows]


@app.get("/runs/latest")
def latest_run(db: Session = Depends(get_db)):
    r = _latest_run(db)
    return {"id": r.id, "created_at": r.created_at.isoformat(), "seed": r.seed, "vessel_count": r.vessel_count, "dark_vessel_count": r.dark_vessel_count, "sar_detection_count": r.sar_detection_count, "notes": r.notes}


@app.get("/runs/latest/geojson")
def latest_geojson(db: Session = Depends(get_db)):
    return build_run_geojson(db, _latest_run(db).id)


@app.get("/runs/{run_id}")
def run_detail(run_id: int, db: Session = Depends(get_db)):
    r = db.query(SimulationRun).filter(SimulationRun.id == run_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="run not found")
    return {"id": r.id, "created_at": r.created_at.isoformat(), "seed": r.seed, "metrics": compute_run_metrics(db, run_id)}


@app.get("/runs/{run_id}/vessels")
def run_vessels(run_id: int, db: Session = Depends(get_db)):
    return db.query(Vessel).filter(Vessel.run_id == run_id).all()


@app.get("/runs/{run_id}/ais")
def run_ais(run_id: int, db: Session = Depends(get_db)):
    return db.query(AISPosition).filter(AISPosition.run_id == run_id).limit(10000).all()


@app.get("/runs/{run_id}/sar")
def run_sar(run_id: int, db: Session = Depends(get_db)):
    return db.query(SARDetection).filter(SARDetection.run_id == run_id).all()


@app.get("/runs/{run_id}/anomalies")
def run_anomalies(run_id: int, db: Session = Depends(get_db)):
    return db.query(AnomalyAlert).filter(AnomalyAlert.run_id == run_id).all()


@app.get("/runs/{run_id}/dark-vessels")
def run_dark_vessels(run_id: int, db: Session = Depends(get_db)):
    return db.query(DarkVesselAlert).filter(DarkVesselAlert.run_id == run_id).all()


@app.get("/runs/{run_id}/metrics")
def run_metrics(run_id: int, db: Session = Depends(get_db)):
    return compute_run_metrics(db, run_id)


@app.get("/runs/{run_id}/geojson")
def run_geojson(run_id: int, db: Session = Depends(get_db)):
    return build_run_geojson(db, run_id)


@app.get("/runs/{run_id}/export/alerts.csv")
def alerts_csv(run_id: int, db: Session = Depends(get_db)):
    return Response(
        build_alerts_csv(db, run_id),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="seawatch-run-{run_id}-alerts.csv"'},
    )
