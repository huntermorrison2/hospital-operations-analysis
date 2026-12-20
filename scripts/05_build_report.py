"""
05_build_report.py - Fill the findings & recommendations report from the SQL results
(sql/results/*.csv, via metrics.py) and write:
    report/findings_and_recommendations.md
    report/findings_and_recommendations.html   (inline SVG charts)
    report/findings_and_recommendations.pdf    (headless Chrome)
It also refreshes the "Key findings" and "Recommendations" sections of README.md
(between marker comments) so the README always quotes the generated report.
"""
import html
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from metrics import key_numbers, findings, recommendations, load, pct, pts, num, money  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REP = ROOT / "report"
REP.mkdir(parents=True, exist_ok=True)
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

k = key_numbers()
F = findings(k)
R = recommendations(k)
r1, r2, r3 = k["r1"], k["r2"], k["r3"]
yoy25, yoy26 = k["yoy"][2025], k["yoy"][2026]
los = k["los_dist"]
long_share = los["8-14 days"]["share"] + los["15+ days"]["share"]
long_days = los["8-14 days"]["share_of_patient_days"] + los["15+ days"]["share_of_patient_days"]
alos_top = k["alos"][0]
lost_late = k["lost_all"]["late_cancel_value_usd"]
mix = k["mix"]
months = 23
DAYS = {"Mon": "Monday", "Tue": "Tuesday", "Wed": "Wednesday", "Thu": "Thursday", "Fri": "Friday"}
util_rows = k["util"]
all_overbooked = all(r["appointments_booked"] > r["capacity_slots"] for r in util_rows)
n_dq = len(load("00_data_quality_checks"))
n_q = len(list((ROOT / "sql" / "results").glob("q*.csv")))

exec_summary = [
    f"No-shows are the largest source of lost outpatient capacity: {pct(k['noshow_rate'])} of held appointments "
    f"({num(k['no_shows'])} visits), about {money(k['lost_all']['noshow_value_usd'])} in visit value over {months} months "
    f"({money(k['lost_all']['noshow_value_annualized_usd'])} a year at assumed visit values). Clinics complete "
    f"{pct(k['util_overall'])} of slot capacity against an 85% target.",
    f"The strongest controllable drivers are booking lead time and reminders: no-shows rise from "
    f"{pct(k['lead']['0-2 days']['no_show_rate'])} (booked 0-2 days out) to {pct(k['lead']['61+ days']['no_show_rate'])} "
    f"(61+ days), and visits booked 15+ days out with no reminder no-show at {pct(r1['rate_no_reminder_15plus'])} vs "
    f"{pct(r1['rate_sms_15plus'])} with SMS.",
    f"Orthopedics cancels {pct(r2['ortho_clinic_cancel_rate'])} of its own appointments ({r2['ratio']:.1f}x other "
    f"departments); two surgeons account for {pct(r2['top2_provider_share'], 0)} of them - a template problem, not a demand problem.",
    f"Inpatient 30-day unplanned readmissions run at {pct(k['ip']['readmit_rate'])}; {r3['target_service_lines']} together "
    f"produced {num(r3['readmissions'])} readmissions ({pct(r3['combined_readmit_rate'])} of their index stays).",
]

