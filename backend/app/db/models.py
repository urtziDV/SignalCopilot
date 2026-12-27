from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    customer: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    machine_code: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    connections: Mapped[list["PLCConnection"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", lazy="selectin"
    )
    signals: Mapped[list["Signal"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", lazy="selectin"
    )
    events: Mapped[list["CheckEvent"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", lazy="selectin"
    )


class PLCConnection(Base):
    __tablename__ = "plc_connections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), default="PLC Principal", nullable=False)
    driver_type: Mapped[str] = mapped_column(String(32), default="mock", nullable=False)  # mock|opcua|siemens_s7|omron_cip
    vendor: Mapped[str] = mapped_column(String(32), default="siemens", nullable=False)  # siemens|omron
    host: Mapped[str] = mapped_column(String(255), default="192.168.0.1", nullable=False)
    port: Mapped[int] = mapped_column(Integer, default=102, nullable=False)
    rack: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    slot: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    endpoint_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    username: Mapped[str] = mapped_column(String(150), default="", nullable=False)
    password: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    config_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)

    project: Mapped["Project"] = relationship(back_populates="connections")


class Signal(Base):
    __tablename__ = "signals"
    __table_args__ = (UniqueConstraint("project_id", "tag", name="uq_signal_project_tag"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    tag: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    address: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    io_type: Mapped[str] = mapped_column(String(8), nullable=False, index=True)  # DI|DO|AI|AO
    data_type: Mapped[str] = mapped_column(String(16), default="BOOL", nullable=False)  # BOOL|INT|WORD|REAL
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    cabinet: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    module: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    channel: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    wire_number: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    plc_ref: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    normal_state: Mapped[str] = mapped_column(String(8), default="NO", nullable=False)  # NO|NC
    is_safety: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # F-DI / F-DO Safety
    plc_vendor: Mapped[str] = mapped_column(String(32), default="siemens", nullable=False)  # siemens|omron

    # Fieldbus metadata (Hardwired / AS-Interface / IO-Link / ConveyLinx)
    bus_type: Mapped[str] = mapped_column(String(24), default="HARDWIRED", nullable=False)  # HARDWIRED|ASI|IOLINK|CONVEYLINX
    bus_master: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    bus_node_address: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    bus_port_bit: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    device_model: Mapped[str] = mapped_column(String(160), default="", nullable=False)

    raw_min: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    raw_max: Mapped[float] = mapped_column(Float, default=27648.0, nullable=False)
    eng_min: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    eng_max: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
    eng_unit: Mapped[str] = mapped_column(String(32), default="%", nullable=False)
    wire_break_ma: Mapped[float] = mapped_column(Float, default=3.6, nullable=False)

    check_status: Mapped[str] = mapped_column(String(16), default="PENDING", nullable=False, index=True)  # PENDING|OK|NOK|CROSSED
    crossed_with_tag: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    photo_path: Mapped[str | None] = mapped_column(String(500), nullable=True)

    measured_0: Mapped[float | None] = mapped_column(Float, nullable=True)
    measured_50: Mapped[float | None] = mapped_column(Float, nullable=True)
    measured_100: Mapped[float | None] = mapped_column(Float, nullable=True)
    linearity_max_error_pct: Mapped[float | None] = mapped_column(Float, nullable=True)

    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    checked_by: Mapped[str] = mapped_column(String(120), default="", nullable=False)

    project: Mapped["Project"] = relationship(back_populates="signals")
    events: Mapped[list["CheckEvent"]] = relationship(back_populates="signal")


class CheckEvent(Base):
    __tablename__ = "check_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    signal_id: Mapped[int | None] = mapped_column(ForeignKey("signals.id", ondelete="SET NULL"), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # CHECK_OK|CHECK_NOK|CROSS_WIRE|DO_PULSE|DO_STOP_ALL|LINEARITY_CAPTURE|NOTE
    message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    details_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    photo_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    project: Mapped["Project"] = relationship(back_populates="events")
    signal: Mapped["Signal | None"] = relationship(back_populates="events")


class Actuator(Base):
    __tablename__ = "actuators"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    plc_ref: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    actuator_type: Mapped[str] = mapped_column(String(32), default="cylinder_single", nullable=False)
    # cylinder_single | cylinder_double
    do_extend_id: Mapped[int] = mapped_column(ForeignKey("signals.id", ondelete="CASCADE"), nullable=False)
    do_retract_id: Mapped[int | None] = mapped_column(ForeignKey("signals.id", ondelete="SET NULL"), nullable=True)
    di_retracted_id: Mapped[int | None] = mapped_column(ForeignKey("signals.id", ondelete="SET NULL"), nullable=True)
    di_extended_id: Mapped[int | None] = mapped_column(ForeignKey("signals.id", ondelete="SET NULL"), nullable=True)
    timeout_sec: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    last_extend_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_retract_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_result: Mapped[str] = mapped_column(String(32), default="UNTESTED", nullable=False)
    last_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class InterlockTree(Base):
    __tablename__ = "interlock_trees"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tree_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)


class AuditRun(Base):
    __tablename__ = "audit_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)  # tia_xml|sysmac_xml|eplan_compare
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    summary_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    findings_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ElementAsset(Base):
    """Element inventory and PEM test progress imported from the RESUMEN sheets."""

    __tablename__ = "element_assets"
    __table_args__ = (
        UniqueConstraint("project_id", "source_sheet", "element_group", "number", name="uq_element_asset"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    element_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # ZONA|ROBOT|MOT|EV|PUERTA|PTO|PRODUCTO|PALLET
    element_group: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    number: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    hmi_tag: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    zone: Mapped[str] = mapped_column(String(32), default="", nullable=False, index=True)
    program_ref: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    source_sheet: Mapped[str] = mapped_column(String(100), nullable=False)
    test_io: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    test_prog: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    test_hmi: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class DriveAsset(Base):
    __tablename__ = "drive_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    tag: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    plc_ref: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    drive_category: Mapped[str] = mapped_column(String(16), default="vfd", nullable=False)  # servo | vfd
    vendor: Mapped[str] = mapped_column(String(32), default="siemens", nullable=False)  # siemens | omron | lenze
    model: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    reference: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    ip_address: Mapped[str] = mapped_column(String(64), default="", nullable=False)

    # Motor & load sizing parameters
    motor_power_kw: Mapped[float] = mapped_column(Float, default=0.75, nullable=False)
    rated_torque_nm: Mapped[float] = mapped_column(Float, default=2.4, nullable=False)
    peak_torque_nm: Mapped[float] = mapped_column(Float, default=7.2, nullable=False)
    rated_rpm: Mapped[float] = mapped_column(Float, default=3000.0, nullable=False)
    motor_inertia_kgcm2: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    load_inertia_kgcm2: Mapped[float] = mapped_column(Float, default=1.5, nullable=False)
    gear_ratio: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    load_torque_nm: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    accel_time_sec: Mapped[float] = mapped_column(Float, default=0.3, nullable=False)
    vertical_axis: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    commissioning_status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False)
    # PENDING | WIRING_OK | TUNED | FAULT
    rated_current_a: Mapped[float | None] = mapped_column(Float, nullable=True)
    measured_current_a: Mapped[float | None] = mapped_column(Float, nullable=True)
    rotation_status: Mapped[str] = mapped_column(String(16), default="PENDING", nullable=False)
    # PENDING | OK | INVERTED
    brake_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    thermal_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    motor_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    checklist_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class DriveFaultIntervention(Base):
    """Diagnosis/intervention log linked to a project drive and fault library entry."""

    __tablename__ = "drive_fault_interventions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    drive_id: Mapped[int | None] = mapped_column(
        ForeignKey("drive_assets.id", ondelete="SET NULL"), nullable=True, index=True
    )
    fault_id: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    fault_code: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    fault_title: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    fault_vendor: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    fault_family: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    fault_category: Mapped[str] = mapped_column(String(16), default="", nullable=False)
    fault_event_type: Mapped[str] = mapped_column(String(16), default="", nullable=False)
    source_title: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    source_url: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    source_version: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    checks_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    resolution: Mapped[str] = mapped_column(Text, default="", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    technician: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    resolved: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SchematicDocument(Base):
    __tablename__ = "schematic_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    bookmark_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    bookmarks_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class NetworkDevice(Base):
    __tablename__ = "network_devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    tag: Mapped[str] = mapped_column(String(120), default="", nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    category: Mapped[str] = mapped_column(String(32), default="other", nullable=False)
    # plc|servo|vfd|gateway|iolink_master|io_module|conveylinx|hmi|switch|robot|other
    vendor: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    model: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    tcp_port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    # manual|resumen|plc_conn|drive|signal
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    last_status: Mapped[str] = mapped_column(String(16), default="UNKNOWN", nullable=False)
    # UNKNOWN|ONLINE|DEGRADED|OFFLINE
    last_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_ping_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_tcp_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class WatchItem(Base):
    __tablename__ = "watch_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    signal_id: Mapped[int | None] = mapped_column(ForeignKey("signals.id", ondelete="SET NULL"), nullable=True, index=True)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    address: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    data_type: Mapped[str] = mapped_column(String(16), default="BOOL", nullable=False)
    plc_ref: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ChecklistItem(Base):
    __tablename__ = "checklist_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    section: Mapped[str] = mapped_column(String(100), default="General", nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="PENDING", nullable=False)  # PENDING|OK|NOK|NA
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    checked_by: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class ChatteringAlert(Base):
    __tablename__ = "chattering_alerts"
    __table_args__ = (UniqueConstraint("project_id", "signal_id", name="uq_chattering_alert_signal"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    signal_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    tag: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    first_detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    peak_toggles: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    peak_hz: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="WARNING", nullable=False)


class RobotAsset(Base):
    __tablename__ = "robot_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    tag: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    brand: Mapped[str] = mapped_column(String(32), default="generic", nullable=False)  # abb|kuka|fanuc|kawasaki|generic
    model: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    controller: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    protocol: Mapped[str] = mapped_column(String(32), default="opcua", nullable=False)
    # opcua|omron_cip|rockwell_logix|mock
    host: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    port: Mapped[int] = mapped_column(Integer, default=4840, nullable=False)
    endpoint_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    username: Mapped[str] = mapped_column(String(150), default="", nullable=False)
    password: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    plc_ref: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # JSON list: [{name, role, io_direction, address, data_type, description}]
    variables_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class HardwareModuleDesignation(Base):
    __tablename__ = "hardware_module_designations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    module_key: Mapped[str] = mapped_column(String(255), nullable=False)
    designation: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    __table_args__ = (UniqueConstraint("project_id", "module_key", name="uq_hw_module_designation"),)


class LayoutPosition(Base):
    __tablename__ = "layout_positions"
    __table_args__ = (UniqueConstraint("project_id", "node_key", name="uq_layout_position"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    node_key: Mapped[str] = mapped_column(String(80), nullable=False)
    x: Mapped[float] = mapped_column(Float, default=500.0, nullable=False)
    y: Mapped[float] = mapped_column(Float, default=500.0, nullable=False)
    z: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    doc_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(24), default="manual", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class TopologySnapshot(Base):
    __tablename__ = "topology_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    is_baseline: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    data_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
