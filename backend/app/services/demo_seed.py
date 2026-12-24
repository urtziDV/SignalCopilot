import copy
import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Actuator,
    CheckEvent,
    DriveAsset,
    ElementAsset,
    InterlockTree,
    NetworkDevice,
    PLCConnection,
    Project,
    RobotAsset,
    Signal,
    TopologySnapshot,
)
from app.drivers.mock_driver import MockPLCDriver
from app.drivers.registry import registry
from app.services.network_topology import scan_network_topology


DEMO_PROJECT_NAME = "Línea Empaquetado P01 (Demo)"


DEMO_SIGNALS: list[dict] = [
    # --- Digital Inputs (10) ---
    {
        "tag": "DI_EStop_Cab01",
        "address": "%I0.0",
        "io_type": "DI",
        "data_type": "BOOL",
        "description": "Seta de emergencia armario principal +A1 (NC)",
        "cabinet": "+A1",
        "module": "DI16x24VDC_01",
        "channel": "CH0",
        "wire_number": "101",
        "normal_state": "NC",
        "is_safety": True,
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
    },
    {
        "tag": "DI_SafetyRelay_OK",
        "address": "%I0.1",
        "io_type": "DI",
        "data_type": "BOOL",
        "description": "Confirmación relé de seguridad puertas (NC)",
        "cabinet": "+A1",
        "module": "DI16x24VDC_01",
        "channel": "CH1",
        "wire_number": "102",
        "normal_state": "NC",
        "is_safety": True,
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
    },
    {
        "tag": "DI_Thermal_Conv01",
        "address": "%I0.2",
        "io_type": "DI",
        "data_type": "BOOL",
        "description": "Guardamotor cinta entrada sano (NC)",
        "cabinet": "+A1",
        "module": "DI16x24VDC_01",
        "channel": "CH2",
        "wire_number": "103",
        "normal_state": "NC",
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
    },
    {
        "tag": "DI_AirPressure_OK",
        "address": "%I0.3",
        "io_type": "DI",
        "data_type": "BOOL",
        "description": "Presostato aire general > 5.5 bar (NC)",
        "cabinet": "+A1",
        "module": "DI16x24VDC_01",
        "channel": "CH3",
        "wire_number": "104",
        "normal_state": "NC",
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
    },
    {
        "tag": "DI_Btn_Start",
        "address": "%I0.4",
        "io_type": "DI",
        "data_type": "BOOL",
        "description": "Pulsador marcha en pupitre operador",
        "cabinet": "+P1",
        "module": "DI16x24VDC_01",
        "channel": "CH4",
        "wire_number": "105",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
    },
    {
        "tag": "DI_Btn_Reset",
        "address": "%I0.5",
        "io_type": "DI",
        "data_type": "BOOL",
        "description": "Pulsador rearme alarmas pupitre",
        "cabinet": "+P1",
        "module": "DI16x24VDC_01",
        "channel": "CH5",
        "wire_number": "106",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
    },
    {
        "tag": "DI_Photo_BoxIn",
        "address": "%I0.6",
        "io_type": "DI",
        "data_type": "BOOL",
        "description": "Fotocélula presencia caja entrada estación",
        "cabinet": "+M1",
        "module": "ASi-M1_Slv3A",
        "channel": "IN0",
        "wire_number": "ASi-3A",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "ASI",
        "bus_master": "ASi-M1 (BWU3164)",
        "bus_node_address": "3A",
        "bus_port_bit": "IN0",
        "device_model": "IFM AC2410 (4DI/4DO)",
    },
    {
        "tag": "DI_Photo_BoxOut",
        "address": "%I0.7",
        "io_type": "DI",
        "data_type": "BOOL",
        "description": "Fotocélula salida caja empaquetadora",
        "cabinet": "+M1",
        "module": "ASi-M1_Slv3A",
        "channel": "IN1",
        "wire_number": "ASi-3A",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "ASI",
        "bus_master": "ASi-M1 (BWU3164)",
        "bus_node_address": "3A",
        "bus_port_bit": "IN1",
        "device_model": "IFM AC2410 (4DI/4DO)",
    },
    {
        "tag": "DI_Cyl01_Retracted",
        "address": "%I1.0",
        "io_type": "DI",
        "data_type": "BOOL",
        "description": "Final de carrera cilindro empujador 01 retraído",
        "cabinet": "+M1",
        "module": "ASi-M1_Slv4A",
        "channel": "IN0",
        "wire_number": "ASi-4A",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "ASI",
        "bus_master": "ASi-M1 (BWU3164)",
        "bus_node_address": "4A",
        "bus_port_bit": "IN0",
        "device_model": "Bihl+Wiedemann BWU2546",
    },
    {
        "tag": "DI_Cyl01_Extended",
        "address": "%I1.1",
        "io_type": "DI",
        "data_type": "BOOL",
        "description": "Final de carrera cilindro empujador 01 avanzado",
        "cabinet": "+M1",
        "module": "ASi-M1_Slv4A",
        "channel": "IN1",
        "wire_number": "ASi-4A",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "ASI",
        "bus_master": "ASi-M1 (BWU3164)",
        "bus_node_address": "4A",
        "bus_port_bit": "IN1",
        "device_model": "Bihl+Wiedemann BWU2546",
    },
    # --- Digital Outputs (6) ---
    {
        "tag": "DO_Conv01_Run",
        "address": "%Q0.0",
        "io_type": "DO",
        "data_type": "BOOL",
        "description": "Contactor marcha cinta entrada 01",
        "cabinet": "+A1",
        "module": "DQ16x24VDC_01",
        "channel": "CH0",
        "wire_number": "201",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
    },
    {
        "tag": "DO_Cyl01_Extend",
        "address": "%Q0.1",
        "io_type": "DO",
        "data_type": "BOOL",
        "description": "Electroválvula avance cilindro empujador 01",
        "cabinet": "+M1",
        "module": "ASi-M1_Slv4A",
        "channel": "OUT0",
        "wire_number": "ASi-4A",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "ASI",
        "bus_master": "ASi-M1 (BWU3164)",
        "bus_node_address": "4A",
        "bus_port_bit": "OUT0",
        "device_model": "Bihl+Wiedemann BWU2546",
    },
    {
        "tag": "DO_Stopper_Open",
        "address": "%Q0.2",
        "io_type": "DO",
        "data_type": "BOOL",
        "description": "Electroválvula tope neumático cajas",
        "cabinet": "+M1",
        "module": "ASi-M1_Slv4B",
        "channel": "OUT0",
        "wire_number": "ASi-4B",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "ASI",
        "bus_master": "ASi-M1 (BWU3164)",
        "bus_node_address": "4B",
        "bus_port_bit": "OUT0",
        "device_model": "IFM AC2411 (4DO)",
    },
    {
        "tag": "DO_Beacon_Green",
        "address": "%Q0.3",
        "io_type": "DO",
        "data_type": "BOOL",
        "description": "Baliza verde - Máquina en marcha (SmartLight IO-Link)",
        "cabinet": "+P1",
        "module": "IOL-M1_P3",
        "channel": "P3",
        "wire_number": "IOL-P3",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "IOLINK",
        "bus_master": "IOL-M1 (NX-ILM400)",
        "bus_node_address": "P3",
        "bus_port_bit": "PDOut.Bit0",
        "device_model": "Balluff BNI007T SmartLight",
    },
    {
        "tag": "DO_Beacon_Red",
        "address": "%Q0.4",
        "io_type": "DO",
        "data_type": "BOOL",
        "description": "Baliza roja - Alarma / Emergencia (SmartLight IO-Link)",
        "cabinet": "+P1",
        "module": "IOL-M1_P3",
        "channel": "P3",
        "wire_number": "IOL-P3",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "IOLINK",
        "bus_master": "IOL-M1 (NX-ILM400)",
        "bus_node_address": "P3",
        "bus_port_bit": "PDOut.Bit1",
        "device_model": "Balluff BNI007T SmartLight",
    },
    {
        "tag": "DO_Buzzer",
        "address": "%Q0.5",
        "io_type": "DO",
        "data_type": "BOOL",
        "description": "Aviso acústico pre-arranque",
        "cabinet": "+P1",
        "module": "DQ16x24VDC_01",
        "channel": "CH5",
        "wire_number": "206",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
    },
    # --- Analog Inputs (5: 3 Siemens + 2 Omron) ---
    {
        "tag": "AI_PT_MainAir",
        "address": "%IW64",
        "io_type": "AI",
        "data_type": "INT",
        "description": "Transmisor presión aire principal (IO-Link / 0-27648)",
        "cabinet": "+A1",
        "module": "IOL-M1_P1",
        "channel": "P1",
        "wire_number": "IOL-P1",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "IOLINK",
        "bus_master": "IOL-M1 (NX-ILM400)",
        "bus_node_address": "P1",
        "bus_port_bit": "PDIn[0..1]",
        "device_model": "IFM PN2094 (Presión)",
        "raw_min": 0.0,
        "raw_max": 27648.0,
        "eng_min": 0.0,
        "eng_max": 10.0,
        "eng_unit": "bar",
    },
    {
        "tag": "AI_TT_Sealer",
        "address": "%IW66",
        "io_type": "AI",
        "data_type": "INT",
        "description": "Temperatura mordaza sellado (Siemens 0-27648)",
        "cabinet": "+A1",
        "module": "AI4xU_I_01",
        "channel": "CH1",
        "wire_number": "302",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
        "raw_min": 0.0,
        "raw_max": 27648.0,
        "eng_min": 0.0,
        "eng_max": 250.0,
        "eng_unit": "°C",
    },
    {
        "tag": "AI_LT_GlueTank",
        "address": "%IW68",
        "io_type": "AI",
        "data_type": "INT",
        "description": "Nivel depósito cola caliente (IO-Link)",
        "cabinet": "+A1",
        "module": "IOL-M1_P2",
        "channel": "P2",
        "wire_number": "IOL-P2",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "IOLINK",
        "bus_master": "IOL-M1 (NX-ILM400)",
        "bus_node_address": "P2",
        "bus_port_bit": "PDIn[0..1]",
        "device_model": "IFM LR7000 (Nivel)",
        "raw_min": 0.0,
        "raw_max": 27648.0,
        "eng_min": 0.0,
        "eng_max": 100.0,
        "eng_unit": "%",
    },
    {
        "tag": "AI_FT_Cooling",
        "address": "NX_AI_Ch01",
        "io_type": "AI",
        "data_type": "INT",
        "description": "Caudalímetro agua refrigeración (Omron IO-Link 0-8000)",
        "cabinet": "+A2",
        "module": "IOL-M1_P4",
        "channel": "P4",
        "wire_number": "IOL-P4",
        "normal_state": "NO",
        "plc_vendor": "omron",
        "bus_type": "IOLINK",
        "bus_master": "IOL-M1 (NX-ILM400)",
        "bus_node_address": "P4",
        "bus_port_bit": "PDIn[0..1]",
        "device_model": "IFM SM6000 (Caudal)",
        "raw_min": 0.0,
        "raw_max": 8000.0,
        "eng_min": 0.0,
        "eng_max": 50.0,
        "eng_unit": "L/min",
    },
    {
        "tag": "AI_WT_Checkweigh",
        "address": "NX_AI_Ch02",
        "io_type": "AI",
        "data_type": "INT",
        "description": "Célula de pesaje dinámico (Omron 0-8000)",
        "cabinet": "+A2",
        "module": "NX-AD4204",
        "channel": "CH1",
        "wire_number": "305",
        "normal_state": "NO",
        "plc_vendor": "omron",
        "bus_type": "HARDWIRED",
        "raw_min": 0.0,
        "raw_max": 8000.0,
        "eng_min": 0.0,
        "eng_max": 25.0,
        "eng_unit": "kg",
    },
    # --- Analog Outputs (3) ---
    {
        "tag": "AO_VFD_Conv01_Ref",
        "address": "%QW64",
        "io_type": "AO",
        "data_type": "INT",
        "description": "Consigna velocidad variador cinta 01 (Siemens)",
        "cabinet": "+A1",
        "module": "AQ2xU_I_01",
        "channel": "CH0",
        "wire_number": "401",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
        "raw_min": 0.0,
        "raw_max": 27648.0,
        "eng_min": 0.0,
        "eng_max": 50.0,
        "eng_unit": "Hz",
    },
    {
        "tag": "AO_PropValve_Air",
        "address": "%QW66",
        "io_type": "AO",
        "data_type": "INT",
        "description": "Válvula proporcional presión sellado (Siemens)",
        "cabinet": "+A1",
        "module": "AQ2xU_I_01",
        "channel": "CH1",
        "wire_number": "402",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
        "raw_min": 0.0,
        "raw_max": 27648.0,
        "eng_min": 0.0,
        "eng_max": 8.0,
        "eng_unit": "bar",
    },
    {
        "tag": "AO_Heater_PID",
        "address": "NX_AO_Ch01",
        "io_type": "AO",
        "data_type": "INT",
        "description": "Salida control PID resistencia sellado (Omron)",
        "cabinet": "+A2",
        "module": "NX-DA2605",
        "channel": "CH0",
        "wire_number": "403",
        "normal_state": "NO",
        "plc_vendor": "omron",
        "bus_type": "HARDWIRED",
        "raw_min": 0.0,
        "raw_max": 8000.0,
        "eng_min": 0.0,
        "eng_max": 100.0,
        "eng_unit": "%",
    },
    # --- Robot handshake (PLC <-> robot) ---
    {
        "tag": "DO_Robot_Enable",
        "address": "%Q2.0",
        "io_type": "DO",
        "data_type": "BOOL",
        "description": "Robot handshake: habilitación PLC -> robot",
        "cabinet": "+A1",
        "module": "DQ16x24VDC_02",
        "channel": "CH0",
        "wire_number": "251",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
    },
    {
        "tag": "DI_Robot_Ready",
        "address": "%I2.0",
        "io_type": "DI",
        "data_type": "BOOL",
        "description": "Robot handshake: robot listo -> PLC",
        "cabinet": "+A1",
        "module": "DI16x24VDC_02",
        "channel": "CH0",
        "wire_number": "151",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
    },
    {
        "tag": "DO_Robot_Start",
        "address": "%Q2.1",
        "io_type": "DO",
        "data_type": "BOOL",
        "description": "Robot handshake: marcha ciclo PLC -> robot",
        "cabinet": "+A1",
        "module": "DQ16x24VDC_02",
        "channel": "CH1",
        "wire_number": "252",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
    },
    {
        "tag": "DI_Robot_CycleDone",
        "address": "%I2.1",
        "io_type": "DI",
        "data_type": "BOOL",
        "description": "Robot handshake: ciclo completado robot -> PLC",
        "cabinet": "+A1",
        "module": "DI16x24VDC_02",
        "channel": "CH1",
        "wire_number": "152",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
    },
    {
        "tag": "DO_Robot_Reset",
        "address": "%Q2.2",
        "io_type": "DO",
        "data_type": "BOOL",
        "description": "Robot handshake: reset PLC -> robot",
        "cabinet": "+A1",
        "module": "DQ16x24VDC_02",
        "channel": "CH2",
        "wire_number": "253",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
    },
    {
        "tag": "DI_Robot_Error",
        "address": "%I2.2",
        "io_type": "DI",
        "data_type": "BOOL",
        "description": "Robot handshake: error robot -> PLC",
        "cabinet": "+A1",
        "module": "DI16x24VDC_02",
        "channel": "CH2",
        "wire_number": "153",
        "normal_state": "NO",
        "plc_vendor": "siemens",
        "bus_type": "HARDWIRED",
    },
]


