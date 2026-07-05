"""
Synthetic maritime data generator.

WHY SYNTHETIC: real AIS feeds (AISHub/Spire/MarineTraffic) require paid
access or a receiver-sharing agreement, and real SAR imagery (Sentinel-1,
xView3) requires multi-GB downloads from Copernicus, unreachable from
this sandbox. This generator produces AIS-like tracks and SAR-like
detections with the SAME statistical shape as the real problem:

  - Vessels transiting normally (fishing vessels, cargo, tankers)
  - A subset of vessels going "dark" (AIS transponder off) inside a
    simulated Exclusive Economic Zone (EEZ) / restricted fishing area,
    continuing to move (simulating illegal fishing)
  - Simulated SAR satellite passes that catch a fraction of the dark
    vessels on camera during their dark window (satellites don't have
    100% temporal coverage - captured as a detection probability)

Swap-in path for real data: replace `generate_ais_stream()` with a
consumer of a real AIS feed (same output schema: mmsi, timestamp, lat,
lon, sog, cog) and replace `generate_sar_passes()` with a call into an
xView3-trained detector run against real Sentinel-1 scenes. Nothing
downstream (anomaly.py, darkvessel.py) needs to change.
"""
import random
import math
from datetime import datetime, timedelta

random.seed(42)

# Simulated EEZ / restricted fishing zone bounding box (Gulf of Guinea-ish)
ZONE_LAT_MIN, ZONE_LAT_MAX = 2.0, 6.0
ZONE_LON_MIN, ZONE_LON_MAX = 3.0, 8.0

VESSEL_TYPES = ["fishing", "cargo", "tanker", "fishing", "fishing"]  # weighted toward fishing


def _new_vessel(i):
    return {
        "mmsi": f"6{100000 + i}",
        "name": f"VESSEL-{i:03d}",
        "vessel_type": random.choice(VESSEL_TYPES),
        "flag": random.choice(["NG", "GH", "CI", "unknown"]),
    }


def generate_ais_stream(n_vessels=40, hours=48, step_minutes=10, dark_fraction=0.15):
    """
    Returns:
      vessels: list of vessel metadata dicts
      positions: list of AIS position dicts (only emitted while transponder is ON)
      dark_windows: list of (mmsi, start_ts, end_ts, dark_track) for vessels that went dark,
                    dark_track is the ground-truth positions during the dark period
                    (used only to generate SAR detections - the "real" pipeline
                    would never see this, it's our simulation's hidden truth)
    """
    vessels = [_new_vessel(i) for i in range(n_vessels)]
    n_dark = max(1, int(n_vessels * dark_fraction))
    dark_vessel_mmsis = set(v["mmsi"] for v in random.sample(vessels, n_dark))

    start_time = datetime(2026, 6, 1, 0, 0, 0)
    n_steps = int((hours * 60) / step_minutes)

    positions = []
    dark_windows = []

    for v in vessels:
        lat = random.uniform(ZONE_LAT_MIN, ZONE_LAT_MAX)
        lon = random.uniform(ZONE_LON_MIN, ZONE_LON_MAX)
        cog = random.uniform(0, 360)
        sog = random.uniform(4, 12) if v["vessel_type"] != "fishing" else random.uniform(1, 6)

        is_dark_candidate = v["mmsi"] in dark_vessel_mmsis
        dark_start_step = random.randint(int(n_steps * 0.3), int(n_steps * 0.6)) if is_dark_candidate else None
        dark_duration_steps = random.randint(6, 18) if is_dark_candidate else 0  # 1-3 hours dark

        dark_track = []
        in_dark = False
        dark_start_ts, dark_end_ts = None, None

        for step in range(n_steps):
            ts = start_time + timedelta(minutes=step * step_minutes)

            # slight random walk in course/speed
            cog = (cog + random.uniform(-8, 8)) % 360
            sog = max(0.2, sog + random.uniform(-0.5, 0.5))

            # move vessel
            dist_nm = sog * (step_minutes / 60.0)
            dlat = (dist_nm / 60.0) * math.cos(math.radians(cog))
            dlon = (dist_nm / 60.0) * math.sin(math.radians(cog)) / math.cos(math.radians(lat))
            lat += dlat
            lon += dlon

            entering_dark = is_dark_candidate and step == dark_start_step
            leaving_dark = is_dark_candidate and step == dark_start_step + dark_duration_steps

            if entering_dark:
                in_dark = True
                dark_start_ts = ts
                # while dark, slow to "fishing" speed to simulate illegal fishing behavior
                sog = random.uniform(0.5, 2.5)
            if leaving_dark:
                in_dark = False
                dark_end_ts = ts

            if in_dark:
                dark_track.append({"timestamp": ts, "lat": lat, "lon": lon})
                # NOTE: no AIS position emitted - transponder is "off"
            else:
                positions.append({
                    "mmsi": v["mmsi"], "timestamp": ts,
                    "lat": round(lat, 5), "lon": round(lon, 5),
                    "sog": round(sog, 2), "cog": round(cog, 1),
                })

        if is_dark_candidate and dark_track:
            dark_windows.append({
                "mmsi": v["mmsi"],
                "start": dark_start_ts,
                "end": dark_end_ts or (dark_start_ts + timedelta(minutes=dark_duration_steps * step_minutes)),
                "track": dark_track,
            })

    # inject a handful of physically-implausible spoofing-style jumps for a few normal vessels
    spoof_targets = random.sample([v["mmsi"] for v in vessels], min(3, len(vessels)))
    for mmsi in spoof_targets:
        candidates = [p for p in positions if p["mmsi"] == mmsi]
        if len(candidates) > 5:
            idx = random.randint(2, len(candidates) - 2)
            candidates[idx]["lat"] += random.choice([-1, 1]) * random.uniform(2.0, 4.0)
            candidates[idx]["lon"] += random.choice([-1, 1]) * random.uniform(2.0, 4.0)

    return vessels, positions, dark_windows