# (title, finding text, why it matters)
report_findings = [
    ("No-show rate", F[0],
     "A held slot that ends in a no-show cannot be refilled, so it is pure lost capacity: staff and rooms are paid for, the "
     "visit is not billed, and the patient's care is delayed."),
    ("Lead time", F[1],
     "Long waits are an access problem in their own right, and the longer a slot sits on the calendar the more likely the "
     "patient's situation changes or the visit is forgotten."),
    ("Reminders", F[2] + f" The gap holds inside every lead-time band (see sql/results/q08_reminder_by_lead_time.csv). As SMS "
     f"coverage of bookings made 2+ days out rose from {pct(yoy25['sms_share_of_2plus_day_bookings'], 0)} (Jan-Nov 2025) to "
     f"{pct(yoy26['sms_share_of_2plus_day_bookings'], 0)} (Jan-Nov 2026), the no-show rate fell from "
     f"{pct(yoy25['no_show_rate'])} to {pct(yoy26['no_show_rate'])}.",
     "Reminders are cheap, already deployed for part of the schedule, and the effect is consistent across lead times - the "
     "fastest lever available."),
    ("When visits are scheduled",
     f"Mondays ({pct(k['dow']['Mon']['no_show_rate'])}) and slots before 9 AM ({pct(k['hour']['Before 9 AM']['no_show_rate'])}) "
     f"have the highest no-show rates, versus {pct(k['dow_best']['no_show_rate'])} on {DAYS[k['dow_best']['weekday']]}s and "
     f"{pct(k['hour']['9-11 AM']['no_show_rate'])} for 9-11 AM slots.",
     "Targeted overbooking or waitlist backfill can be concentrated on the specific sessions where slots are most likely to go empty."),
    ("Access barriers",
     f"No-show rates are highest for patients aged 18-25 ({pct(k['age']['18-25']['no_show_rate'])}) and 26-34 "
     f"({pct(k['age']['26-34']['no_show_rate'])}), for self-pay ({pct(k['ins']['Self-pay']['no_show_rate'])}) and Medicaid "
     f"({pct(k['ins']['Medicaid']['no_show_rate'])}) coverage versus Medicare ({pct(k['ins']['Medicare']['no_show_rate'])}), "
     f"and for patients living 30+ miles away ({pct(k['dist']['30+ mi']['no_show_rate'])} vs "
     f"{pct(k['dist']['Under 5 mi']['no_show_rate'])} under 5 miles).",
     "These are signals of access barriers - transportation, hourly jobs without paid leave, coverage churn - rather than "
     "patient fault. They point to telehealth options, evening slots and transportation help, not penalties."),
    ("Capacity and lost value",
     f"Slot utilization is {pct(k['util_overall'])} overall versus an 85% target, from {pct(k['util_low']['utilization'])} in "
     f"{k['util_low']['department_name']} to {pct(k['util_high']['utilization'])} in {k['util_high']['department_name']}. "
     f"No-shows forgo about {money(k['lost_all']['noshow_value_usd'])} of visit value and late cancellations another "
     f"{money(lost_late)} over the period.",
     ("Every department already books more appointments than it has slots, so the gap to target is lost to no-shows and "
      "cancellations - recovering slots is cheaper than adding capacity." if all_overbooked else
      "Much of the gap to target is lost to no-shows and cancellations - recovering slots is cheaper than adding capacity.")),
    ("Clinic-initiated cancellations", F[3],
     "Clinic cancellations push patients to the back of a long queue and erode trust; when they cluster on two providers the "
     "fix is the template and OR-block process, not more staff."),
    ("Inpatient length of stay",
     f"Average length of stay is {k['ip']['alos_days']:.2f} days across {num(k['ip']['discharges'])} discharges; "
     f"{alos_top['service_line']} is longest at {alos_top['alos_days']:.1f} days. Stays of 8+ days are "
     f"{pct(long_share)} of discharges but {pct(long_days)} of patient days.",
     "The long tail drives bed occupancy; discharge-planning effort is best spent on the small number of long stays."),
    ("Readmissions", F[4],
     "Readmissions are costly, often preventable with better transitions of care, and are tracked by payers; the "
     "concentration in two service lines and in SNF discharges makes a targeted program feasible."),
]


# ------------------------------------------------------------------ simple inline SVG bar charts
def svg_hbar(title, rows, fmt, ref=None, ref_label=""):
    W, row_h, left, right, top = 640, 24, 150, 70, 26
    H = top + row_h * len(rows) + 22
    mx = max([v for _, v in rows] + ([ref] if ref else []))
    sc = (W - left - right) / mx
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="{html.escape(title)}" '
           f'style="max-width:{W}px;font-family:system-ui,sans-serif">',
           f'<text x="0" y="14" font-size="13" font-weight="600" fill="#191919">{html.escape(title)}</text>']
    for i, (lab, v) in enumerate(rows):
        y = top + i * row_h
        out.append(f'<text x="{left - 8}" y="{y + 15}" font-size="12" text-anchor="end" fill="#191919">{html.escape(lab)}</text>')
        out.append(f'<rect x="{left}" y="{y + 3}" width="{v * sc:.1f}" height="16" rx="3" fill="#257de0"/>')
        out.append(f'<text x="{left + v * sc + 6:.1f}" y="{y + 15}" font-size="12" fill="#191919">{fmt(v)}</text>')
    if ref:
        x = left + ref * sc
        out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{top - 2}" y2="{H - 18}" stroke="#666" stroke-dasharray="5 4"/>')
        out.append(f'<text x="{x + 4:.1f}" y="{H - 6}" font-size="11" fill="#666">{html.escape(ref_label)} {fmt(ref)}</text>')
    out.append("</svg>")
    return "\n".join(out)


