# SeaWatch

SeaWatch is a local maritime-domain awareness prototype for AIS + simulated SAR fusion, behavioral anomaly detection, and dark-vessel correlation.

## Honest Scope

SeaWatch uses synthetic AIS/SAR data. It does not use live AIS feeds or real satellite imagery. Live AIS providers require access agreements/API keys, and SAR vessel detection requires large satellite datasets plus trained models.

What is real:

- AIS gap, impossible speed jump, loitering, and IsolationForest anomaly detection.
- SAR-to-AIS space/time correlation.
- Explainable dark-vessel alerting.
- FastAPI, SQLite storage, GeoJSON/CSV export, metrics, and a Next.js + Leaflet dashboard.

## Architecture

```text
Synthetic sensor generation
  -> ingestion
  -> SQLite
  -> AIS anomaly engine
  -> SAR/AIS dark-vessel correlation
  -> FastAPI
  -> Next.js Leaflet dashboard
```

Synthetic-only truth lives in `backend/generate_data.py` and `backend/metrics.py`. Detection modules operate on AIS/SAR-shaped records so real feeds can be swapped in later.

## Setup

```bash
pip install -r requirements.txt
cd frontend
npm install
```

## Run Backend

From the repo root:

```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8811
```

API docs are available at `http://127.0.0.1:8811/docs`.

## Run Frontend

```bash
cd frontend
npm run dev
```

Open `http://localhost:3000`. The dashboard talks to `http://127.0.0.1:8811`.

## Core Endpoints

- `GET /health`
- `POST /simulate/run`
- `GET /runs`
- `GET /runs/latest`
- `GET /runs/{run_id}`
- `GET /runs/{run_id}/vessels`
- `GET /runs/{run_id}/ais`
- `GET /runs/{run_id}/sar`
- `GET /runs/{run_id}/anomalies`
- `GET /runs/{run_id}/dark-vessels`
- `GET /runs/{run_id}/metrics`
- `GET /runs/{run_id}/geojson`
- `GET /runs/{run_id}/export/alerts.csv`

## Demo Flow

1. Start the backend and frontend.
2. Click `Re-run Simulation`.
3. Inspect the restricted zone, AIS tracks, SAR detections, anomaly markers, and red dark-vessel candidates.
4. Open a dark-vessel popup and read the no-AIS-match explanation.
5. Review precision, recall, and F1 against synthetic truth.

## Known Limitations

- Synthetic AIS/SAR only.
- Spoofing detection is heuristic, based on physically implausible jumps.
- SQLite is fine locally but should become Postgres/PostGIS for real spatial workloads.
- `/simulate/run` is synchronous; production ingestion needs workers.
- No auth/RBAC, alert acknowledgement, or audit logging yet.

## Swap-In Path To Production

- Real AIS provider: add an ingestion adapter for AISHub, MarineTraffic, Spire, or receiver-network AIS and write rows to `ais_positions`.
- Real SAR detector: write xView3/Sentinel-1 detector outputs into `sar_detections`.
- Database: migrate to Postgres/PostGIS and replace Python distance loops with spatial indexes and `ST_DWithin`.
- Workers: move ingestion and detection to Celery/RabbitMQ or a similar queue.
- Security: add auth, RBAC, agency scopes, and audit logs.

## Tests

```bash
pytest
```

## Interview Talking Points

- The MVP is honest about synthetic data but uses production-shaped boundaries.
- The generator can be removed without rewriting anomaly or correlation logic.
- Alerts are explainable, not just model scores.
- Metrics are computed only because synthetic truth exists; operational deployments would need analyst feedback loops.

_Last reviewed: 2026-12-08_
