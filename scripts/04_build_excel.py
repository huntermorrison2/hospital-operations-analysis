"""
04_build_excel.py - Build excel/hospital_operations_workbook.xlsx with openpyxl.

Sheets
  About             purpose, sources, definitions, how to use
  Clean_Data        every clean appointment (from the v_appointments view) as a filterable Excel Table
  Admissions_Data   every clean inpatient stay with LOS and the 30-day readmission flag
  Dept_Summary      live COUNTIFS / SUMIFS formulas: no-show rate, clinic cancels, lost value, utilization
  Lead_Reminder     live no-show-rate matrix: lead-time band x reminder type (color scale)
  Monthly_Trend     live monthly scheduled / completed / no-show rate
  Inpatient_Summary live ALOS (AVERAGEIFS) and readmission rate by service line and disposition
  Data_Quality      cleaning log and post-load data-quality checks
"""
import csv
import sqlite3
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import ColorScaleRule, DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "build" / "hospital_ops.db"
OUT = ROOT / "excel" / "hospital_operations_workbook.xlsx"
OUT.parent.mkdir(parents=True, exist_ok=True)

con = sqlite3.connect(DB)
HEAD_FILL = PatternFill("solid", fgColor="1757AC")
HEAD_FONT = Font(bold=True, color="FFFFFF")
TITLE = Font(bold=True, size=14)
BOLD = Font(bold=True)
NOTE = Font(italic=True, color="666666", size=9)
THIN = Border(bottom=Side(style="thin", color="DDDDDD"))
PCT, INT, USD, DEC = "0.0%", "#,##0", "$#,##0", "0.00"

wb = Workbook()
wb.calculation.fullCalcOnLoad = True