depts = load("q03_noshow_by_department")
leads = load("q06_noshow_by_lead_time")
svgs = [
    svg_hbar("No-show rate by department", [(r["department_name"], r["no_show_rate"]) for r in depts], pct,
             k["noshow_rate"], "All"),
    svg_hbar("No-show rate by booking lead time", [(r["lead_time_band"], r["no_show_rate"]) for r in leads], pct),
    svg_hbar("30-day readmission rate by service line", [(r["service_line"], r["readmit_rate"]) for r in k["readmit_sl"]], pct,
             k["ip"]["readmit_rate"], "Hospital"),
]

limitations = [
    "All data is synthetic, generated by scripts/01_generate_data.py with planted patterns; magnitudes illustrate the method "
    "and are not benchmarks for any real hospital.",
    "Visit values are assumptions (average expected net revenue per completed visit by department), so dollar figures are "
    "order-of-magnitude sizing, not a revenue forecast.",
    "Reminder, age, insurance and distance comparisons are observational. Reminder impact is estimated within lead-time bands, "
    "but other differences between reminded and non-reminded patients may remain - a pilot with a control group should confirm it.",
    "Insurance type is the patient's current coverage applied to all visits; real data would use coverage at the date of service.",
    "Readmissions are all-cause and unplanned (non-elective), observed only within this hospital; readmissions elsewhere are "
    "not visible. The 15% readmission reduction in Recommendation 3 is an assumption to be validated.",
    "Utilization uses a fixed daily slot capacity per department; real templates vary by provider and session.",
]

data_method = [
    f"Sources (synthetic): {num(k['appointments'])} outpatient appointments for {num(k['unique_patients'])} patients across "
    f"10 departments ({k['first_date']} to {k['last_date']}, {k['clinic_days']} clinic days), and {num(k['ip']['admissions'])} "
    f"inpatient admissions, exported with realistic quality problems.",
    "Cleaning (Python, scripts/02_clean_data.py): removed exact and near-duplicate rows and stale 'Scheduled' snapshots, "
    "test patients and future appointments; standardized department, payer, status, reminder and disposition aliases; "
    "unified three date formats; nulled impossible values (birth years implying age > 110, booking after the visit, "
    "discharge before admission). Every rule and row count is in data/cleaning_log.md.",
    f"Analysis (SQLite): {n_dq} post-load data-quality checks, then {n_q} commented business questions in sql/03_analysis.sql using "
    "joins, CTEs, CASE, and window functions (LEAD for readmissions, RANK, moving averages, LAG for year-over-year).",
    "Delivery: Excel workbook with live COUNTIFS/SUMIFS/AVERAGEIFS summaries, an interactive HTML dashboard, and this report. "
    "All numbers here are generated from the SQL results.",
]

problem = ("Riverbend Community Hospital (fictional) runs ten outpatient departments and an inpatient unit. Leadership "
           "wants to improve scheduling, reduce missed appointments and understand utilization: how many visits are "
           "lost, why, where to act first, and what that is worth. On the inpatient side, the questions are which service "
           "lines drive length of stay and 30-day readmissions.")

# ------------------------------------------------------------------ markdown
md = ["# Findings and Recommendations: Outpatient Access and Inpatient Operations", "",
      f"Riverbend Community Hospital (fictional) · Prepared by Hunter Morrison · Data as of 2026-11-30 · Synthetic data", "",
      "## Executive summary", ""]
md += [f"- {b}" for b in exec_summary]
md += ["", f"Three recommendations below are sized from the data: about {num(r1['noshows_avoided_per_year'])} fewer no-shows "
       f"a year from SMS reminders, about {num(r2['excess_cancels_per_year'])} fewer clinic cancellations a year in Orthopedics, "
       f"and about {num(r3['readmissions_avoided_per_year'])} avoided readmissions a year from post-discharge follow-up.", "",
       "## Business problem", "", problem, "", "## Data and method", ""]
md += [f"- {b}" for b in data_method]
md += ["", "## Findings", ""]
for i, (t, txt, why) in enumerate(report_findings, 1):
    md += [f"**{i}. {t}.** {txt}", "", f"*Why it matters:* {why}", ""]
md += ["## Recommendations", ""]
for i, rec in enumerate(R, 1):
    md += [f"### {i}. {rec['title']}", "",
           f"- **Action:** {rec['action']}", f"- **Owner:** {rec['owner']}",
           f"- **Expected impact:** {rec['impact']}", f"- **Arithmetic:** {rec['math']}", f"- **KPI to track:** {rec['kpi']}", ""]
md += ["## Limitations", ""] + [f"- {b}" for b in limitations] + [""]
(REP / "findings_and_recommendations.md").write_text("\n".join(md), encoding="utf-8")

