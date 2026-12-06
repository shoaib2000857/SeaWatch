# SeaWatch Architecture

SeaWatch uses synthetic sensors for the prototype, but the backend is split along production boundaries:

Synthetic sensor generation -> ingestion -> SQLite database -> anomaly engine -> SAR/AIS correlation -> FastAPI -> Next.js dashboard.

`generate_data.py` is the only module that knows synthetic truth. `anomaly.py` only reads AIS-shaped rows. `darkvessel.py` only reads SAR detections and AIS positions. That separation keeps future live AIS and satellite detector adapters from leaking into detection logic.

For production, the same pipeline becomes:

AIS provider or receiver network -> ingestion workers -> Postgres/PostGIS -> detection workers -> API -> authenticated operations dashboard.
