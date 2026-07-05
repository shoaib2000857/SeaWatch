# SeaWatch MVP

Autonomous maritime-domain awareness prototype: AIS + simulated SAR fusion,
behavioral anomaly detection, and dark-vessel correlation.

## What this actually is (read before demoing it)

This MVP runs on **synthetic data**, not live feeds. That's a scope decision,
not a shortcut you can quietly skip past:

- **AIS**: real feeds (AISHub, Spire, MarineTraffic) require a receiver-sharing
  agreement or a paid API key. `backend/generate_data.py` generates AIS-shaped
  tracks with the same schema (mmsi, timestamp, lat, lon, sog, cog) a real feed
  would produce, including a subset of vessels that go "dark" (AIS off) inside
  a simulated restricted zone — the exact pattern illegal fishing takes.
- **SAR/satellite**: real satellite vessel detection needs a model trained on
  something like the **xView3-SAR** dataset (Sentinel-1 imagery, built
  specifically for this dark-vessel problem) — multi-GB downloads unreachable
  from a sandboxed environment. The generator simulates SAR "passes" that catch
  a probabilistic fraction of dark vessels, plus a few false positives, so the
  correlation logic has something realistic to chew on.

**The pipeline architecture is written so both are swappable** without
touching anomaly.py or darkvessel.py — see the "Swap-in path to production"
notes in each file's docstring.

## What's real, not simulated

- The **anomaly detection logic** (AIS gap detection, physically-implausible
  speed jump / spoofing-candidate detection, loitering detection, and an
  IsolationForest over trajectory features) runs on the synthetic data exactly
  as it would run on real AIS.
- The **dark-vessel correlation algorithm** (space/time matching between SAR
  detections and AIS tracks, with a confidence floor to separate "unmatched
  because dark" from "unmatched because sensor noise") is the actual
  detection logic, not a mock.

## Architecture

```
generate_data.py  →  main.py (/simulate/run)  →  SQLite
                         │
                         ├─ anomaly.py     (rule-based + IsolationForest)
                         └─ darkvessel.py  (SAR ↔ AIS correlation)
                         │
                    FastAPI endpoints  →  frontend/index.html (Leaflet dashboard)
```

## Running it

```bash
cd backend
pip install -r ../requirements.txt --break-system-packages   # if on a managed system, drop that flag
uvicorn main:app --host 0.0.0.0 --port 8811
```

Then open `frontend/index.html` in a browser (it talks to `http://127.0.0.1:8811`).
Click **Re-run Simulation** to regenerate a fresh synthetic scenario.

API docs: `http://127.0.0.1:8811/docs` (FastAPI auto-generated Swagger UI).

## Known limitations / what an interviewer will ask about

1. **No real satellite tasking or live AIS ingestion** — by design, see above.
2. **Spoofing detection is a heuristic, not a signal-analysis solution.** Real
   AIS spoofing detection uses multi-receiver time-difference-of-arrival (TDOA)
   analysis on the radio signal itself. What's here (implausible speed/position
   jumps) catches sloppy spoofing, not sophisticated spoofing.
3. **SQLite, not PostGIS.** Fine for an MVP demo; `db.py` documents exactly
   what changes for a Postgres+PostGIS swap (geometry columns instead of float
   lat/lon, spatial indexes instead of Python-side haversine).
4. **No task queue.** Real ingestion needs Celery/RabbitMQ workers polling a
   live feed on a schedule — right now `/simulate/run` does everything
   synchronously in one request, which is fine for a few thousand positions
   but won't scale to a real multi-day AIS volume (millions of pings/day
   globally).
5. **No auth, no multi-agency access control.** A real coast-guard dashboard
   needs role-based access and audit logging on who queried/tasked what.

## Roadmap to "full version" (from the pitch doc)

- Swap synthetic AIS for a real feed (AISHub community feed is the cheapest
  real entry point) via a Celery beat schedule.
- Fine-tune a detector on xView3-SAR and swap it in for `generate_sar_passes`.
- Move to Postgres+PostGIS; replace haversine loops with `ST_DWithin` queries.
- Add a scoring/priority model for interdiction tasking (which dark contact
  gets a patrol boat sent first) — this is a legitimately novel research
  contribution if you want a paper out of this (maritime anomaly detection +
  interdiction-tasking optimization is a thinner literature than detection alone).