async def seed_demo_project(db: AsyncSession, force_new: bool = False) -> Project:
    if not force_new:
        existing_res = await db.execute(select(Project).where(Project.name == DEMO_PROJECT_NAME))
        existing = existing_res.scalars().first()
        if existing is not None:
            await _ensure_demo_signals(existing.id, db)
            await _ensure_demo_diagnostics(existing.id, db)
            await _ensure_demo_drives(existing.id, db)
            await _ensure_demo_network_devices(existing.id, db)
            await _ensure_demo_robots(existing.id, db)
            await _ensure_demo_topology(existing.id, db)
            await _ensure_demo_elements(existing.id, db)
            rt = await registry.ensure_runtime(existing.id, db)
            await _configure_demo_cylinder(existing.id, db, rt.driver)
            return existing

    project = Project(
        name=DEMO_PROJECT_NAME if not force_new else f"{DEMO_PROJECT_NAME} #{int(await _count_projects(db)) + 1}",
        description="Proyecto demo con E/S cableadas, red AS-Interface (ASi), IO-Link, cilindro, analógicas Siemens/Omron, robots, topología de red y handshake PLC-robot.",
        customer="Planta Demo Industrial",
        machine_code="EMB-P01",
    )
    db.add(project)
    await db.flush()

    conn = PLCConnection(
        project_id=project.id,
        name="Simulador MockPLC (S7-1500 / NX / ASi / IO-Link)",
        driver_type="mock",
        vendor="siemens",
        host="127.0.0.1",
        port=102,
        rack=0,
        slot=1,
        endpoint_url="",
        is_active=True,
    )
    db.add(conn)

    for sig_data in DEMO_SIGNALS:
        db.add(Signal(project_id=project.id, **sig_data))

    db.add(
        CheckEvent(
            project_id=project.id,
            signal_id=None,
            event_type="NOTE",
            message="Proyecto Demo cargado con 30 señales (cableado, ASi, IO-Link y handshake robot), cilindro, árbol de enclavamientos, robots y topología de ejemplo.",
        )
    )
    await db.commit()
    await db.refresh(project)

    await _ensure_demo_diagnostics(project.id, db)
    await _ensure_demo_drives(project.id, db)
    await _ensure_demo_network_devices(project.id, db)
    await _ensure_demo_robots(project.id, db)
    await _ensure_demo_topology(project.id, db)
    await _ensure_demo_elements(project.id, db)
    rt = await registry.ensure_runtime(project.id, db)
    await _configure_demo_cylinder(project.id, db, rt.driver)
    return project


