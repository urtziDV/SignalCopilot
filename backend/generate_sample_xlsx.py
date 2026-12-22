from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

wb = Workbook()
ws = wb.active
ws.title = "Eplan_IO"

headers = [
    "Tag",
    "Dirección",
    "Tipo Señal",
    "Tipo Dato",
    "Descripción",
    "Armario",
    "Módulo",
    "Canal",
    "Hilo",
    "NO/NC",
    "Min",
    "Max",
    "Unidad",
]
ws.append(headers)
for col_idx in range(1, len(headers) + 1):
    cell = ws.cell(row=1, column=col_idx)
    cell.fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    cell.font = Font(color="FFFFFF", bold=True)

rows = [
    ["DI_EStop_Panel", "%I0.0", "DI", "BOOL", "Seta emergencia panel operador", "+A1", "DI16x24VDC_1", "CH0", "101", "NC", "", "", ""],
    ["DI_SafetyRelay", "%I0.1", "DI", "BOOL", "Relé seguridad barrera fotoeléctrica", "+A1", "DI16x24VDC_1", "CH1", "102", "NC", "", "", ""],
    ["DI_Thermal_Pump", "%I0.2", "DI", "BOOL", "Guardamotor bomba hidráulica", "+A1", "DI16x24VDC_1", "CH2", "103", "NC", "", "", ""],
    ["DI_Start_Cycle", "%I0.3", "DI", "BOOL", "Pulsador inicio ciclo", "+P1", "DI16x24VDC_1", "CH3", "104", "NO", "", "", ""],
    ["DI_Door_Closed", "%I0.4", "DI", "BOOL", "Final de carrera puerta cerrada", "+M1", "DI16x24VDC_1", "CH4", "105", "NO", "", "", ""],
    ["DI_Cyl_Ret", "%I0.5", "DI", "BOOL", "Cilindro prensa retraído", "+M1", "DI16x24VDC_1", "CH5", "106", "NO", "", "", ""],
    ["DI_Cyl_Ext", "%I0.6", "DI", "BOOL", "Cilindro prensa avanzado", "+M1", "DI16x24VDC_1", "CH6", "107", "NO", "", "", ""],
    ["DO_Pump_KM1", "%Q0.0", "DO", "BOOL", "Contactor bomba hidráulica", "+A1", "DQ16x24VDC_1", "CH0", "201", "NO", "", "", ""],
    ["DO_Cyl_YV1", "%Q0.1", "DO", "BOOL", "Electroválvula avance prensa", "+M1", "DQ16x24VDC_1", "CH1", "202", "NO", "", "", ""],
    ["DO_Beacon_OK", "%Q0.2", "DO", "BOOL", "Baliza verde ciclo OK", "+P1", "DQ16x24VDC_1", "CH2", "203", "NO", "", "", ""],
    ["AI_Press_Hyd", "%IW64", "AI", "INT", "Presión circuito hidráulico 4-20 mA", "+A1", "AI4xI_1", "CH0", "301", "NO", 0, 250, "bar"],
    ["AI_Temp_Oil", "%IW66", "AI", "INT", "Temperatura aceite depósito 4-20 mA", "+A1", "AI4xI_1", "CH1", "302", "NO", 0, 120, "°C"],
    ["AO_Prop_Flow", "%QW64", "AO", "INT", "Consigna válvula proporcional caudal", "+A1", "AQ2xI_1", "CH0", "401", "NO", 0, 100, "%"],
]
for r in rows:
    ws.append(r)

out = Path(__file__).resolve().parent / "samples" / "eplan_signals_example.xlsx"
out.parent.mkdir(parents=True, exist_ok=True)
wb.save(out)
print(f"Generated {out}")
