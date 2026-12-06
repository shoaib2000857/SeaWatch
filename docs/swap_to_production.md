# Swap To Production

This MVP uses synthetic data because live AIS feeds require access agreements/API keys and real SAR vessel detection requires large satellite datasets and trained models. The detection and correlation logic is real and production-shaped.

Replace synthetic AIS by writing an adapter for AISHub, MarineTraffic, Spire, or a receiver network that inserts rows into `ais_positions` with `mmsi`, `timestamp`, `lat`, `lon`, `sog`, and `cog`.

Replace synthetic SAR with detector outputs from a Sentinel-1/xView3-style pipeline. The detector should write `sar_detections` with timestamp, coordinates, confidence, estimated length, and optional model metadata.

Replace SQLite with Postgres/PostGIS by changing `SEAWATCH_DATABASE_URL`, adding geometry columns, and moving distance queries from Python haversine loops to `ST_DWithin`/spatial indexes.

Replace synchronous simulation with Celery workers: one beat task for AIS ingestion, one task for SAR scene processing, and one task for periodic detection/correlation.

Add auth/RBAC before operational use. A real maritime dashboard needs agency roles, audit logs, alert acknowledgement, and export controls.