async def _ensure_demo_signals(project_id: int, db: AsyncSession) -> None:
    """Backfill new demo signals when an older demo project is loaded again."""
    res = await db.execute(select(Signal).where(Signal.project_id == project_id))
    existing_tags = {s.tag for s in res.scalars().all()}
    added = False
    for sig_data in DEMO_SIGNALS:
        if sig_data["tag"] not in existing_tags:
            db.add(Signal(project_id=project_id, **sig_data))
            added = True
    if added:
        await db.commit()


async def _ensure_demo_diagnostics(project_id: int, db: AsyncSession) -> None:
    sig_res = await db.execute(select(Signal).where(Signal.project_id == project_id))
    sigs = list(sig_res.scalars().all())
    by_tag = {s.tag: s.id for s in sigs}

    # Backfill ASi / IO-Link metadata for demo projects created in Phase 1.
    demo_meta = {d["tag"]: d for d in DEMO_SIGNALS}
    for s in sigs:
        meta = demo_meta.get(s.tag)
        if meta and s.bus_type == "HARDWIRED" and meta.get("bus_type") in ("ASI", "IOLINK"):
            s.bus_type = meta["bus_type"]
            s.bus_master = meta.get("bus_master", "")
            s.bus_node_address = meta.get("bus_node_address", "")
            s.bus_port_bit = meta.get("bus_port_bit", "")
            s.device_model = meta.get("device_model", "")
            s.module = meta.get("module", s.module)
            s.channel = meta.get("channel", s.channel)
            s.wire_number = meta.get("wire_number", s.wire_number)

    act_res = await db.execute(select(Actuator).where(Actuator.project_id == project_id))
    if act_res.scalars().first() is None:
        do_ext = by_tag.get("DO_Cyl01_Extend")
        di_ret = by_tag.get("DI_Cyl01_Retracted")
        di_ext = by_tag.get("DI_Cyl01_Extended")
        if do_ext and di_ret and di_ext:
            db.add(
                Actuator(
                    project_id=project_id,
                    name="Cilindro Empujador 01 (ASi 4A)",
                    actuator_type="cylinder_single",
                    do_extend_id=do_ext,
                    di_retracted_id=di_ret,
                    di_extended_id=di_ext,
                    timeout_sec=4.0,
                )
            )

    it_res = await db.execute(select(InterlockTree).where(InterlockTree.project_id == project_id))
    if it_res.scalars().first() is None:
        estop = by_tag.get("DI_EStop_Cab01")
        safety = by_tag.get("DI_SafetyRelay_OK")
        thermal = by_tag.get("DI_Thermal_Conv01")
        air = by_tag.get("DI_AirPressure_OK")
        cyl_ret = by_tag.get("DI_Cyl01_Retracted")
        if all(x is not None for x in (estop, safety, thermal, air, cyl_ret)):
            tree = {
                "id": "root",
                "label": "Condiciones de Marcha Línea P01",
                "op": "AND",
                "children": [
                    {
                        "id": "safety-chain",
                        "label": "Cadena de Seguridad (NC)",
                        "op": "AND",
                        "children": [
                            {"id": "n-estop", "label": "Seta de emergencia armada", "signal_id": estop, "expected_value": True},
                            {"id": "n-relay", "label": "Relé de seguridad OK", "signal_id": safety, "expected_value": True},
                            {"id": "n-therm", "label": "Térmico cinta sano", "signal_id": thermal, "expected_value": True},
                        ],
                    },
                    {
                        "id": "utilities",
                        "label": "Energía y Neumática",
                        "op": "AND",
                        "children": [
                            {"id": "n-air", "label": "Presión aire general OK", "signal_id": air, "expected_value": True},
                        ],
                    },
                    {
                        "id": "home-pos",
                        "label": "Posición Inicial (ASi)",
                        "op": "AND",
                        "children": [
                            {"id": "n-cyl", "label": "Cilindro empujador retraído", "signal_id": cyl_ret, "expected_value": True},
                        ],
                    },
                ],
            }
            db.add(
                InterlockTree(
                    project_id=project_id,
                    name="Permisivo Marcha Automático",
                    description="Comprueba seguridad NC, aire y posición inicial del cilindro ASi antes de arrancar.",
                    tree_json=json.dumps(tree),
                )
            )
    await db.commit()


