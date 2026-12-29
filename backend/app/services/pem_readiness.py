from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from app.services.drives import get_drive_playbook


def _target(
    page: str,
    subtab: str | None = None,
    verification_subtab: str | None = None,
) -> dict[str, Any]:
    data: dict[str, Any] = {"page": page}
    if subtab:
        data["subtab"] = subtab
    if verification_subtab:
        data["verification_subtab"] = verification_subtab
    return data


def _check(
    key: str,
    label: str,
    status: str,
    done: int,
    total: int,
    missing: list[str],
    target: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "status": status,
        "done": done,
        "total": total,
        "missing": missing,
        "target": target,
    }


def _section(
    key: str,
    title: str,
    description: str,
    checks: list[dict[str, Any]],
    target: dict[str, Any] | None = None,
    in_pdf: bool = False,
) -> dict[str, Any]:
    statuses = [check["status"] for check in checks]
    if "ERROR" in statuses:
        status = "ERROR"
    elif "PENDING" in statuses:
        status = "PENDING"
    elif statuses and all(value == "NA" for value in statuses):
        status = "NA"
    else:
        status = "OK"

    checks_done = sum(1 for value in statuses if value in ("OK", "NA"))
    return {
        "key": key,
        "title": title,
        "description": description,
        "status": status,
        "done": sum(int(check["done"]) for check in checks),
        "total": sum(int(check["total"]) for check in checks),
        "checks_done": checks_done,
        "checks_total": len(checks),
        "checks": checks,
        "target": target,
        "in_pdf": in_pdf,
    }


def _drive_checklist_progress(drive: Any) -> tuple[int, int, list[str]]:
    playbook = get_drive_playbook(
        getattr(drive, "drive_category", "vfd") or "vfd",
        getattr(drive, "vendor", "siemens") or "siemens",
        getattr(drive, "model", "") or "",
    )
    steps = playbook.get("wiring_steps") or []
    try:
        checklist = json.loads(getattr(drive, "checklist_json", "{}") or "{}")
    except (TypeError, ValueError):
        checklist = {}
    if not isinstance(checklist, dict):
        checklist = {}

    missing_labels: list[str] = []
    for step in steps:
        step_id = str(step.get("id") or "")
        if step_id and not checklist.get(step_id):
            missing_labels.append(str(step.get("label") or step_id))
    return len(steps) - len(missing_labels), len(steps), missing_labels


def _checklist_progress(items: list[Any]) -> tuple[int, int, int, int, list[str]]:
    active = [item for item in items if getattr(item, "status", "PENDING") != "NA"]
    ok = sum(1 for item in active if getattr(item, "status", "") == "OK")
    nok = sum(1 for item in active if getattr(item, "status", "") == "NOK")
    pending = sum(1 for item in active if getattr(item, "status", "") == "PENDING")
    missing: list[str] = []
    if pending:
        missing.append(f"{pending} punto(s) del checklist sin completar")
    if nok:
        missing.append(f"{nok} punto(s) del checklist en NOK")
    return ok, len(active), nok, pending, missing


