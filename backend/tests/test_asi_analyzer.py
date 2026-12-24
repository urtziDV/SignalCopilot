import gzip
import io
import json
import zipfile

from openpyxl import Workbook

from app.services.asi_analyzer import analyze_asi_files


def _ascfz_bytes() -> bytes:
    config = {
        "Configuration": {
            "Master|SafetyMonitor": {
                "CustomName": "806A1",
                "OrderNumber": "BWU-TEST",
                "Circuits": 2,
                "PowerSupply": {
                    "InternalCurrentSupply": {"MaxCurrent": [1000, 4000]},
                    "ExternalCurrentSupply": {"MaxCurrent": []},
                },
                "HideInactiveFieldbusErrors|02.00<!>02.38<HideInactiveFieldbusErrors>": True,
                "FieldbusInterface|FieldbusProfinet": {
                    "IPSetting": {"IPConfigType": "Static", "IPAddress": 3232261378, "Netmask": 4294967040, "Gateway": 3232261377},
                    "ProfinetName": "",
                },
                "ASi5Safety": {"MaximumSafetySlaves": 16, "MaximumStandardSlaves": 16},
            },
            "Slaves|02.00<+TC>02.00<>": [
                {
                    "0|02.00<+>02.00<>|ASi5StandardSlave": {
                        "Address": {"SlaveNumber": 1, "Circuit": 0, "Index": 1, "Type": "ASi5"},
                        "ManufacturerDeviceName": "DEV-A",
                        "MaxAsiCurrent": 700,
                        "MinAsiCurrent": 700,
                        "MaxAuxCurrent": 0,
                        "UseStandardInputsInSafetyConfiguration|02.00<!>02.06<ASi5StandardBitsInSafetyConfig>": True,
                    }
                },
                {
                    "1|02.00<+>02.00<>|ASi5StandardSlave": {
                        "Address": {"SlaveNumber": 1, "Circuit": 0, "Index": 2, "Type": "ASi5"},
                        "ManufacturerDeviceName": "DEV-B",
                        "MaxAsiCurrent": 700,
                        "MinAsiCurrent": 700,
                        "MaxAuxCurrent": 0,
                    }
                },
                {
                    "2|02.00<+>02.00<>|ASi5SafetySlave": {
                        "Address": {"SlaveNumber": 1, "Circuit": 1, "Index": 3, "Type": "ASi5"},
                        "ManufacturerDeviceName": "DEV-C",
                        "MaxAsiCurrent": 100,
                        "MinAsiCurrent": 100,
                        "MaxAuxCurrent": 0,
                    }
                },
            ],
        }
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("HardwareConfig.gz", gzip.compress(json.dumps(config).encode()))
    return buf.getvalue()


def _tia_xlsx_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "PLC Tags"
    ws.append(["Name", "Path", "Data Type", "Logical Address", "Comment", "Hmi Visible", "Hmi Accessible"])
    ws.append(["C1: Flags + Fault Det.: Error periférico", "806A1", "Bool", "%I1016.0", "", True, True])
    ws.append(["Señal A", "806A1", "Bool", "%I1051.0", "", True, True])
    ws.append(["Señal B", "806A1", "Bool", "%I1051.0", "", True, True])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_asi_analyzer_detects_configuration_issues_and_tia_duplicates():
    result = analyze_asi_files(
        [
            ("PS2214.ASCFZ", _ascfz_bytes()),
            ("tags.xlsx", _tia_xlsx_bytes()),
        ]
    )
    assert result["master"]["name"] == "806A1"
    assert result["master"]["ip_address"] == "192.168.101.2"
    assert result["master"]["order_number"] == "BWU-TEST"
    assert len(result["slaves"]) == 3
    assert result["summary"]["safety_slaves"] == 1
    assert result["circuits"][0]["current_ma"] == 1400
    assert result["circuits"][0]["current_pct"] == 140.0
    assert result["tia_exports"][0]["duplicate_addresses"][0]["address"] == "%I1051.0"

    ids = {f["id"] for f in result["findings"]}
    assert "duplicate-addresses" in ids
    assert "current-overload" in ids
    assert "hide-inactive-fieldbus-errors" in ids
    assert "standard-bits-in-safety" in ids
    assert "tia-duplicate-addresses" in ids
    assert result["summary"]["errors"] >= 2
    assert result["summary"]["warnings"] >= 2


def test_asi_analyzer_requires_ascfz():
    result = analyze_asi_files([("workspace.AS3WKS", b"<AsiMon3Workspace />")])
    assert result["master"] == {}
    assert result["summary"]["slaves"] == 0
    assert any(f["id"] == "missing-ascfz" and f["severity"] == "error" for f in result["findings"])