async def _ensure_demo_drives(project_id: int, db: AsyncSession) -> None:
    res = await db.execute(select(DriveAsset).where(DriveAsset.project_id == project_id))
    if res.scalars().first() is not None:
        return
    demo_drives = [
        DriveAsset(
            project_id=project_id,
            tag="316M1",
            name="Servo Garra Principal",
            drive_category="servo",
            vendor="siemens",
            model="S200",
            reference="6SL5510-1BE10-4AF0",
            ip_address="10.61.0.51",
            motor_power_kw=0.75,
            rated_torque_nm=2.39,
            peak_torque_nm=7.16,
            rated_rpm=3000.0,
            motor_inertia_kgcm2=0.88,
            load_inertia_kgcm2=22.0,
            gear_ratio=5.0,
            load_torque_nm=1.5,
            accel_time_sec=0.25,
            vertical_axis=False,
            commissioning_status="PENDING",
        ),
        DriveAsset(
            project_id=project_id,
            tag="320M1",
            name="Servo Eje Z Elevador",
            drive_category="servo",
            vendor="omron",
            model="1S",
            reference="R88D-1SN08H-ECT",
            ip_address="10.61.0.55",
            motor_power_kw=0.75,
            rated_torque_nm=2.39,
            peak_torque_nm=7.16,
            rated_rpm=3000.0,
            motor_inertia_kgcm2=0.65,
            load_inertia_kgcm2=55.0,
            gear_ratio=3.0,
            load_torque_nm=4.8,
            accel_time_sec=0.2,
            vertical_axis=True,
            commissioning_status="FAULT",
            notes="Relación de inercia alta — revisar reductora y freno vertical.",
        ),
        DriveAsset(
            project_id=project_id,
            tag="181A1",
            name="Variador Cinta Entrada 181M1",
            drive_category="vfd",
            vendor="siemens",
            model="G120C",
            reference="6SL3210-1KE11-8UF2",
            ip_address="10.61.0.71",
            motor_power_kw=0.75,
            rated_torque_nm=5.0,
            peak_torque_nm=7.5,
            rated_rpm=1420.0,
            motor_inertia_kgcm2=12.0,
            load_inertia_kgcm2=180.0,
            gear_ratio=10.0,
            load_torque_nm=12.0,
            accel_time_sec=1.5,
            vertical_axis=False,
            commissioning_status="WIRING_OK",
        ),
        DriveAsset(
            project_id=project_id,
            tag="176A1",
            name="Variador Transporte L1 (Motec)",
            drive_category="vfd",
            vendor="lenze",
            model="i550",
            reference="55AE155F1AV1000MS",
            ip_address="10.61.0.72",
            motor_power_kw=0.55,
            rated_torque_nm=3.7,
            peak_torque_nm=5.5,
            rated_rpm=1410.0,
            motor_inertia_kgcm2=9.5,
            load_inertia_kgcm2=140.0,
            gear_ratio=12.0,
            load_torque_nm=10.0,
            accel_time_sec=1.2,
            vertical_axis=False,
            commissioning_status="TUNED",
        ),
    ]
    for drv in demo_drives:
        db.add(drv)
    await db.commit()