def _motor_section(
    drives: list[Any],
    target: dict[str, Any],
) -> dict[str, Any]:
    title = "Motores y variadores"
    description = "Datos de placa, sentido de giro, checklist de conexionado, autotune y protecciones."
    if not drives:
        checks = [
            _check(
                "motors_inventory",
                "Motores y variadores definidos",
                "PENDING",
                0,
                0,
                ["No hay motores/variadores registrados en el proyecto"],
                target,
            )
        ]
        return _section(
            "motors",
            title,
            description,
            checks,
            target=target,
            in_pdf=True,
        )

    total = len(drives)

    data_ok = sum(1 for d in drives if getattr(d, "rated_current_a", None) is not None)
    data_missing = [
        f"{getattr(d, 'tag', '?')}: falta corriente nominal (A)"
        for d in drives
        if getattr(d, "rated_current_a", None) is None
    ]

    rotation_ok = sum(1 for d in drives if getattr(d, "rotation_status", "PENDING") == "OK")
    rotation_missing: list[str] = []
    rotation_errors = 0
    for d in drives:
        rotation = getattr(d, "rotation_status", "PENDING") or "PENDING"
        if rotation == "INVERTED":
            rotation_errors += 1
            rotation_missing.append(f"{getattr(d, 'tag', '?')}: giro invertido")
        elif rotation != "OK":
            rotation_missing.append(f"{getattr(d, 'tag', '?')}: giro sin verificar")

    wiring_ok = 0
    wiring_missing: list[str] = []
    for d in drives:
        done, total_steps, _missing = _drive_checklist_progress(d)
        if total_steps > 0 and done == total_steps:
            wiring_ok += 1
        else:
            wiring_missing.append(
                f"{getattr(d, 'tag', '?')}: checklist de conexionado {done}/{total_steps}"
            )

    autotune_ok = sum(
        1 for d in drives if getattr(d, "commissioning_status", "PENDING") == "TUNED"
    )
    autotune_missing: list[str] = []
    autotune_errors = 0
    for d in drives:
        status = getattr(d, "commissioning_status", "PENDING") or "PENDING"
        if status == "TUNED":
            continue
        if status == "FAULT":
            autotune_errors += 1
            autotune_missing.append(f"{getattr(d, 'tag', '?')}: autotune con fallo")
        elif status == "WIRING_OK":
            autotune_missing.append(f"{getattr(d, 'tag', '?')}: pendiente de autotune")
        else:
            autotune_missing.append(f"{getattr(d, 'tag', '?')}: sin conexionado/autotune")

    protection_ok = 0
    protection_missing: list[str] = []
    protection_errors = 0
    for d in drives:
        tag = getattr(d, "tag", "?")
        thermal = getattr(d, "thermal_ok", None)
        brake = getattr(d, "brake_ok", None)
        vertical = bool(getattr(d, "vertical_axis", False))
        this_ok = True
        if thermal is None:
            this_ok = False
            protection_missing.append(f"{tag}: térmico sin verificar")
        elif thermal is False:
            this_ok = False
            protection_errors += 1
            protection_missing.append(f"{tag}: térmico NO OK")
        if vertical:
            if brake is None:
                this_ok = False
                protection_missing.append(f"{tag}: freno de eje vertical sin verificar")
            elif brake is False:
                this_ok = False
                protection_errors += 1
                protection_missing.append(f"{tag}: freno de eje vertical NO OK")
        if this_ok:
            protection_ok += 1

    checks = [
        _check(
            "motor_data",
            "Datos de motor (corriente nominal y placa)",
            "OK" if data_ok == total else "PENDING",
            data_ok,
            total,
            data_missing,
            target,
        ),
        _check(
            "rotation",
            "Sentido de giro verificado",
            "ERROR" if rotation_errors else ("OK" if rotation_ok == total else "PENDING"),
            rotation_ok,
            total,
            rotation_missing,
            target,
        ),
        _check(
            "wiring",
            "Checklist de conexionado completo",
            "OK" if wiring_ok == total else "PENDING",
            wiring_ok,
            total,
            wiring_missing,
            target,
        ),
        _check(
            "autotune",
            "Autotune completado (TUNED)",
            "ERROR" if autotune_errors else ("OK" if autotune_ok == total else "PENDING"),
            autotune_ok,
            total,
            autotune_missing,
            target,
        ),
        _check(
            "protection",
            "Freno de ejes verticales y térmico verificados",
            "ERROR" if protection_errors else ("OK" if protection_ok == total else "PENDING"),
            protection_ok,
            total,
            protection_missing,
            target,
        ),
    ]
    return _section(
        "motors",
        title,
        description,
        checks,
        target=target,
        in_pdf=True,
    )