def generate_sar_passes(dark_windows, capture_probability=0.6, position_noise_km=0.8, false_positive_rate=0.1):
    """
    Simulate satellite SAR passes catching some dark vessels.
    Each dark window has `capture_probability` chance of at least one SAR
    hit landing inside it. A position noise term simulates sensor/geolocation
    error. Also injects a few false-positive detections (e.g. buoys, noise)
    to make the correlation step realistic (not everything is a real dark vessel).
    """
    detections = []
    for dw in dark_windows:
        if random.random() < capture_probability and dw["track"]:
            hit = random.choice(dw["track"])
            noise_deg = position_noise_km / 111.0  # rough km->degree conversion
            detections.append({
                "timestamp": hit["timestamp"] + timedelta(minutes=random.randint(-5, 5)),
                "lat": hit["lat"] + random.uniform(-noise_deg, noise_deg),
                "lon": hit["lon"] + random.uniform(-noise_deg, noise_deg),
                "length_m": random.uniform(15, 60),
                "confidence": round(random.uniform(0.65, 0.97), 2),
                "ground_truth_mmsi": dw["mmsi"],  # hidden truth, not exposed to the detection pipeline
            })

    n_false_positives = max(1, int(len(dark_windows) * false_positive_rate))
    for _ in range(n_false_positives):
        detections.append({
            "timestamp": datetime(2026, 6, 1) + timedelta(minutes=random.randint(0, 48 * 60)),
            "lat": random.uniform(ZONE_LAT_MIN, ZONE_LAT_MAX),
            "lon": random.uniform(ZONE_LON_MIN, ZONE_LON_MAX),
            "length_m": random.uniform(5, 15),
            "confidence": round(random.uniform(0.4, 0.6), 2),
            "ground_truth_mmsi": None,
        })

    return detections