async def _ensure_demo_network_devices(project_id: int, db: AsyncSession) -> None:
    res = await db.execute(select(NetworkDevice).where(NetworkDevice.project_id == project_id))
    if res.scalars().first() is not None:
        return
    demo_devices = [
        NetworkDevice(
            project_id=project_id,
            tag="PLC01",
            name="PLC S7-1500 Principal",
            category="plc",
            vendor="Siemens",
            model="CPU 1515F-2 PN",
            ip_address="10.61.0.10",
            tcp_port=102,
            source="plc_conn",
        ),
        NetworkDevice(
            project_id=project_id,
            tag="316M1",
            name="Servo Garra Principal",
            category="servo",
            vendor="Siemens",
            model="SINAMICS S210",
            ip_address="10.61.0.51",
            source="drive",
        ),
        NetworkDevice(
            project_id=project_id,
            tag="181A1",
            name="Variador Cinta Entrada",
            category="vfd",
            vendor="Siemens",
            model="G120C PN",
            ip_address="10.61.0.71",
            source="drive",
        ),
        NetworkDevice(
            project_id=project_id,
            tag="ASI-GW1",
            name="Pasarela ASi-5 / PROFINET",
            category="gateway",
            vendor="Bihl+Wiedemann",
            model="BWU3846",
            ip_address="10.61.0.21",
            tcp_port=80,
            source="resumen",
        ),
        NetworkDevice(
            project_id=project_id,
            tag="IOL-M1",
            name="Master IO-Link 8 puertos",
            category="iolink_master",
            vendor="IFM",
            model="AL1302",
            ip_address="10.61.0.32",
            tcp_port=80,
            source="resumen",
        ),
        NetworkDevice(
            project_id=project_id,
            tag="ET200-01",
            name="Módulo E/S Remota +A2",
            category="io_module",
            vendor="Siemens",
            model="ET200SP IM 155-6 PN",
            ip_address="10.61.0.17",
            tcp_port=80,
            source="resumen",
        ),
        NetworkDevice(
            project_id=project_id,
            tag="SW01",
            name="Switch Industrial Armario +A1",
            category="switch",
            vendor="Siemens",
            model="SCALANCE XB208",
            ip_address="10.61.0.9",
            tcp_port=80,
            source="resumen",
        ),
    ]
    for dev in demo_devices:
        db.add(dev)
    await db.commit()