# ------------------------------------------------------------------ html
e = html.escape
H = ["<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>",
     "<title>Findings and Recommendations - Riverbend Community Hospital (synthetic)</title>",
     "<style>body{font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;color:#191919;max-width:760px;margin:32px auto;"
     "padding:0 20px;line-height:1.5;font-size:14.5px}h1{font-size:24px;line-height:1.25;margin:0 0 4px}h2{font-size:18px;"
     "margin:26px 0 8px;border-bottom:1px solid #e7e7e7;padding-bottom:4px}h3{font-size:15px;margin:18px 0 6px}"
     ".meta{color:#666;font-size:13px;margin-bottom:12px}.why{color:#444}.charts svg{display:block;margin:14px 0}"
     "li{margin:3px 0}.math{font-family:ui-monospace,Menlo,monospace;font-size:12.5px;color:#333}"
     "@media print{body{margin:0 auto;font-size:12.5px}h2{break-after:avoid}.rec{break-inside:avoid}}</style></head><body>",
     "<h1>Findings and Recommendations: Outpatient Access and Inpatient Operations</h1>",
     "<div class='meta'>Riverbend Community Hospital (fictional) · Prepared by Hunter Morrison · Data as of 2026-11-30 · "
     "Synthetic data generated for a portfolio project</div>",
     "<h2>Executive summary</h2><ul>"] + [f"<li>{e(b)}</li>" for b in exec_summary] + ["</ul>",
     f"<p>{e(md[md.index('## Business problem') - 2])}</p>",
     "<h2>Business problem</h2>", f"<p>{e(problem)}</p>", "<h2>Data and method</h2><ul>"] + \
    [f"<li>{e(b)}</li>" for b in data_method] + ["</ul>", "<h2>Findings</h2>"]
for i, (t, txt, why) in enumerate(report_findings, 1):
    H.append(f"<p><b>{i}. {e(t)}.</b> {e(txt)}<br><span class='why'><i>Why it matters:</i> {e(why)}</span></p>")
    if i == 2:
        H.append("<div class='charts'>" + svgs[0] + svgs[1] + "</div>")
    if i == len(report_findings):
        H.append("<div class='charts'>" + svgs[2] + "</div>")
H.append("<h2>Recommendations</h2>")
for i, rec in enumerate(R, 1):
    H.append(f"<div class='rec'><h3>{i}. {e(rec['title'])}</h3><ul>"
             f"<li><b>Action:</b> {e(rec['action'])}</li><li><b>Owner:</b> {e(rec['owner'])}</li>"
             f"<li><b>Expected impact:</b> {e(rec['impact'])}</li><li><b>Arithmetic:</b> <span class='math'>{e(rec['math'])}</span></li>"
             f"<li><b>KPI to track:</b> {e(rec['kpi'])}</li></ul></div>")
H += ["<h2>Limitations</h2><ul>"] + [f"<li>{e(b)}</li>" for b in limitations] + ["</ul>",
      "<p class='meta'>Source code and SQL: github.com/huntermorrison2/hospital-operations-analysis</p></body></html>"]
html_path = REP / "findings_and_recommendations.html"
html_path.write_text("\n".join(H), encoding="utf-8")

pdf_path = REP / "findings_and_recommendations.pdf"
subprocess.run([CHROME, "--headless=new", "--disable-gpu", f"--print-to-pdf={pdf_path}", "--no-pdf-header-footer",
                html_path.as_uri()], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print(f"wrote report/*.md, *.html, *.pdf ({pdf_path.stat().st_size / 1024:.0f} KB)")

# ------------------------------------------------------------------ README sections (copied from the report)
readme = ROOT / "README.md"
if readme.exists():
    text = readme.read_text(encoding="utf-8")
    kf = "\n".join([f"- {b}" for b in exec_summary] + [""] +
                   [f"{i}. **{t}.** {txt}" for i, (t, txt, _) in enumerate(report_findings, 1)])
    recs = "\n".join(f"{i}. **{rec['title']}.** {rec['action']} *Impact:* {rec['impact']}" for i, rec in enumerate(R, 1))
    for tag, body in (("KEY_FINDINGS", kf), ("RECOMMENDATIONS", recs)):
        text = re.sub(rf"(<!-- {tag}:START -->\n).*?(\n<!-- {tag}:END -->)", lambda m: m.group(1) + body + m.group(2),
                      text, flags=re.S)
    readme.write_text(text, encoding="utf-8")
    print("README.md key findings and recommendations refreshed from the report")
