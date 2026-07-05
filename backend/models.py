from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from .db import Base


class SimulationRun(Base):
    __tablename__ = "simulation_runs"
    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, index=True, nullable=False)
    seed = Column(Integer, nullable=False)
    vessel_count = Column(Integer, nullable=False)
    dark_vessel_count = Column(Integer, nullable=False)
    sar_detection_count = Column(Integer, nullable=False)
    notes = Column(Text, nullable=True)


class Vessel(Base):
    __tablename__ = "vessels"
    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, ForeignKey("simulation_runs.id"), index=True, nullable=False)
    mmsi = Column(String, index=True, nullable=False)
    name = Column(String, nullable=False)
    vessel_type = Column(String, nullable=False)
    flag = Column(String, nullable=False)
    length_m = Column(Float, nullable=False)
    is_truth_dark_actor = Column(Boolean, default=False, nullable=False)
    positions = relationship("AISPosition", back_populates="vessel")


class AISPosition(Base):
    __tablename__ = "ais_positions"
    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, ForeignKey("simulation_runs.id"), index=True, nullable=False)
    vessel_id = Column(Integer, ForeignKey("vessels.id"), nullable=True)
    mmsi = Column(String, index=True, nullable=False)
    timestamp = Column(DateTime, index=True, nullable=False)
    lat = Column(Float, nullable=False)
    lon = Column(Float, nullable=False)
    sog = Column(Float, nullable=False)
    cog = Column(Float, nullable=False)
    source = Column(String, default="synthetic_ais", nullable=False)
    is_synthetic_gap_marker = Column(Boolean, default=False, nullable=False)
    vessel = relationship("Vessel", back_populates="positions")


class SARDetection(Base):
    __tablename__ = "sar_detections"
    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, ForeignKey("simulation_runs.id"), index=True, nullable=False)
    timestamp = Column(DateTime, index=True, nullable=False)
    lat = Column(Float, nullable=False)
    lon = Column(Float, nullable=False)
    confidence = Column(Float, nullable=False)
    estimated_length_m = Column(Float, nullable=True)
    detection_type = Column(String, default="synthetic_sar", nullable=False)
    matched_truth_mmsi = Column(String, nullable=True)
    is_false_positive = Column(Boolean, default=False, nullable=False)


class RestrictedZone(Base):
    __tablename__ = "restricted_zones"
    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, ForeignKey("simulation_runs.id"), index=True, nullable=False)
    name = Column(String, nullable=False)
    min_lat = Column(Float, nullable=False)
    max_lat = Column(Float, nullable=False)
    min_lon = Column(Float, nullable=False)
    max_lon = Column(Float, nullable=False)
    zone_type = Column(String, nullable=False)


class AnomalyAlert(Base):
    __tablename__ = "anomaly_alerts"
    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, ForeignKey("simulation_runs.id"), index=True, nullable=False)
    mmsi = Column(String, index=True, nullable=False)
    alert_type = Column(String, index=True, nullable=False)
    severity = Column(String, nullable=False)
    confidence = Column(Float, nullable=False)
    timestamp = Column(DateTime, index=True, nullable=False)
    lat = Column(Float, nullable=False)
    lon = Column(Float, nullable=False)
    explanation = Column(Text, nullable=False)
    evidence_json = Column(Text, nullable=False)


class DarkVesselAlert(Base):
    __tablename__ = "dark_vessel_alerts"
    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, ForeignKey("simulation_runs.id"), index=True, nullable=False)
    sar_detection_id = Column(Integer, ForeignKey("sar_detections.id"), index=True, nullable=False)
    predicted_mmsi = Column(String, nullable=True)
    timestamp = Column(DateTime, index=True, nullable=False)
    lat = Column(Float, nullable=False)
    lon = Column(Float, nullable=False)
    confidence = Column(Float, nullable=False)
    reason = Column(Text, nullable=False)
    nearest_ais_distance_km = Column(Float, nullable=True)
    nearest_ais_mmsi = Column(String, nullable=True)
    evidence_json = Column(Text, nullable=False)