async def _ensure_demo_robots(project_id: int, db: AsyncSession) -> None:
    res = await db.execute(select(RobotAsset).where(RobotAsset.project_id == project_id))
    existing_robots = list(res.scalars().all())
    if existing_robots:
        # Backfill the Kawasaki default port for demos created before the port-23 default.
        kawasaki = next((r for r in existing_robots if r.tag == "ROB-KAW-01"), None)
        if kawasaki is not None and kawasaki.protocol == "ethernet_ip" and kawasaki.port == 44818:
            kawasaki.port = 23
            await db.commit()
        return
    abb_variables = [
        {"name": "Estado", "role": "state", "io_direction": "", "address": "", "data_type": "STRING", "description": "Estado del robot (demo: AUTO)"},
        {"name": "Programa", "role": "program", "io_direction": "", "address": "", "data_type": "STRING", "description": "Programa activo (demo: P100)"},
        {"name": "Error", "role": "error", "io_direction": "", "address": "", "data_type": "BOOL", "description": "Robot en error"},
        {"name": "Servo ON", "role": "servo_on", "io_direction": "", "address": "", "data_type": "BOOL", "description": "Servo habilitado"},
        {"name": "Sincronismo", "role": "sync", "io_direction": "", "address": "", "data_type": "BOOL", "description": "Robot sincronizado con PLC"},
        {"name": "Tiempo de ciclo", "role": "cycle_time", "io_direction": "", "address": "", "data_type": "REAL", "description": "Tiempo de ciclo en segundos"},
        {"name": "DO_Robot_Enable", "role": "io", "io_direction": "DO", "address": "DO[1]", "data_type": "BOOL", "description": "Habilitación PLC -> robot"},
        {"name": "DO_Robot_Start", "role": "io", "io_direction": "DO", "address": "DO[2]", "data_type": "BOOL", "description": "Marcha ciclo PLC -> robot"},
        {"name": "DO_Robot_Reset", "role": "io", "io_direction": "DO", "address": "DO[3]", "data_type": "BOOL", "description": "Reset PLC -> robot"},
        {"name": "DI_Robot_Ready", "role": "io", "io_direction": "DI", "address": "DI[4]", "data_type": "BOOL", "description": "Robot listo -> PLC"},
        {"name": "DI_Robot_CycleDone", "role": "io", "io_direction": "DI", "address": "DI[5]", "data_type": "BOOL", "description": "Ciclo completado robot -> PLC"},
        {"name": "DI_Robot_Error", "role": "io", "io_direction": "DI", "address": "DI[6]", "data_type": "BOOL", "description": "Error robot -> PLC"},
    ]
    kawasaki_variables = [
        {"name": "i_robot_ready", "role": "io", "io_direction": "DI", "address": "$IN[4]", "data_type": "BOOL", "description": "Robot ready -> PLC"},
        {"name": "i_robot_cycle_done", "role": "io", "io_direction": "DI", "address": "$IN[5]", "data_type": "BOOL", "description": "Cycle done robot -> PLC"},
        {"name": "i_robot_error", "role": "error", "io_direction": "DI", "address": "$IN[6]", "data_type": "BOOL", "description": "Robot error -> PLC"},
        {"name": "o_robot_enable", "role": "io", "io_direction": "DO", "address": "$OUT[1]", "data_type": "BOOL", "description": "Robot enable PLC -> robot"},
        {"name": "o_robot_start", "role": "sync", "io_direction": "DO", "address": "$OUT[2]", "data_type": "BOOL", "description": "Cycle start PLC -> robot"},
        {"name": "o_robot_reset", "role": "io", "io_direction": "DO", "address": "$OUT[3]", "data_type": "BOOL", "description": "Reset PLC -> robot"},
    ]
    db.add_all(
        [
            RobotAsset(
                project_id=project_id,
                tag="ROB-ABB-01",
                name="Robot ABB demo (simulador)",
                brand="abb",
                model="IRB 2600-12/1.65",
                controller="IRC5",
                protocol="mock",
                host="127.0.0.1",
                port=4840,
                plc_ref="PLC.IN[301..312]",
                notes="Ejemplo demo con protocolo mock: muestra valores de estado, programa y E/S sin robot físico.",
                variables_json=json.dumps(abb_variables, ensure_ascii=False),
            ),
            RobotAsset(
                project_id=project_id,
                tag="ROB-KAW-01",
                name="Robot Kawasaki demo (EtherNet/IP)",
                brand="kawasaki",
                model="RS007N",
                controller="F60",
                protocol="ethernet_ip",
                host="10.61.0.60",
                port=23,
                plc_ref="PLC.IN[321..326]",
                notes="Ejemplo de configuración Kawasaki por EtherNet/IP (CIP) con señales declaradas en .PROGRAM varini.",
                variables_json=json.dumps(kawasaki_variables, ensure_ascii=False),
            ),
        ]
    )
    await db.commit()


