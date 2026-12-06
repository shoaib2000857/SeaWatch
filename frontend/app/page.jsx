"use client";

import { Download, RefreshCw, Radar, Ship, TriangleAlert } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

const API = process.env.NEXT_PUBLIC_SEAWATCH_API ?? "http://127.0.0.1:8811";

function metric(metrics, key) {
  return metrics?.[key] ?? "0";
}

function fmt(value) {
  if (typeof value === "number") return value.toLocaleString();
  return value;
}

export default function Dashboard() {
  const mapRef = useRef(null);
  const layersRef = useRef({});
  const [run, setRun] = useState(null);
  const [metrics, setMetrics] = useState(null);
  const [geojson, setGeojson] = useState(null);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("Connect to the API or run a simulation.");

  const alerts = useMemo(() => {
    const features = geojson?.features ?? [];
    return features
      .filter((f) => ["dark_vessel_alert", "anomaly_alert"].includes(f.properties.kind))
      .sort((a, b) => String(b.properties.timestamp).localeCompare(String(a.properties.timestamp)));
  }, [geojson]);

  async function loadLatest() {
    const latest = await fetch(`${API}/runs/latest`).then((r) => {
      if (!r.ok) throw new Error("No simulation run exists yet");
      return r.json();
    });
    const [nextMetrics, nextGeojson] = await Promise.all([
      fetch(`${API}/runs/${latest.id}/metrics`).then((r) => r.json()),
      fetch(`${API}/runs/${latest.id}/geojson`).then((r) => r.json())
    ]);
    setRun(latest);
    setMetrics(nextMetrics);
    setGeojson(nextGeojson);
    setStatus(`Run ${latest.id} loaded.`);
  }

  async function rerun() {
    setBusy(true);
    setStatus("Generating synthetic AIS/SAR scenario...");
    try {
      const response = await fetch(`${API}/simulate/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ seed: Date.now() % 100000, vessel_count: 48, hours: 10 })
      }).then((r) => r.json());
      setRun({ id: response.run_id });
      setMetrics(response.metrics);
      const nextGeojson = await fetch(`${API}/runs/${response.run_id}/geojson`).then((r) => r.json());
      setGeojson(nextGeojson);
      setStatus(`Run ${response.run_id} complete.`);
    } catch (error) {
      setStatus(`API unavailable: ${error.message}`);
    } finally {
      setBusy(false);
    }
  }

  function downloadCsv() {
    if (!run?.id) return;
    window.location.href = `${API}/runs/${run.id}/export/alerts.csv`;
  }

  useEffect(() => {
    loadLatest().catch(() => rerun());
  }, []);

  useEffect(() => {
    let mounted = true;
    import("leaflet").then((L) => {
      if (!mounted) return;
      if (!mapRef.current) {
        mapRef.current = L.map("map", { zoomControl: true, attributionControl: false }).setView([9.85, 73.0], 8);
        L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", { maxZoom: 13 }).addTo(mapRef.current);
      }
      Object.values(layersRef.current).forEach((layer) => layer.remove());
      layersRef.current = {};
      if (!geojson?.features?.length) return;

      const zone = L.layerGroup().addTo(mapRef.current);
      const tracks = L.layerGroup().addTo(mapRef.current);
      const sar = L.layerGroup().addTo(mapRef.current);
      const anomalies = L.layerGroup().addTo(mapRef.current);
      const dark = L.layerGroup().addTo(mapRef.current);
      layersRef.current = { zone, tracks, sar, anomalies, dark };

      geojson.features.forEach((feature) => {
        const p = feature.properties;
        if (p.kind === "restricted_zone") {
          L.geoJSON(feature, { style: { color: "#f59e0b", weight: 2, fillColor: "#f59e0b", fillOpacity: 0.12 } })
            .bindPopup(`<b>${p.name}</b><br/>${p.zone_type}`)
            .addTo(zone);
        }
        if (p.kind === "ais_track") {
          L.geoJSON(feature, { style: { color: p.is_truth_dark_actor ? "#38bdf8" : "#22d3ee", weight: p.is_truth_dark_actor ? 2.5 : 1.4, opacity: 0.62 } })
            .bindPopup(`<b>${p.name}</b><br/>MMSI ${p.mmsi}<br/>${p.vessel_type} · ${p.point_count} AIS pings`)
            .addTo(tracks);
        }
        if (p.kind === "sar_detection") {
          const [lon, lat] = feature.geometry.coordinates;
          L.circleMarker([lat, lon], { radius: 4, color: "#a78bfa", fillColor: "#a78bfa", fillOpacity: 0.4, weight: 1 })
            .bindPopup(`<b>SAR Detection</b><br/>Confidence ${(p.confidence * 100).toFixed(0)}%<br/>${p.timestamp}`)
            .addTo(sar);
        }
        if (p.kind === "anomaly_alert") {
          const [lon, lat] = feature.geometry.coordinates;
          L.circleMarker([lat, lon], { radius: 5, color: "#f97316", fillColor: "#f97316", fillOpacity: 0.7, weight: 1.5 })
            .bindPopup(`<b>${p.alert_type}</b><br/>MMSI ${p.mmsi}<br/>${p.explanation}`)
            .addTo(anomalies);
        }
        if (p.kind === "dark_vessel_alert") {
          const [lon, lat] = feature.geometry.coordinates;
          L.circleMarker([lat, lon], { radius: 9, color: "#ef4444", fillColor: "#ef4444", fillOpacity: 0.45, weight: 3 })
            .bindPopup(`<b>Dark Vessel Candidate</b><br/>Confidence ${(p.confidence * 100).toFixed(0)}%<br/>${p.reason}`)
            .addTo(dark);
        }
      });
      const bounds = L.geoJSON(geojson).getBounds();
      if (bounds.isValid()) mapRef.current.fitBounds(bounds.pad(0.08));
    });
    return () => {
      mounted = false;
    };
  }, [geojson]);

  const cards = [
    ["Vessels", metric(metrics, "total_vessels"), Ship],
    ["AIS Pings", metric(metrics, "total_ais_positions"), Radar],
    ["SAR Detections", metric(metrics, "total_sar_detections"), Radar],
    ["Anomaly Alerts", metric(metrics, "total_anomaly_alerts"), TriangleAlert],
    ["Dark Candidates", metric(metrics, "total_dark_alerts"), TriangleAlert],
    ["Precision", metric(metrics, "precision"), Radar],
    ["Recall", metric(metrics, "recall"), Radar],
    ["F1", metric(metrics, "f1"), Radar]
  ];

  return (
    <main className="shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">SeaWatch Command Dashboard</p>
          <h1>AIS + Simulated SAR Fusion for Dark-Vessel Detection</h1>
        </div>
        <div className="actions">
          <button onClick={rerun} disabled={busy} title="Re-run Simulation">
            <RefreshCw size={18} className={busy ? "spin" : ""} />
            <span>Re-run Simulation</span>
          </button>
          <button onClick={downloadCsv} disabled={!run?.id} title="Download Alerts CSV">
            <Download size={18} />
            <span>Download Alerts CSV</span>
          </button>
        </div>
      </header>

      <section className="metrics">
        {cards.map(([label, value, Icon]) => (
          <div className="metric" key={label}>
            <Icon size={18} />
            <span>{label}</span>
            <strong>{fmt(value)}</strong>
          </div>
        ))}
      </section>

      <section className="workspace">
        <div className="mapwrap">
          <div id="map" />
          <div className="status">{status}</div>
        </div>
        <aside>
          <div className="aside-head">
            <h2>Alert Feed</h2>
            <span>{alerts.length} active</span>
          </div>
          <div className="feed">
            {alerts.map((feature) => (
              <article key={`${feature.properties.kind}-${feature.properties.id}`} className={feature.properties.kind === "dark_vessel_alert" ? "alert dark" : "alert"}>
                <div>
                  <strong>{feature.properties.kind === "dark_vessel_alert" ? "Dark Vessel Candidate" : feature.properties.alert_type}</strong>
                  <span>{new Date(feature.properties.timestamp).toISOString().slice(0, 16).replace("T", " ")}Z</span>
                </div>
                <p>{feature.properties.reason ?? feature.properties.explanation}</p>
              </article>
            ))}
          </div>
        </aside>
      </section>
    </main>
  );
}