def compute_pem_readiness(
    project: Any,
    signals: list[Any],
    checklist: list[Any],
    drives: list[Any],
    actuators: list[Any],
    robots: list[Any],
    devices: list[Any],
    topology: dict[str, Any] | None,
    schematics: list[Any],
    elements: list[Any],
) -> dict[str, Any]:
    sections: list[dict[str, Any]] = []

    # 1. Project identity.
    project_fields = [
        ("Cliente", (getattr(project, "customer", "") or "").strip()),
        ("Código de máquina", (getattr(project, "machine_code", "") or "").strip()),
    ]
    project_done = sum(1 for _label, value in project_fields if value)
    project_missing = [f"Falta {label.lower()}" for label, value in project_fields if not value]
    sections.append(
        _section(
            "project",
            "Datos del proyecto",
            "Cliente y código de máquina para la cabecera del informe.",
            [
                _check(
                    "project_identity",
                    "Datos de cabecera del proyecto",
                    "OK" if project_done == len(project_fields) else "PENDING",
                    project_done,
                    len(project_fields),
                    project_missing,
                    _target("projects", "list"),
                )
            ],
            target=_target("projects", "list"),
            in_pdf=True,
        )
    )

    # 2. Digital I/O.
    digital = [s for s in signals if getattr(s, "io_type", "") in ("DI", "DO")]
    digital_checked = sum(
        1 for s in digital if getattr(s, "check_status", "PENDING") in ("OK", "NOK", "CROSSED")
    )
    digital_errors = sum(
        1 for s in digital if getattr(s, "check_status", "PENDING") in ("NOK", "CROSSED")
    )
    digital_pending = len(digital) - digital_checked
    if not digital:
        digital_check = _check(
            "digital_io",
            "Señales digitales DI/DO comprobadas",
            "PENDING",
            0,
            0,
            ["No hay señales digitales DI/DO importadas"],
            _target("iocheck"),
        )
    else:
        missing = []
        if digital_pending:
            missing.append(f"{digital_pending} señal(es) digital(es) pendientes")
        if digital_errors:
            missing.append(f"{digital_errors} señal(es) digital(es) con NOK o CRUCE")
        digital_check = _check(
            "digital_io",
            "Señales digitales DI/DO comprobadas",
            "ERROR" if digital_errors else ("OK" if digital_pending == 0 else "PENDING"),
            digital_checked,
            len(digital),
            missing,
            _target("iocheck"),
        )
    sections.append(
        _section(
            "io_digital",
            "E/S digitales",
            "Comprobación de todas las direcciones DI/DO del proyecto.",
            [digital_check],
            target=_target("iocheck"),
            in_pdf=True,
        )
    )

    # 3. Analog I/O.
    analog = [s for s in signals if getattr(s, "io_type", "") in ("AI", "AO")]
    analog_errors = sum(
        1 for s in analog if getattr(s, "check_status", "PENDING") in ("NOK", "CROSSED")
    )
    analog_done = 0
    analog_points_missing = 0
    for signal in analog:
        points_ok = all(
            getattr(signal, field, None) is not None
            for field in ("measured_0", "measured_50", "measured_100")
        )
        if points_ok and getattr(signal, "check_status", "PENDING") == "OK":
            analog_done += 1
        elif not points_ok:
            analog_points_missing += 1
    if not analog:
        analog_check = _check(
            "analog_io",
            "Linealidad 0/50/100% de señales analógicas",
            "NA",
            0,
            0,
            ["Sin señales analógicas en el proyecto"],
            _target("iocheck"),
        )
    else:
        missing = []
        if analog_points_missing:
            missing.append(f"{analog_points_missing} señal(es) sin las tres medidas 0/50/100%")
        if analog_errors:
            missing.append(f"{analog_errors} señal(es) analógicas con NOK o CRUCE")
        analog_pending = len(analog) - analog_done
        if analog_pending and not analog_points_missing and not analog_errors:
            missing.append(f"{analog_pending} señal(es) analógicas sin comprobación final")
        analog_check = _check(
            "analog_io",
            "Linealidad 0/50/100% de señales analógicas",
            "ERROR" if analog_errors else ("OK" if analog_pending == 0 else "PENDING"),
            analog_done,
            len(analog),
            missing,
            _target("iocheck"),
        )
    sections.append(
        _section(
            "analog",
            "Señales analógicas",
            "Linealidad 0/50/100% y comprobación de AI/AO.",
            [analog_check],
            target=_target("iocheck"),
            in_pdf=True,
        )
    )

    # 4. Element inventory / tests.
    tests_total = 0
    tests_done = 0
    for element in elements:
        for field in ("test_io", "test_prog", "test_hmi"):
            value = getattr(element, field, None)
            if value is not None:
                tests_total += 1
                if value:
                    tests_done += 1
    if not elements:
        element_check = _check(
            "element_tests",
            "Pruebas TEST I/O, TEST PROG. y TEST HMI",
            "PENDING",
            0,
            0,
            ["Sin elementos importados del RESUMEN"],
            _target("reports", "elements"),
        )
    elif tests_total == 0:
        element_check = _check(
            "element_tests",
            "Pruebas TEST I/O, TEST PROG. y TEST HMI",
            "PENDING",
            0,
            0,
            ["Los elementos no tienen columnas TEST I/O / PROG / HMI"],
            _target("reports", "elements"),
        )
    else:
        element_pending = tests_total - tests_done
        element_check = _check(
            "element_tests",
            "Pruebas TEST I/O, TEST PROG. y TEST HMI",
            "OK" if element_pending == 0 else "PENDING",
            tests_done,
            tests_total,
            [f"{element_pending} prueba(s) de elemento pendientes"] if element_pending else [],
            _target("reports", "elements"),
        )
    sections.append(
        _section(
            "elements",
            "Elementos y pruebas",
            "Avance de TEST I/O, TEST PROG. y TEST HMI de los elementos importados.",
            [element_check],
            target=_target("reports", "elements"),
            in_pdf=False,
        )
    )

    # 5. Motors and drives.
    sections.append(_motor_section(drives, _target("motion", "motors")))

    # 6. Actuators.
    if not actuators:
        actuator_checks = [
            _check(
                "actuator_tests",
                "Ensayos de actuadores neumáticos",
                "PENDING",
                0,
                0,
                ["Sin actuadores registrados en el proyecto"],
                _target("motion", "actuators"),
            )
        ]
    else:
        tested = sum(1 for a in actuators if getattr(a, "last_result", "UNTESTED") == "OK")
        actuator_missing: list[str] = []
        actuator_errors = 0
        for actuator in actuators:
            result = getattr(actuator, "last_result", "UNTESTED") or "UNTESTED"
            if result == "OK":
                continue
            if result == "UNTESTED":
                actuator_missing.append(f"{getattr(actuator, 'name', '?')}: sin probar")
            else:
                actuator_errors += 1
                actuator_missing.append(f"{getattr(actuator, 'name', '?')}: {result}")
        actuator_checks = [
            _check(
                "actuator_tests",
                "Ensayos de actuadores neumáticos",
                "ERROR" if actuator_errors else ("OK" if tested == len(actuators) else "PENDING"),
                tested,
                len(actuators),
                actuator_missing,
                _target("motion", "actuators"),
            )
        ]
    sections.append(
        _section(
            "actuators",
            "Actuadores / neumática",
            "Pruebas de extensión, retracción y sensores de los actuadores.",
            actuator_checks,
            target=_target("motion", "actuators"),
            in_pdf=False,
        )
    )

    # 7. Robots.
    if not robots:
        robot_checks = [
            _check(
                "robot_variables",
                "Robots y variables configuradas",
                "NA",
                0,
                0,
                ["Sin robots definidos en el proyecto"],
                _target("motion", "robots"),
            )
        ]
    else:
        robot_ok = 0
        robot_missing: list[str] = []
        for robot in robots:
            try:
                variables = json.loads(getattr(robot, "variables_json", "[]") or "[]")
            except (TypeError, ValueError):
                variables = []
            if isinstance(variables, list) and variables:
                robot_ok += 1
            else:
                robot_missing.append(f"{getattr(robot, 'tag', '?')}: sin variables configuradas")
        robot_checks = [
            _check(
                "robot_variables",
                "Robots y variables configuradas",
                "OK" if robot_ok == len(robots) else "PENDING",
                robot_ok,
                len(robots),
                robot_missing,
                _target("motion", "robots"),
            )
        ]
    sections.append(
        _section(
            "robots",
            "Robots",
            "Inventario de robots y variables de interfaz.",
            robot_checks,
            target=_target("motion", "robots"),
            in_pdf=True,
        )
    )

    # 8. Network inventory.
    if not devices:
        device_checks = [
            _check(
                "network_devices",
                "Dispositivos de red comprobados",
                "PENDING",
                0,
                0,
                ["Sin dispositivos de red registrados"],
                _target("network_hw", "network"),
            )
        ]
    else:
        checked = 0
        device_missing: list[str] = []
        device_errors = 0
        for device in devices:
            status = getattr(device, "last_status", "UNKNOWN") or "UNKNOWN"
            was_checked = status != "UNKNOWN" or getattr(device, "last_checked_at", None) is not None
            if was_checked:
                checked += 1
            tag = getattr(device, "tag", "?")
            if status == "OFFLINE":
                device_errors += 1
                device_missing.append(f"{tag}: offline")
            elif status == "DEGRADED":
                device_missing.append(f"{tag}: degradado")
            elif not was_checked:
                device_missing.append(f"{tag}: sin comprobar")
        device_checks = [
            _check(
                "network_devices",
                "Dispositivos de red comprobados",
                "ERROR" if device_errors else ("OK" if checked == len(devices) else "PENDING"),
                checked,
                len(devices),
                device_missing,
                _target("network_hw", "network"),
            )
        ]
    sections.append(
        _section(
            "network",
            "Red y dispositivos IP",
            "Inventario de dispositivos y resultado de las comprobaciones de red.",
            device_checks,
            target=_target("network_hw", "network"),
            in_pdf=False,
        )
    )

    # 9. Topology.
    topology_check = _check(
        "topology",
        "Captura de topología LLDP / SNMP",
        "OK" if topology else "PENDING",
        1 if topology else 0,
        1,
        [] if topology else ["Sin captura de topología guardada"],
        _target("network_hw", "topology"),
    )
    sections.append(
        _section(
            "topology",
            "Topología de red",
            "Captura de nodos y enlaces para el informe.",
            [topology_check],
            target=_target("network_hw", "topology"),
            in_pdf=True,
        )
    )

    # 10. Schematics.
    schematic_check = _check(
        "schematics",
        "Esquemas PDF cargados",
        "OK" if schematics else "PENDING",
        1 if schematics else 0,
        1,
        [] if schematics else ["Sin esquemas PDF cargados"],
        _target("projects", "verification", "project"),
    )
    sections.append(
        _section(
            "schematics",
            "Esquemas eléctricos PDF",
            "Esquemas cargados para el Comprobador del proyecto.",
            [schematic_check],
            target=_target("projects", "verification", "project"),
            in_pdf=False,
        )
    )

    # 11. Pre-start checklist.
    checklist_ok, checklist_total, checklist_nok, checklist_pending, checklist_missing = _checklist_progress(
        checklist
    )
    if not checklist:
        checklist_check = _check(
            "checklist",
            "Checklist de seguridad y pre-arranque",
            "PENDING",
            0,
            0,
            ["Checklist vacío"],
            _target("reports", "checklist"),
        )
    else:
        checklist_check = _check(
            "checklist",
            "Checklist de seguridad y pre-arranque",
            "ERROR"
            if checklist_nok
            else ("PENDING" if checklist_pending else "OK"),
            checklist_ok,
            checklist_total,
            checklist_missing,
            _target("reports", "checklist"),
        )
    sections.append(
        _section(
            "checklist",
            "Checklist de seguridad",
            "Puntos de seguridad, pre-arranque y puesta en marcha segura.",
            [checklist_check],
            target=_target("reports", "checklist"),
            in_pdf=True,
        )
    )

    all_checks = [check for section in sections for check in section["checks"]]
    numeric_done = sum(int(check["done"]) for check in all_checks)
    numeric_total = sum(int(check["total"]) for check in all_checks)
    if numeric_total > 0:
        overall_pct = round((numeric_done / numeric_total) * 100.0, 1)
    else:
        overall_pct = 100.0 if all(check["status"] in ("OK", "NA") for check in all_checks) else 0.0
    ready = all(section["status"] in ("OK", "NA") for section in sections)

    return {
        "project_id": getattr(project, "id", 0),
        "project_name": getattr(project, "name", ""),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "ready": ready,
        "overall_pct": overall_pct,
        "sections": sections,
    }