async def _ensure_demo_topology(project_id: int, db: AsyncSession) -> None:
    res = await db.execute(select(TopologySnapshot).where(TopologySnapshot.project_id == project_id))
    if res.scalars().first() is not None:
        return
    try:
        latest = await scan_network_topology(db, project_id, simulate=True)
    except Exception:
        return

    # Baseline deliberately omits one node so the demo shows topology change detection.
    baseline = copy.deepcopy(latest)
    removable = next((n for n in reversed(baseline.get("nodes") or []) if n.get("kind") != "local"), None)
    if removable is not None:
        removed_id = removable.get("id")
        baseline["nodes"] = [n for n in (baseline.get("nodes") or []) if n.get("id") != removed_id]
        baseline["links"] = [
            l for l in (baseline.get("links") or [])
            if l.get("local_node") != removed_id and l.get("remote_node") != removed_id
        ]
    baseline["changes"] = {
        "baseline_available": False,
        "baseline_at": None,
        "added_nodes": [],
        "removed_nodes": [],
        "added_links": [],
        "removed_links": [],
    }
    db.add(TopologySnapshot(project_id=project_id, is_baseline=True, data_json=json.dumps(baseline, ensure_ascii=False)))
    await db.commit()

    latest = await scan_network_topology(db, project_id, simulate=True)
    db.add(TopologySnapshot(project_id=project_id, is_baseline=False, data_json=json.dumps(latest, ensure_ascii=False)))
    await db.commit()