def header_row(ws, row, labels, col=1):
    for j, lab in enumerate(labels):
        c = ws.cell(row=row, column=col + j, value=lab)
        c.fill, c.font = HEAD_FILL, HEAD_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def widths(ws, ws_widths):
    for i, w in enumerate(ws_widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


# ------------------------------------------------------------------ Clean_Data (appointments)
cd = wb.active
cd.title = "Clean_Data"
cols = ["appointment_id", "patient_id", "department_name", "scheduled_date", "year_month", "dow",
        "hour_band", "lead_time_days", "lead_band", "appointment_type", "reminder_type", "insurance_type", "age_band",
        "status", "is_held", "is_noshow", "is_completed", "visit_value"]
labels = ["Appointment ID", "Patient ID", "Department", "Scheduled Date", "Month", "Weekday",
          "Hour Band", "Lead Time Days", "Lead Band", "Appt Type", "Reminder", "Insurance Type", "Age Band", "Status",
          "Held", "No-show", "Completed", "Visit Value"]
rows = con.execute(f"""
    SELECT appointment_id, patient_id, department_name, scheduled_date, year_month, dow,
           SUBSTR(hour_band, 3), lead_time_days, CASE WHEN lead_time_days IS NULL THEN 'Unknown' ELSE SUBSTR(lead_band, 3) END,
           appointment_type, reminder_type, insurance_type, SUBSTR(age_band, 3), status, is_held, is_noshow, is_completed,
           visit_value
    FROM v_appointments ORDER BY scheduled_date, scheduled_time, appointment_id""").fetchall()
cd.append(labels)
for r in rows:
    r = list(r)
    r[3] = date.fromisoformat(r[3])
    cd.append(r)
N = len(rows) + 1
tab = Table(displayName="Appointments", ref=f"A1:{get_column_letter(len(cols))}{N}")
tab.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
cd.add_table(tab)
cd.freeze_panes = "A2"
for row in cd.iter_rows(min_row=2, min_col=4, max_col=4):
    row[0].number_format = "yyyy-mm-dd"
for row in cd.iter_rows(min_row=2, min_col=len(cols), max_col=len(cols)):
    row[0].number_format = USD
widths(cd, [13, 11, 18, 13, 9, 9, 14, 9, 11, 10, 10, 13, 9, 17, 7, 8, 10, 10])


def rng(col_name):
    j = cols.index(col_name) + 1
    L = get_column_letter(j)
    return f"Clean_Data!${L}$2:${L}${N}"


DEP, STAT, HELD, NS, COMP, VAL, LEADB, REM, MON = (rng(c) for c in (
    "department_name", "status", "is_held", "is_noshow", "is_completed", "visit_value", "lead_band", "reminder_type",
    "year_month"))

# ------------------------------------------------------------------ Admissions_Data
ad = wb.create_sheet("Admissions_Data")
acols = ["admission_id", "patient_id", "admit_date", "discharge_date", "los_days", "admit_source", "service_line",
         "discharge_disposition", "discharge_status", "insurance_type", "is_index_stay", "readmit_30d"]
alabels = ["Admission ID", "Patient ID", "Admit Date", "Discharge Date", "LOS Days", "Admit Source", "Service Line",
           "Discharge Disposition", "Discharge Status", "Insurance Type", "Index Stay", "Readmit 30d"]
arows = con.execute(f"SELECT {', '.join(acols)} FROM v_admissions ORDER BY admit_date, admission_id").fetchall()
ad.append(alabels)
for r in arows:
    r = list(r)
    r[2] = date.fromisoformat(r[2])
    r[3] = date.fromisoformat(r[3]) if r[3] else None
    ad.append(r)
AN = len(arows) + 1
t2 = Table(displayName="Admissions", ref=f"A1:{get_column_letter(len(acols))}{AN}")
t2.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
ad.add_table(t2)
ad.freeze_panes = "A2"
for row in ad.iter_rows(min_row=2, min_col=3, max_col=4):
    for c in row:
        c.number_format = "yyyy-mm-dd"
widths(ad, [13, 11, 12, 13, 9, 12, 18, 20, 15, 14, 10, 11])


def arng(col_name):
    L = get_column_letter(acols.index(col_name) + 1)
    return f"Admissions_Data!${L}$2:${L}${AN}"


A_SL, A_LOS, A_DS, A_IDX, A_RE, A_DISP = (arng(c) for c in (
    "service_line", "los_days", "discharge_status", "is_index_stay", "readmit_30d", "discharge_disposition"))

# ------------------------------------------------------------------ Dept_Summary
ds = wb.create_sheet("Dept_Summary")
ds["A1"], ds["A1"].font = "Department summary - no-shows, clinic cancellations, lost value and utilization", TITLE
ds["A2"] = ("Live formulas over Clean_Data. No-show rate = No-shows / Held (Completed + No-show + Late cancel). "
            "Capacity slots = clinic days x daily slot capacity (inputs from the departments table).")
ds["A2"].font = NOTE
hdr = ["Department", "Appointments", "Held", "No-shows", "No-show rate", "Clinic cancels", "Clinic cancel rate",
       "Completed visits", "Capacity slots (input)", "Utilization", "Assumed visit value (input)", "Lost value (no-shows)"]
header_row(ds, 4, hdr)
cap = con.execute("""
    WITH cdays AS (SELECT COUNT(DISTINCT scheduled_date) AS n FROM appointments)
    SELECT d.department_name, d.daily_slot_capacity * (SELECT n FROM cdays), d.avg_visit_value_usd
    FROM departments d ORDER BY d.department_name""").fetchall()
r0 = 5
for i, (name, slots, value) in enumerate(cap):
    r = r0 + i
    ds.cell(r, 1, name)
    ds.cell(r, 2, f'=COUNTIFS({DEP},$A{r})').number_format = INT
    ds.cell(r, 3, f'=SUMIFS({HELD},{DEP},$A{r})').number_format = INT
    ds.cell(r, 4, f'=SUMIFS({NS},{DEP},$A{r})').number_format = INT
    ds.cell(r, 5, f'=IFERROR(D{r}/C{r},0)').number_format = PCT
    ds.cell(r, 6, f'=COUNTIFS({DEP},$A{r},{STAT},"Clinic cancelled")').number_format = INT
    ds.cell(r, 7, f'=IFERROR(F{r}/B{r},0)').number_format = PCT
    ds.cell(r, 8, f'=SUMIFS({COMP},{DEP},$A{r})').number_format = INT
    ds.cell(r, 9, slots).number_format = INT
    ds.cell(r, 10, f'=IFERROR(H{r}/I{r},0)').number_format = PCT
    ds.cell(r, 11, value).number_format = USD
    ds.cell(r, 12, f'=D{r}*K{r}').number_format = USD
rl = r0 + len(cap) - 1
rt = rl + 1
ds.cell(rt, 1, "All departments").font = BOLD
for col, f in ((2, "SUM"), (3, "SUM"), (4, "SUM"), (6, "SUM"), (8, "SUM"), (9, "SUM"), (12, "SUM")):
    L = get_column_letter(col)
    c = ds.cell(rt, col, f"={f}({L}{r0}:{L}{rl})")
    c.font, c.number_format = BOLD, (USD if col == 12 else INT)
for col, (a, b) in ((5, ("D", "C")), (7, ("F", "B")), (10, ("H", "I"))):
    c = ds.cell(rt, col, f"=IFERROR({a}{rt}/{b}{rt},0)")
    c.font, c.number_format = BOLD, PCT
ds.conditional_formatting.add(f"E{r0}:E{rl}", DataBarRule(start_type="num", start_value=0, end_type="max", color="F47230"))
ds.conditional_formatting.add(f"G{r0}:G{rl}", DataBarRule(start_type="num", start_value=0, end_type="max", color="EE7FAC"))
ds.conditional_formatting.add(f"J{r0}:J{rl}", ColorScaleRule(start_type="min", start_color="F8D7D7", end_type="max", end_color="CDEBD3"))
ds.cell(rt + 2, 1, "Look-up: no-show rate for a department (INDEX/MATCH)").font = BOLD
ds.cell(rt + 3, 1, "Behavioral Health")
ds.cell(rt + 3, 2, f'=IFERROR(INDEX($E${r0}:$E${rl},MATCH(A{rt + 3},$A${r0}:$A${rl},0)),"not found")').number_format = PCT
ds.cell(rt + 4, 1, "Type a department name in A{} to look it up.".format(rt + 3)).font = NOTE
widths(ds, [20, 13, 11, 11, 12, 12, 12, 13, 14, 12, 15, 16])
ds.freeze_panes = "B5"

# ------------------------------------------------------------------ Lead_Reminder
lr = wb.create_sheet("Lead_Reminder")
lr["A1"], lr["A1"].font = "No-show rate by booking lead time and reminder type", TITLE
lr["A2"] = "Live formulas over Clean_Data (SUMIFS No-show / SUMIFS Held). Color scale: green = lower no-show rate."
lr["A2"].font = NOTE
bands = ["0-2 days", "3-7 days", "8-14 days", "15-30 days", "31-60 days", "61+ days"]
rems = ["None", "Call", "SMS"]
header_row(lr, 4, ["Lead band", "No reminder", "Phone call", "SMS", "All", "Held appts", "Share of held"])
for i, b in enumerate(bands):
    r = 5 + i
    lr.cell(r, 1, b)
    for j, m in enumerate(rems):
        lr.cell(r, 2 + j, f'=IFERROR(SUMIFS({NS},{LEADB},$A{r},{REM},"{m}")/SUMIFS({HELD},{LEADB},$A{r},{REM},"{m}"),"")').number_format = PCT
    lr.cell(r, 5, f'=IFERROR(SUMIFS({NS},{LEADB},$A{r})/SUMIFS({HELD},{LEADB},$A{r}),"")').number_format = PCT
    lr.cell(r, 6, f'=SUMIFS({HELD},{LEADB},$A{r})').number_format = INT
    lr.cell(r, 7, f'=IFERROR(F{r}/SUM($F$5:$F$10),0)').number_format = PCT
lr.conditional_formatting.add("B5:E10", ColorScaleRule(start_type="min", start_color="CDEBD3", mid_type="percentile", mid_value=50,
                                                       mid_color="FFF2CC", end_type="max", end_color="F8C9C9"))
lr.conditional_formatting.add("F5:F10", DataBarRule(start_type="num", start_value=0, end_type="max", color="257DE0"))
lr["A12"] = ("Reading the matrix: within every lead-time band, SMS-reminded visits no-show less often than visits with "
             "no reminder, so the reminder effect is not just a lead-time effect.")
lr["A12"].font = NOTE
widths(lr, [14, 13, 13, 13, 11, 12, 13])

# ------------------------------------------------------------------ Monthly_Trend
mt = wb.create_sheet("Monthly_Trend")
mt["A1"], mt["A1"].font = "Monthly appointment volume and no-show rate", TITLE
mt["A2"] = "Live formulas over Clean_Data. Month key = YYYY-MM text."
mt["A2"].font = NOTE
header_row(mt, 4, ["Month", "Scheduled", "Completed", "No-shows", "Held", "No-show rate", "Completed 3-mo avg"])
months = [m for (m,) in con.execute("SELECT DISTINCT year_month FROM v_appointments ORDER BY 1")]
for i, m in enumerate(months):
    r = 5 + i
    mt.cell(r, 1, m)
    mt.cell(r, 2, f'=COUNTIFS({MON},$A{r})').number_format = INT
    mt.cell(r, 3, f'=SUMIFS({COMP},{MON},$A{r})').number_format = INT
    mt.cell(r, 4, f'=SUMIFS({NS},{MON},$A{r})').number_format = INT
    mt.cell(r, 5, f'=SUMIFS({HELD},{MON},$A{r})').number_format = INT
    mt.cell(r, 6, f'=IFERROR(D{r}/E{r},0)').number_format = PCT
    mt.cell(r, 7, f'=AVERAGE(C{max(5, r - 2)}:C{r})' if i >= 2 else "").number_format = INT
ml = 4 + len(months)
mt.conditional_formatting.add(f"C5:C{ml}", DataBarRule(start_type="num", start_value=0, end_type="max", color="257DE0"))
mt.conditional_formatting.add(f"F5:F{ml}", ColorScaleRule(start_type="min", start_color="CDEBD3", end_type="max", end_color="F8C9C9"))
widths(mt, [10, 12, 12, 11, 11, 13, 17])
mt.freeze_panes = "A5"

# ------------------------------------------------------------------ Inpatient_Summary
ip = wb.create_sheet("Inpatient_Summary")
ip["A1"], ip["A1"].font = "Inpatient length of stay and 30-day unplanned readmissions", TITLE
ip["A2"] = ("Live formulas over Admissions_Data. ALOS = AVERAGEIFS over discharged stays. Readmission rate = readmissions / "
            "eligible index stays (alive, not transferred, discharged by 2026-10-31).")
ip["A2"].font = NOTE
header_row(ip, 4, ["Service line", "Discharges", "ALOS (days)", "Patient days", "Index stays", "Readmissions", "Readmit rate"])
sls = [s for (s,) in con.execute("SELECT DISTINCT service_line FROM admissions ORDER BY 1")]
for i, s in enumerate(sls):
    r = 5 + i
    ip.cell(r, 1, s)
    ip.cell(r, 2, f'=COUNTIFS({A_SL},$A{r},{A_DS},"Discharged")').number_format = INT
    ip.cell(r, 3, f'=IFERROR(AVERAGEIFS({A_LOS},{A_SL},$A{r},{A_DS},"Discharged"),0)').number_format = DEC
    ip.cell(r, 4, f'=SUMIFS({A_LOS},{A_SL},$A{r})').number_format = INT
    ip.cell(r, 5, f'=SUMIFS({A_IDX},{A_SL},$A{r})').number_format = INT
    ip.cell(r, 6, f'=SUMIFS({A_RE},{A_SL},$A{r})').number_format = INT
    ip.cell(r, 7, f'=IFERROR(F{r}/E{r},0)').number_format = PCT
il = 4 + len(sls)
it = il + 1
ip.cell(it, 1, "All service lines").font = BOLD
for col in (2, 4, 5, 6):
    L = get_column_letter(col)
    ip.cell(it, col, f"=SUM({L}5:{L}{il})").number_format = INT
ip.cell(it, 3, f'=IFERROR(D{it}/B{it},0)').number_format = DEC
ip.cell(it, 7, f'=IFERROR(F{it}/E{it},0)').number_format = PCT
ip.conditional_formatting.add(f"C5:C{il}", DataBarRule(start_type="num", start_value=0, end_type="max", color="00B894"))
ip.conditional_formatting.add(f"G5:G{il}", ColorScaleRule(start_type="min", start_color="CDEBD3", end_type="max", end_color="F8C9C9"))
r = it + 3
header_row(ip, r, ["Discharge disposition", "Index stays", "Readmissions", "Readmit rate"])
disps = ["Home", "Home Health", "SNF", "Rehab", "Left AMA"]
for i, dsp in enumerate(disps):
    rr = r + 1 + i
    ip.cell(rr, 1, dsp)
    ip.cell(rr, 2, f'=SUMIFS({A_IDX},{A_DISP},$A{rr})').number_format = INT
    ip.cell(rr, 3, f'=SUMIFS({A_RE},{A_DISP},$A{rr})').number_format = INT
    ip.cell(rr, 4, f'=IFERROR(C{rr}/B{rr},0)').number_format = PCT
ip.conditional_formatting.add(f"D{r + 1}:D{r + len(disps)}", ColorScaleRule(start_type="min", start_color="CDEBD3", end_type="max",
                                                                          end_color="F8C9C9"))
widths(ip, [22, 12, 12, 13, 12, 13, 12])

# ------------------------------------------------------------------ Data_Quality
dq = wb.create_sheet("Data_Quality")
dq["A1"], dq["A1"].font = "Data quality - cleaning log and post-load checks", TITLE
dq["A2"] = "Generated from data/cleaning_log.csv (scripts/02_clean_data.py) and sql/results/00_data_quality_checks.csv."
dq["A2"].font = NOTE
header_row(dq, 4, ["Table", "Cleaning rule", "Rows affected"])
with open(ROOT / "data" / "cleaning_log.csv", newline="", encoding="utf-8") as f:
    log = list(csv.DictReader(f))
for i, row in enumerate(log):
    r = 5 + i
    dq.cell(r, 1, row["table"])
    dq.cell(r, 2, row["rule"])
    dq.cell(r, 3, int(row["rows_affected"])).number_format = INT
r = 5 + len(log) + 2
header_row(dq, r, ["Check", "Issue rows", "Expectation", "Status"])
with open(ROOT / "sql" / "results" / "00_data_quality_checks.csv", newline="", encoding="utf-8") as f:
    checks = list(csv.DictReader(f))
for i, row in enumerate(checks):
    rr = r + 1 + i
    dq.cell(rr, 1, row["check_name"])
    dq.cell(rr, 2, int(row["issue_rows"])).number_format = INT
    dq.cell(rr, 3, row["expectation"])
    c = dq.cell(rr, 4, row["status"])
    c.font = Font(bold=True, color="006C10" if row["status"] == "PASS" else "666666")
widths(dq, [55, 95, 14, 10])
for row in dq.iter_rows(min_row=5):
    for c in row:
        c.alignment = Alignment(wrap_text=False, vertical="top")

# ------------------------------------------------------------------ About (first sheet)
ab = wb.create_sheet("About", 0)
lines = [
    ("Hospital Patient & Operations Analytics - Riverbend Community Hospital (fictional)", TITLE),
    ("Portfolio project by Hunter Morrison. All data is synthetic, generated by scripts/01_generate_data.py.", NOTE),
    ("", None),
    ("Purpose", BOLD),
    ("Find where outpatient capacity is lost (no-shows, late and clinic cancellations), what drives it, and which inpatient "
     "service lines drive length of stay and 30-day readmissions.", None),
    ("", None),
    ("Sources", BOLD),
    (f"Clean_Data: {len(rows):,} outpatient appointments scheduled 2025-01-02 to 2026-11-30 (all of them, one row each; "
     "provider ID and other source columns are in data/clean/ to keep the workbook small).", None),
    (f"Admissions_Data: {len(arows):,} inpatient stays admitted 2025-01-01 to 2026-11-30.", None),
    ("Both come from the cleaned tables in data/clean/ via the SQLite views v_appointments and v_admissions (sql/01_schema.sql).", None),
    ("", None),
    ("Definitions", BOLD),
    ("Held appointment = still on the schedule inside 24 hours of the visit (Completed, No-show or Late cancel).", None),
    ("No-show rate = No-shows / Held appointments.", None),
    ("Utilization = Completed visits / (clinic days x daily slot capacity). Target 85%.", None),
    ("Visit value = an ASSUMED average expected net revenue per completed visit by department; used only to size lost capacity.", None),
    ("30-day readmission = next admission is unplanned (not Elective) and starts 0-30 days after an eligible discharge.", None),
    ("", None),
    ("How to use", BOLD),
    ("Summary sheets use live formulas (COUNTIFS, SUMIFS, AVERAGEIFS, IFERROR, INDEX/MATCH) that point at Clean_Data and "
     "Admissions_Data, so filtering or editing data rows and recalculating updates them.", None),
    ("Grey 'input' columns on Dept_Summary (capacity slots, assumed visit value) can be changed to run what-if scenarios.", None),
    ("Use the Table filters on Clean_Data to drill into a department, month or reminder type.", None),
]
for i, (t, font) in enumerate(lines, 1):
    c = ab.cell(i, 1, t)
    if font:
        c.font = font
    c.alignment = Alignment(wrap_text=True, vertical="top")
ab.column_dimensions["A"].width = 120
for col in ("I", "K"):
    for rr in range(r0, rl + 1):
        ds[f"{col}{rr}"].fill = PatternFill("solid", fgColor="EFEFEF")

wb.save(OUT)
print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1e6:.2f} MB)")