def generate_scenario(
    seed: int | None = None,
    vessel_count: int = 40,
    hours: int = 8,
    ping_interval_minutes: int = 5,
    dark_fraction: float = 0.15,
    false_positive_sar_count: int = 4,
) -> dict:
    """Generate a complete AIS/SAR scenario with hidden truth for metrics.

    Production swap-in path: replace this generator with adapters that emit
    the same AIS and SAR shaped dictionaries. Downstream ingestion, anomaly
    detection, correlation, metrics, API, and dashboard code should stay intact.
    """
    from datetime import datetime, timedelta
    from .geo import point_in_bbox, project_position

    rng = random.Random(42 if seed is None else seed)
    start = datetime(2026, 6, 1, 6, 0, 0)
    steps = int(hours * 60 / ping_interval_minutes)
    zone = {
        "name": "Laccadive Restricted Fishing Box",
        "min_lat": 9.25,
        "max_lat": 10.45,
        "min_lon": 72.35,
        "max_lon": 73.65,
        "zone_type": "restricted_fishing",
    }
    behavior_choices = ["normal_transit", "fishing_loiter", "dark_fishing", "spoofing_candidate", "border_skimmer"]
    dark_count = max(1, int(vessel_count * dark_fraction))
    forced_dark = set(rng.sample(range(vessel_count), dark_count))
    vessels, ais_positions, sar_detections, truth_tracks = [], [], [], {}

    for i in range(vessel_count):
        behavior = rng.choices(behavior_choices, weights=[0.48, 0.18, 0.16, 0.08, 0.10])[0]
        if i in forced_dark:
            behavior = "dark_fishing"
        mmsi = str(419000000 + i)
        vessel_type = "fishing" if behavior in {"fishing_loiter", "dark_fishing", "border_skimmer"} else rng.choice(["cargo", "tanker", "research", "patrol"])
        length_m = rng.uniform(18, 70) if vessel_type == "fishing" else rng.uniform(80, 230)
        vessels.append({
            "mmsi": mmsi,
            "name": f"SEAWATCH-{i:03d}",
            "vessel_type": vessel_type,
            "flag": rng.choice(["IN", "LK", "MV", "SG", "ID", "unknown"]),
            "length_m": round(length_m, 1),
            "is_truth_dark_actor": behavior == "dark_fishing",
            "behavior": behavior,
        })

        if behavior == "border_skimmer":
            lat, lon, cog, sog = rng.uniform(8.85, 9.05), rng.uniform(72.1, 73.9), rng.uniform(70, 110), rng.uniform(6, 10)
        elif behavior in {"dark_fishing", "fishing_loiter"}:
            lat, lon, cog, sog = rng.uniform(9.0, 9.35), rng.uniform(72.45, 73.45), rng.uniform(5, 35), rng.uniform(5, 9)
        else:
            lat, lon, cog, sog = rng.uniform(8.4, 11.1), rng.uniform(71.7, 74.2), rng.uniform(0, 360), rng.uniform(8, 18)

        dark_start = int(steps * rng.uniform(0.35, 0.55)) if behavior == "dark_fishing" else None
        dark_end = min(steps - 1, dark_start + rng.randint(14, 28)) if dark_start else None
        truth_tracks[mmsi] = []
        for step in range(steps):
            ts = start + timedelta(minutes=step * ping_interval_minutes)
            if behavior in {"fishing_loiter", "dark_fishing"} and point_in_bbox(lat, lon, zone):
                sog = max(0.5, min(3.0, sog + rng.uniform(-0.45, 0.35)))
                cog = (cog + rng.uniform(-55, 55)) % 360
            elif behavior == "border_skimmer":
                sog = max(5, min(11, sog + rng.uniform(-0.4, 0.4)))
                cog = rng.uniform(80, 110) if lat > zone["min_lat"] - 0.08 else cog
            else:
                sog = max(3, sog + rng.uniform(-0.6, 0.6))
                cog = (cog + rng.uniform(-8, 8)) % 360
            lat, lon = project_position(lat, lon, sog, cog, ping_interval_minutes)
            truth_tracks[mmsi].append({"timestamp": ts, "lat": lat, "lon": lon, "sog": sog, "cog": cog})
            ais_off = behavior == "dark_fishing" and dark_start <= step <= dark_end and point_in_bbox(lat, lon, zone)
            if not ais_off:
                ais_positions.append({
                    "mmsi": mmsi,
                    "timestamp": ts,
                    "lat": round(lat, 5),
                    "lon": round(lon, 5),
                    "sog": round(sog, 2),
                    "cog": round(cog, 1),
                    "source": "synthetic_ais",
                    "is_synthetic_gap_marker": False,
                })

        if behavior == "spoofing_candidate":
            track = [p for p in ais_positions if p["mmsi"] == mmsi]
            if len(track) > 8:
                jump = track[len(track) // 2]
                jump["lat"] += rng.choice([-1, 1]) * rng.uniform(0.8, 1.4)
                jump["lon"] += rng.choice([-1, 1]) * rng.uniform(0.8, 1.4)

    pass_times = [start + timedelta(minutes=rng.randint(45, hours * 60 - 45)) for _ in range(rng.randint(2, 4))]
    for pass_time in pass_times:
        for vessel in vessels:
            nearest = min(truth_tracks[vessel["mmsi"]], key=lambda p: abs((p["timestamp"] - pass_time).total_seconds()))
            if abs((nearest["timestamp"] - pass_time).total_seconds()) > 9 * 60:
                continue
            prob = 0.7 if vessel["is_truth_dark_actor"] and point_in_bbox(nearest["lat"], nearest["lon"], zone) else 0.18
            if rng.random() <= prob:
                noise = rng.uniform(0.05, 0.7) / 111
                sar_detections.append({
                    "timestamp": nearest["timestamp"] + timedelta(minutes=rng.randint(-4, 4)),
                    "lat": round(nearest["lat"] + rng.uniform(-noise, noise), 5),
                    "lon": round(nearest["lon"] + rng.uniform(-noise, noise), 5),
                    "confidence": round(rng.uniform(0.55, 0.98), 2),
                    "estimated_length_m": round(vessel["length_m"] * rng.uniform(0.82, 1.18), 1),
                    "detection_type": "synthetic_sar",
                    "matched_truth_mmsi": vessel["mmsi"],
                    "is_false_positive": False,
                })

    for _ in range(false_positive_sar_count):
        sar_detections.append({
            "timestamp": start + timedelta(minutes=rng.randint(0, hours * 60)),
            "lat": round(rng.uniform(8.9, 10.7), 5),
            "lon": round(rng.uniform(72.0, 74.0), 5),
            "confidence": round(rng.uniform(0.45, 0.74), 2),
            "estimated_length_m": round(rng.uniform(8, 28), 1),
            "detection_type": "synthetic_sar_false_positive",
            "matched_truth_mmsi": None,
            "is_false_positive": True,
        })

    return {
        "run_metadata": {
            "created_at": datetime.utcnow(),
            "seed": 42 if seed is None else seed,
            "vessel_count": vessel_count,
            "dark_vessel_count": dark_count,
            "sar_detection_count": len(sar_detections),
            "notes": "Synthetic AIS and SAR scenario; no live feeds or real imagery.",
        },
        "restricted_zone": zone,
        "vessels": vessels,
        "ais_positions": ais_positions,
        "sar_detections": sar_detections,
        "truth": {"tracks": truth_tracks, "dark_mmsis": [v["mmsi"] for v in vessels if v["is_truth_dark_actor"]]},
    }