async def _ensure_demo_elements(project_id: int, db: AsyncSession) -> None:
    """Seed a small element inventory with mixed PEM progress for the demo."""
    res = await db.execute(select(ElementAsset).where(ElementAsset.project_id == project_id))
    existing_keys = {(e.source_sheet, e.element_group, e.number) for e in res.scalars().all()}
    demo_elements = [
        ("ZONA", "ZONA", "1", "ZONA1", "ZONA PACKING", "ZONA{1}", "1", "ZONA", True, True, True),
        ("ZONA", "ZONA", "2", "ZONA2", "ZONA EXPEDICION", "ZONA{2}", "2", "ZONA", False, False, False),
        ("MOT", "MOT", "1", "301M1", "CINTA ENTRADA", "MOT{1}", "1", "MOT", True, False, False),
        ("MOT", "MOT", "2", "302M1", "CINTA SALIDA", "MOT{2}", "2", "MOT", False, False, False),
        ("EV", "EV", "1", "401Q1", "CILINDRO 01", "EV{1}", "1", "EV", True, True, False),
        ("EV", "EV", "2", "401Q2", "CILINDRO 02", "EV{2}", "1", "EV", False, False, False),
        ("ROBOT", "ROBOT", "1", "ROBOT1", "ROBOT PALETIZADO", "ROBOT{1}", "1", "ROBOT", True, False, False),
        ("PUERTA", "PUERTA", "1", "101B1", "PUERTA CELULA", "PUERTA{1}", "1", "PUERTA", True, True, True),
        ("PTO", "PTO_TOMA", "1", "PTO_TOMA1", "PTO TOMA", "PTO_TOMA{1}", "1", "PTO_XXXX", False, False, False),
        ("PRODUCTO", "FORMADORA_CAJA", "201", "", "FORMADORA DE CAJAS", "FORMADORA_CAJA{1}", "1", "PRODUCTO (ENTRADA)", True, False, False),
    ]
    added = False
    for etype, group, number, name, desc, tag, zone, sheet, tio, tprog, thmi in demo_elements:
        if (sheet, group, number) in existing_keys:
            continue
        db.add(
            ElementAsset(
                project_id=project_id,
                element_type=etype,
                element_group=group,
                number=number,
                name=name,
                description=desc,
                hmi_tag=tag,
                zone=zone,
                program_ref="",
                source_sheet=sheet,
                test_io=tio,
                test_prog=tprog,
                test_hmi=thmi,
            )
        )
        existing_keys.add((sheet, group, number))
        added = True
    if added:
        await db.commit()


async def _count_projects(db: AsyncSession) -> int:
    res = await db.execute(select(Project))
    return len(res.scalars().all())


async def _configure_demo_cylinder(project_id: int, db: AsyncSession, driver) -> None:
    if not isinstance(driver, MockPLCDriver):
        return
    res = await db.execute(select(Signal).where(Signal.project_id == project_id))
    by_tag = {s.tag: s.id for s in res.scalars().all()}
    do_ext = by_tag.get("DO_Cyl01_Extend")
    di_ret = by_tag.get("DI_Cyl01_Retracted")
    di_ext = by_tag.get("DI_Cyl01_Extended")
    if do_ext and di_ret and di_ext:
        try:
            driver.configure_cylinder(
                do_extend_id=do_ext,
                di_retracted_id=di_ret,
                di_extended_id=di_ext,
                travel_time_sec=1.2,
                inverted_sensors=False,
            )
        except ValueError:
            pass
