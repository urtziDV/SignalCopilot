"""ASimon (Bihl+Wiedemann) ASi backup analyzer.

The ASimon project backup (``*.ASCFZ``) is a ZIP archive containing a compressed
``HardwareConfig.gz`` JSON.  We extract the master, circuits and real ASi slaves
and run a set of practical commissioning checks.  Optional TIA Portal PLC-tags
``.xlsx`` exports can be attached to verify addresses and diagnostic flags.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import ipaddress
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

from openpyxl import load_workbook


def _finding(
    fid: str,
    severity: str,
    category: str,
    title: str,
    cause: str,
    recommendation: str,
    evidence: str = "",
    circuit: int | None = None,
    address: int | None = None,
) -> dict[str, Any]:
    return {
        "id": fid,
        "severity": severity,
        "category": category,
        "title": title,
        "cause": cause,
        "recommendation": recommendation,
        "evidence": evidence,
        "circuit": circuit,
        "address": address,
    }


def _get(d: dict[str, Any] | None, prefix: str, default: Any = None) -> Any:
    if not isinstance(d, dict):
        return default
    for key, value in d.items():
        if (
            key == prefix
            or key.startswith(prefix + "|")
            or key.startswith(prefix + "<")
            or (prefix.endswith("|") and key.startswith(prefix))
        ):
            return value
    return default


def _int_to_ip(value: Any) -> str:
    try:
        return str(ipaddress.IPv4Address(int(value)))
    except (TypeError, ValueError, OverflowError):
        return ""


def _profile_name(profile: Any) -> str:
    if not isinstance(profile, dict):
        return ""
    strings = profile.get("Strings") or {}
    for lang in ("es", "en", "de"):
        values = strings.get(lang) or {}
        for text in values.values():
            if isinstance(text, str) and text.strip():
                return text.strip()
    return str(profile.get("NameId") or "")


def _parse_workspace(raw: bytes) -> dict[str, Any]:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return {}
    project = root.find("project")
    if project is None:
        return {}
    return {
        "project_filename": project.attrib.get("filename", ""),
        "project_info": project.attrib.get("info", ""),
        "order_number": project.attrib.get("order_number", ""),
        "ip_address": project.attrib.get("ipaddress", ""),
        "gateway_type": project.attrib.get("gw_type", ""),
        "interface": project.attrib.get("interface", ""),
        "simulator_info": project.attrib.get("simulator_info", ""),
    }


def _parse_asicfz(raw: bytes) -> dict[str, Any]:
    result: dict[str, Any] = {"master": {}, "slaves": [], "circuits": [], "meta": {}, "error": ""}
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        result["error"] = "El archivo .ASCFZ no es un ZIP válido."
        return result
    with zf:
        names = set(zf.namelist())
        raw_cfg: bytes | None = None
        if "HardwareConfig.gz" in names:
            raw_cfg = gzip.decompress(zf.read("HardwareConfig.gz"))
        elif "HardwareConfig" in names:
            raw_cfg = zf.read("HardwareConfig")
        else:
            result["error"] = "El ASCFZ no contiene HardwareConfig.gz."
            return result
        try:
            cfg = json.loads(raw_cfg)
        except (TypeError, ValueError) as exc:
            result["error"] = f"No se pudo leer HardwareConfig: {exc}"
            return result
        root = cfg.get("Configuration") or {}
        master = _get(root, "Master|") or {}
        if not isinstance(master, dict):
            master = {}

        # Optional safety/config comparison.
        for name in ("Config.AS3BW", "SafetyConfig.AS3BW"):
            if name in names:
                result["meta"][f"{name.lower()}_sha256"] = hashlib.sha256(zf.read(name)).hexdigest()

        version_info = ""
        if "SafetyConfigInfo.AS3INFO" in names:
            try:
                info = zf.read("SafetyConfigInfo.AS3INFO").decode("utf-8", errors="replace")
                info_root = ET.fromstring(info)
                result["meta"]["package_version"] = info_root.findtext("version_infos/package_version") or ""
                result["meta"]["program_version"] = info_root.findtext("version_infos/program_version") or ""
                version_info = result["meta"]["package_version"]
            except Exception:
                pass

    fb = _get(master, "FieldbusInterface|") or {}
    if not isinstance(fb, dict):
        fb = {}
    ip_setting = fb.get("IPSetting") or {}
    power_supply = master.get("PowerSupply") or {}
    internal_current = (power_supply.get("InternalCurrentSupply") or {}).get("MaxCurrent") or []
    external_current = (power_supply.get("ExternalCurrentSupply") or {}).get("MaxCurrent") or []
    internal_limits = [int(v) for v in internal_current if isinstance(v, (int, float))]
    external_limits = [int(v) for v in external_current if isinstance(v, (int, float))]
    circuit_count = int(master.get("Circuits") or max(len(internal_limits), len(external_limits), 1))
    circuit_limits: list[int | None] = []
    for idx in range(circuit_count):
        internal = internal_limits[idx] if idx < len(internal_limits) else 0
        external = external_limits[idx] if idx < len(external_limits) else 0
        total = internal + external
        circuit_limits.append(total if total > 0 else None)

    slave_entries = _get(root, "Slaves|", []) or []
    slaves: list[dict[str, Any]] = []
    for entry in slave_entries:
        if not isinstance(entry, dict):
            continue
        raw_type = ""
        body: dict[str, Any] = {}
        for key, value in entry.items():
            raw_type = key.split("|")[-1]
            if isinstance(value, dict):
                body = value
            break
        address = body.get("Address") if isinstance(body, dict) else None
        if not isinstance(address, dict):
            continue
        try:
            number = int(address.get("SlaveNumber") or 0)
        except (TypeError, ValueError):
            number = 0
        if number <= 0:
            continue
        circuit = int(address.get("Circuit") or 0)
        raw_type_lower = raw_type.lower()
        is_safety = "safety" in raw_type_lower
        selected_profile = body.get("SelectedProfile|02.00<+>02.00<>") or body.get("SelectedProfile")
        profile_name = _profile_name(selected_profile) if isinstance(selected_profile, dict) else ""

        def state_flag(prefix: str) -> bool:
            value = _get(body, prefix, False)
            if isinstance(value, str):
                return value.strip().lower() in ("true", "1", "yes", "on")
            return bool(value) if isinstance(value, (bool, int)) else False

        slave = {
            "circuit": circuit,
            "address": number,
            "address_index": address.get("Index"),
            "type": raw_type,
            "type_label": (
                "ASi-5 Safety"
                if raw_type_lower == "asi5safetyslave"
                else "ASi-5 estándar"
                if raw_type_lower == "asi5standardslave"
                else "Safety input"
                if "safetyinput" in raw_type_lower
                else "Estándar"
            ),
            "device": body.get("ManufacturerDeviceName") or "",
            "vendor_id": body.get("VendorId"),
            "safety": is_safety,
            "profile": profile_name,
            "deactivated": bool(body.get("Deactivated")),
            "error_filter": state_flag("ErrorFilter"),
            "use_standard_inputs_in_safety": state_flag("UseStandardInputsInSafetyConfiguration"),
            "use_standard_outputs_in_safety": state_flag("UseStandardOutputsInSafetyConfiguration"),
            "hide_aux_periphery_errors": bool(
                isinstance(body.get("DiagnosticsFilter|02.00<+>02.17<>"), dict)
                and (body.get("DiagnosticsFilter|02.00<+>02.17<>") or {}).get("HideAuxPeripheryErrors")
            ),
            "pre_addressing_required": state_flag("PreAddressingRequired"),
            "watchdog_ms": body.get("Watchdog|02.00<+>02.26<>"),
            "min_asi_current_ma": int(body.get("MinAsiCurrent") or 0),
            "max_asi_current_ma": int(body.get("MaxAsiCurrent") or 0),
            "max_aux_current_ma": int(body.get("MaxAuxCurrent") or 0),
        }
        slaves.append(slave)

    # Aggregate circuits.
    circuits: list[dict[str, Any]] = []
    for idx in range(circuit_count):
        items = [s for s in slaves if s["circuit"] == idx]
        addrs = sorted(s["address"] for s in items)
        current = sum(s["max_asi_current_ma"] for s in items)
        limit = circuit_limits[idx] if idx < len(circuit_limits) else None
        circuits.append(
            {
                "index": idx,
                "label": f"C{idx + 1}",
                "slaves": len(items),
                "safety_slaves": sum(1 for s in items if s["safety"]),
                "asi5_slaves": sum(1 for s in items if s["type"].lower().startswith("asi5")),
                "asi3_slaves": sum(1 for s in items if not s["type"].lower().startswith("asi5")),
                "addresses": addrs,
                "current_ma": current,
                "aux_current_ma": sum(s["max_aux_current_ma"] for s in items),
                "current_limit_ma": limit,
                "current_pct": round((current / limit) * 100, 1) if limit else None,
            }
        )

    description = ""
    strings = master.get("Strings") or {}
    for lang in ("es", "en", "de"):
        for value in (strings.get(lang) or {}).values():
            if isinstance(value, str) and "PROFIsafe" in value:
                description = value
                break
        if description:
            break

    result["master"] = {
        "name": master.get("CustomName") or "",
        "order_number": master.get("OrderNumber") or "",
        "description": description,
        "circuits": circuit_count,
        "ip_address": _int_to_ip(ip_setting.get("IPAddress")),
        "netmask": _int_to_ip(ip_setting.get("Netmask")),
        "gateway": _int_to_ip(ip_setting.get("Gateway")),
        "ip_config_type": ip_setting.get("IPConfigType") or "",
        "profinet_name": fb.get("ProfinetName") or "",
        "download_profinet_name": bool(fb.get("DownloadProfinetName")),
        "profisafe_address": fb.get("ProfisafeAddress"),
        "max_ossds": master.get("MaxOssds"),
        "reserved_ossds": master.get("ReservedOssds"),
        "hide_inactive_fieldbus_errors": bool(_get(master, "HideInactiveFieldbusErrors", False)),
        "asi5_safety_max_safety_slaves": (master.get("ASi5Safety") or {}).get("MaximumSafetySlaves"),
        "asi5_safety_max_standard_slaves": (master.get("ASi5Safety") or {}).get("MaximumStandardSlaves"),
        "package_version": result["meta"].get("package_version", ""),
        "program_version": result["meta"].get("program_version", ""),
        "internal_max_current_ma": internal_limits,
    }
    result["slaves"] = slaves
    result["circuits"] = circuits
    result["circuit_limits"] = circuit_limits
    result["version_info"] = version_info
    return result


def _parse_tia_xlsx(raw: bytes, filename: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "filename": filename,
        "tags": 0,
        "inputs": 0,
        "outputs": 0,
        "diagnostic_flags": 0,
        "duplicate_addresses": [],
        "paths": [],
        "error": "",
    }
    try:
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as exc:
        result["error"] = f"No se pudo leer el Excel: {exc}"
        return result
    try:
        ws = wb["PLC Tags"] if "PLC Tags" in wb.sheetnames else wb.worksheets[0]
        rows = ws.iter_rows(values_only=True)
        headers = next(rows, None)
        if not headers:
            result["error"] = "El Excel no tiene filas."
            return result
        index = {str(h or "").strip().lower(): i for i, h in enumerate(headers)}
        name_idx = index.get("name", 0)
        path_idx = index.get("path", 1)
        addr_idx = index.get("logical address", 3)
        tags: list[dict[str, Any]] = []
        for row in rows:
            if not row:
                continue
            name = str(row[name_idx] or "").strip()
            if not name:
                continue
            address = str(row[addr_idx] or "").strip() if addr_idx < len(row) else ""
            path = str(row[path_idx] or "").strip() if path_idx < len(row) else ""
            tags.append({"name": name, "address": address, "path": path})
        result["tags"] = len(tags)
        result["inputs"] = sum(1 for t in tags if t["address"].upper().startswith("%I"))
        result["outputs"] = sum(1 for t in tags if t["address"].upper().startswith("%Q"))
        result["diagnostic_flags"] = sum(
            1
            for t in tags
            if re.search(r"flags\s*\+\s*fault\s*det\.?|asi-?5|diagn[oó]stic", t["name"], re.I)
        )
        result["paths"] = [path for path, _count in Counter(t["path"] for t in tags if t["path"]).most_common(5)]
        dup = Counter(t["address"] for t in tags if t["address"])
        result["duplicate_addresses"] = [
            {"address": addr, "count": count, "names": [t["name"] for t in tags if t["address"] == addr][:4]}
            for addr, count in dup.items()
            if count > 1
        ][:20]
    finally:
        wb.close()
    return result


def analyze_asi_files(files: list[tuple[str, bytes]]) -> dict[str, Any]:
    """Analyze an ASimon ASCFZ backup and optional TIA tags exports."""
    files = [(name or "backup", raw) for name, raw in files if raw]
    config_file = None
    workspace_file = None
    xlsx_files: list[tuple[str, bytes]] = []
    for name, raw in files:
        lower = name.lower()
        if lower.endswith(".ascfz") or (raw[:2] == b"PK" and lower.endswith(".zip")):
            config_file = config_file or (name, raw)
        elif lower.endswith(".as3wks"):
            workspace_file = workspace_file or (name, raw)
        elif lower.endswith((".xlsx", ".xlsm")):
            xlsx_files.append((name, raw))

    findings: list[dict[str, Any]] = []
    workspace: dict[str, Any] = {}
    if workspace_file:
        workspace = _parse_workspace(workspace_file[1])
    if config_file is None:
        message = "No se ha subido ningún backup de configuración ASimon (.ASCFZ)."
        if workspace_file:
            target = workspace.get("project_filename") or "el proyecto ASimon"
            message += f" El workspace apunta a {target}; sube también ese .ASCFZ."
        findings.append(
            _finding(
                "missing-ascfz",
                "error",
                "Archivos",
                "Falta el backup ASCFZ",
                message,
                "Exporta el proyecto ASimon como *.ASCFZ y vuelve a analizarlo.",
                ", ".join(name for name, _ in files),
            )
        )
        analyzed = {"master": {}, "slaves": [], "circuits": [], "namespace": ""}
    else:
        try:
            analyzed = _parse_asicfz(config_file[1])
        except Exception as exc:
            analyzed = {"master": {}, "slaves": [], "circuits": [], "error": f"Error inesperado: {exc}"}
        if analyzed.get("error"):
            findings.append(
                _finding(
                    "invalid-ascfz",
                    "error",
                    "Archivos",
                    "No se pudo leer el backup ASimon",
                    str(analyzed["error"]),
                    "Vuelve a exportar el proyecto ASimon y comprueba que el ASCFZ no esté dañado.",
                    config_file[0],
                )
            )

    master = analyzed.get("master") or {}
    slaves = analyzed.get("slaves") or []
    circuits = analyzed.get("circuits") or []
    meta = analyzed.get("meta") or {}
    if config_file and not analyzed.get("error"):
        findings.append(
            _finding(
                "master-summary",
                "info",
                "Maestro ASi",
                f"Maestro {master.get('name') or config_file[0]} configurado",
                f"Equipo {master.get('order_number') or 'sin referencia'} · {master.get('circuits', 0)} circuito(s) · "
                f"{len(slaves)} esclavo(s), {sum(1 for s in slaves if s['safety'])} de seguridad.",
                "Es una descripción del backup; usa las tarjetas superiores para los datos eléctricos.",
                master.get("description", "")[:240],
            )
        )

        # Duplicate / zero / range / gap checks per circuit.
        by_addr: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
        for slave in slaves:
            by_addr[(slave["circuit"], slave["address"])].append(slave)
        duplicates = [
            {"circuit": c, "address": a, "names": [s["device"] for s in items]}
            for (c, a), items in sorted(by_addr.items())
            if len(items) > 1
        ]
        if duplicates:
            findings.append(
                _finding(
                    "duplicate-addresses",
                    "error",
                    "Direccionamiento",
                    "Direcciones ASi duplicadas",
                    "; ".join(
                        f"C{d['circuit'] + 1} dirección {d['address']}: {', '.join(d['names'])}"
                        for d in duplicates[:8]
                    ),
                    "Desconecta uno de los participantes con la misma dirección, reasígnalo con ASimon y vuelve a direccionar.",
                    f"{len(duplicates)} dirección(es) repetida(s)",
                )
            )
        else:
            findings.append(
                _finding(
                    "no-duplicate-addresses",
                    "ok",
                    "Direccionamiento",
                    "Sin direcciones ASi duplicadas",
                    "Cada dirección está asignada a un único esclavo por circuito.",
                    "No requiere acción.",
                )
            )
        zero_addresses = [s for s in slaves if not s["address"]]
        if zero_addresses:
            findings.append(
                _finding(
                    "address-zero",
                    "error",
                    "Direccionamiento",
                    "Participante ASi en dirección 0",
                    f"{len(zero_addresses)} esclavo(s) sin dirección válida.",
                    "Asigna una dirección libre con el direccionador ASimon antes de pasar a funcionamiento.",
                )
            )
        gap_findings = []
        for circuit in circuits:
            addresses = [int(a) for a in circuit.get("addresses") or []]
            if not addresses:
                continue
            missing = sorted(set(range(1, max(addresses) + 1)) - set(addresses))
            if missing:
                gap_findings.append(f"{circuit['label']}: {missing[:16]}")
        if gap_findings:
            findings.append(
                _finding(
                    "address-gaps",
                    "warning",
                    "Direccionamiento",
                    "Huecos en el direccionamiento ASi",
                    "; ".join(gap_findings),
                    "Revisa si hay esclavos reservados o retirados. Si no los necesitas, libera las direcciones para evitar confusiones.",
                    "Las direcciones no son contiguas.",
                )
            )
        else:
            findings.append(
                _finding(
                    "address-contiguous",
                    "ok",
                    "Direccionamiento",
                    "Direccionamiento contiguo",
                    "Las direcciones de cada circuito van de 1 al último esclavo sin huecos.",
                    "No requiere acción.",
                )
            )

        # Power/current check.
        for circuit in circuits:
            pct = circuit.get("current_pct")
            if pct is None:
                findings.append(
                    _finding(
                        "current-no-limit",
                        "info",
                        "Alimentación ASi",
                        f"{circuit['label']}: corriente sin límite configurado",
                        "No se ha encontrado un límite de corriente del maestro para este circuito.",
                        "Verifica la alimentación ASi y el presupuesto de corriente en ASimon.",
                        f"{circuit.get('current_ma', 0)} mA consumidos",
                        circuit=circuit["index"],
                    )
                )
            elif pct > 100:
                findings.append(
                    _finding(
                        "current-overload",
                        "error",
                        "Alimentación ASi",
                        f"{circuit['label']}: sobrecarga de corriente ASi",
                        f"Consumo estimado {circuit['current_ma']} mA sobre un límite de {circuit['current_limit_ma']} mA ({pct} %).",
                        "Reduce la carga, reparte esclavos en el otro circuito o aumenta la alimentación ASi.",
                        f"{circuit['current_ma']} / {circuit['current_limit_ma']} mA",
                        circuit=circuit["index"],
                    )
                )
            elif pct > 80:
                findings.append(
                    _finding(
                        "current-high",
                        "warning",
                        "Alimentación ASi",
                        f"{circuit['label']}: corriente ASi cerca del límite",
                        f"Consumo {circuit['current_ma']} mA de {circuit['current_limit_ma']} mA ({pct} %).",
                        "Vigila la corriente tras añadir esclavos; deja margen para picos y mantenimiento.",
                        f"{circuit['current_ma']} / {circuit['current_limit_ma']} mA",
                        circuit=circuit["index"],
                    )
                )
            else:
                findings.append(
                    _finding(
                        "current-ok",
                        "ok",
                        "Alimentación ASi",
                        f"{circuit['label']}: corriente ASi dentro de límites",
                        f"Consumo {circuit['current_ma']} mA de {circuit['current_limit_ma']} mA ({pct} %).",
                        "No requiere acción.",
                        f"{circuit['current_ma']} / {circuit['current_limit_ma']} mA",
                        circuit=circuit["index"],
                    )
                )

        deactivated = [s for s in slaves if s["deactivated"]]
        if deactivated:
            findings.append(
                _finding(
                    "deactivated-slaves",
                    "warning",
                    "Configuración",
                    "Esclavos desactivados en la configuración",
                    f"{len(deactivated)} esclavo(s) marcados como desactivados: "
                    + ", ".join(f"C{s['circuit'] + 1} #{s['address']}" for s in deactivated[:12]),
                    "Si deben participar en la máquina, actívalos; si son reservas, documenta su uso.",
                )
            )

        # Recommendations from ASimon's own export hints.
        if master.get("hide_inactive_fieldbus_errors"):
            findings.append(
                _finding(
                    "hide-inactive-fieldbus-errors",
                    "warning",
                    "Diagnóstico",
                    "Supresión de errores de fieldbus inactivo activada",
                    "La opción HideInactiveFieldbusErrors impide que se notifiquen errores cuando el fieldbus no está activo.",
                    "Desactiva la opción en ASimon y revisa los diagnósticos del maestro; ASimon recomienda no suprimir estos errores.",
                    "HideInactiveFieldbusErrors = true",
                )
            )

        standard_safety = [
            s
            for s in slaves
            if s["use_standard_inputs_in_safety"] or s["use_standard_outputs_in_safety"]
        ]
        if standard_safety:
            bits = []
            for s in standard_safety:
                kinds = []
                if s["use_standard_inputs_in_safety"]:
                    kinds.append("entradas")
                if s["use_standard_outputs_in_safety"]:
                    kinds.append("salidas")
                bits.append(f"C{s['circuit'] + 1} #{s['address']} ({'/'.join(kinds)}: {s['device']})")
            findings.append(
                _finding(
                    "standard-bits-in-safety",
                    "warning",
                    "Seguridad",
                    "Bits estándar ASi-5 incluidos en la configuración de seguridad",
                    "; ".join(bits[:12]),
                    "Separa los bits estándar de la configuración de seguridad. ASimon recomienda no usar ASi5StandardBitsInSafetyConfig; pásalos a datos estándar y revisa el programa de seguridad.",
                    f"{len(standard_safety)} esclavo(s) afectados",
                )
            )

        filtered = [s for s in slaves if s["error_filter"] or s["hide_aux_periphery_errors"]]
        if filtered:
            findings.append(
                _finding(
                    "filtered-diagnostics",
                    "warning",
                    "Diagnóstico",
                    "Errores de esclavos filtrados",
                    f"{len(filtered)} esclavo(s) tienen filtros activos (ErrorFilter o HideAuxPeripheryErrors): "
                    + ", ".join(f"C{s['circuit'] + 1} #{s['address']}" for s in filtered[:12]),
                    "Revisa si esos filtros están ocultando fallos de periferia o alimentación auxiliar; desactívalos durante la puesta en marcha.",
                )
            )

        if not master.get("profinet_name"):
            findings.append(
                _finding(
                    "profinet-name",
                    "info",
                    "Fieldbus",
                    "Nombre PROFINET no incluido en el backup",
                    "El maestro no lleva nombre PROFINET asignado dentro de ASimon (ProfinetName vacío).",
                    "Si la integración es por PROFINET, verifica que el nombre asignado desde TIA coincida con el del proyecto; esto no implica un error por sí solo.",
                    "ProfinetName = vacío",
                )
            )

        if meta.get("config.as3bw_sha256") and meta.get("safetyconfig.as3bw_sha256"):
            if meta["config.as3bw_sha256"] == meta["safetyconfig.as3bw_sha256"]:
                findings.append(
                    _finding(
                        "safety-config-match",
                        "ok",
                        "Seguridad",
                        "Configuración estándar y de seguridad coherentes",
                        "Config.AS3BW y SafetyConfig.AS3BW tienen el mismo contenido en este backup.",
                        "No requiere acción.",
                    )
                )
            else:
                findings.append(
                    _finding(
                        "safety-config-diff",
                        "warning",
                        "Seguridad",
                        "Configuración estándar y de seguridad distintas",
                        "Config.AS3BW y SafetyConfig.AS3BW no tienen el mismo contenido.",
                        "Comprueba en ASimon que la configuración de seguridad está descargada y aceptada por el safety monitor.",
                    )
                )

    # TIA tag exports (optional).
    tia_exports = []
    for filename, raw in xlsx_files:
        export = _parse_tia_xlsx(raw, filename)
        tia_exports.append(export)
        if export.get("error"):
            findings.append(
                _finding(
                    "tia-xlsx-error",
                    "warning",
                    "Tags TIA",
                    f"No se pudo analizar {filename}",
                    str(export["error"]),
                    "Vuelve a exportar la tabla de tags de TIA Portal en formato .xlsx.",
                    filename,
                )
            )
            continue
        if export["duplicate_addresses"]:
            findings.append(
                _finding(
                    "tia-duplicate-addresses",
                    "error",
                    "Tags TIA",
                    f"Direcciones lógicas duplicadas en {filename}",
                    "; ".join(f"{d['address']} × {d['count']}" for d in export["duplicate_addresses"][:10]),
                    "Corrige las direcciones duplicadas en TIA/ASimon; dos variables no deben compartir la misma dirección física.",
                    f"{len(export['duplicate_addresses'])} dirección(es) repetida(s)",
                )
            )
        else:
            findings.append(
                _finding(
                    "tia-tags-ok",
                    "ok",
                    "Tags TIA",
                    f"Tabla de tags TIA sin direcciones duplicadas ({filename})",
                    f"{export['tags']} tags · {export['inputs']} entradas · {export['outputs']} salidas · {export['diagnostic_flags']} flags de diagnóstico.",
                    "No requiere acción.",
                )
            )
        if config_file and master.get("name") and export["paths"] and master["name"] not in export["paths"]:
            findings.append(
                _finding(
                    "tia-path-mismatch",
                    "warning",
                    "Tags TIA",
                    f"Path de tags distinto del maestro ({filename})",
                    f"El export usa {', '.join(export['paths'])} y el maestro se llama {master['name']}.",
                    "Comprueba que el Excel pertenece al mismo maestro/configuración.",
                )
            )

    severity_rank = {"error": 0, "warning": 1, "info": 2, "ok": 3}
    findings.sort(key=lambda f: (severity_rank.get(f["severity"], 9), f["category"], f["title"]))
    counts = Counter(f["severity"] for f in findings)
    return {
        "sources": [name for name, _raw in files],
        "workspace": workspace,
        "master": master,
        "circuits": circuits,
        "slaves": slaves,
        "tia_exports": tia_exports,
        "findings": findings,
        "summary": {
            "errors": counts.get("error", 0),
            "warnings": counts.get("warning", 0),
            "infos": counts.get("info", 0),
            "oks": counts.get("ok", 0),
            "slaves": len(slaves),
            "safety_slaves": sum(1 for s in slaves if s["safety"]),
            "circuits": len(circuits),
            "tia_tags": sum(e.get("tags", 0) for e in tia_exports),
        },
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
    }
