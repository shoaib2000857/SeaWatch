# Demo Script

Open the Next.js dashboard and the FastAPI docs.

Say: "This MVP uses synthetic data because live AIS feeds require access agreements/API keys and real SAR vessel detection requires large satellite datasets and trained models. The detection and correlation logic is real and production-shaped."

Click "Re-run Simulation." Explain that SeaWatch generates AIS-shaped vessel tracks, a restricted zone, synthetic SAR passes, and a subset of vessels that turn AIS off near the zone.

Point to the map layers: cyan AIS tracks, the restricted zone, SAR detections, anomaly markers, and red dark-vessel candidates.

Open a dark-vessel popup. Explain that the alert was created because a SAR detection had no AIS match within the configured space/time window.

Close with the metrics cards: precision, recall, F1, anomaly count, and dark-vessel candidate count are computed against synthetic truth only for evaluation.
