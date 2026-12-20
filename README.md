# Hospital Patient & Operations Analytics

Where a community hospital loses outpatient capacity to no-shows and cancellations, what drives it, and which
inpatient service lines drive length of stay and 30-day readmissions. Built end to end with Python, SQL (SQLite),
Excel and an interactive HTML dashboard on synthetic data for a fictional hospital.

[![Dashboard screenshot](images/dashboard.png)](https://huntermorrison2.github.io/hospital-operations-analysis/)

**Live dashboard:** https://huntermorrison2.github.io/hospital-operations-analysis/
· **Report:** [findings_and_recommendations.pdf](report/findings_and_recommendations.pdf)
· **Workbook:** [hospital_operations_workbook.xlsx](excel/hospital_operations_workbook.xlsx)

## Business problem

Riverbend Community Hospital (fictional) runs ten outpatient departments - Primary Care, Cardiology, Orthopedics,
Behavioral Health, Pediatrics, Dermatology, OB/GYN, Imaging, Physical Therapy and Gastroenterology - plus an
inpatient unit. Leadership wants to improve scheduling, reduce missed appointments and understand utilization:

- How many appointments end in a no-show, late cancellation or clinic cancellation, and what is that capacity worth?
- What drives no-shows (department, lead time, reminders, day and time, patient access barriers)?
- How full are the clinics against their slot capacity?
- On the inpatient side, which service lines drive length of stay and 30-day readmissions?

## Key findings

<!-- KEY_FINDINGS:START -->
- No-shows are the largest source of lost outpatient capacity: 17.4% of held appointments (7,693 visits), about $1.49M in visit value over 23 months ($776K a year at assumed visit values). Clinics complete 71.2% of slot capacity against an 85% target.
- The strongest controllable drivers are booking lead time and reminders: no-shows rise from 9.5% (booked 0-2 days out) to 25.5% (61+ days), and visits booked 15+ days out with no reminder no-show at 25.5% vs 16.9% with SMS.
- Orthopedics cancels 6.8% of its own appointments (3.6x other departments); two surgeons account for 69% of them - a template problem, not a demand problem.
- Inpatient 30-day unplanned readmissions run at 12.1%; Cardiology + Pulmonary together produced 233 readmissions (20.1% of their index stays).

1. **No-show rate.** The overall no-show rate is 17.4% (7,693 no-shows across 44,166 held appointments). Behavioral Health is highest at 27.1%, 9.7 pts above the hospital rate; Imaging is lowest at 10.6%.
2. **Lead time.** No-shows climb steadily with lead time: 9.5% for visits booked 0-2 days out versus 25.5% for visits booked 61+ days out. 59% of appointments are booked more than 14 days ahead.
3. **Reminders.** For appointments booked 15+ days out, SMS-reminded visits no-show at 16.9% versus 25.5% with no reminder - yet 9,969 of these appointments (34%) received no reminder at all. The gap holds inside every lead-time band (see sql/results/q08_reminder_by_lead_time.csv). As SMS coverage of bookings made 2+ days out rose from 37% (Jan-Nov 2025) to 54% (Jan-Nov 2026), the no-show rate fell from 18.1% to 16.8%.
4. **When visits are scheduled.** Mondays (19.8%) and slots before 9 AM (20.3%) have the highest no-show rates, versus 15.7% on Wednesdays and 17.0% for 9-11 AM slots.
5. **Access barriers.** No-show rates are highest for patients aged 18-25 (25.5%) and 26-34 (23.6%), for self-pay (25.7%) and Medicaid (23.2%) coverage versus Medicare (12.3%), and for patients living 30+ miles away (21.0% vs 16.2% under 5 miles).
6. **Capacity and lost value.** Slot utilization is 71.2% overall versus an 85% target, from 60.8% in Behavioral Health to 80.7% in Imaging. No-shows forgo about $1.49M of visit value and late cancellations another $410K over the period.
7. **Clinic-initiated cancellations.** Orthopedics has a clinic-initiated cancellation rate of 6.8%, 3.6x the 1.9% seen in other departments; two surgeons account for 69% of those cancellations.
8. **Inpatient length of stay.** Average length of stay is 4.33 days across 4,243 discharges; Behavioral Health is longest at 8.0 days. Stays of 8+ days are 11.5% of discharges but 29.1% of patient days.
9. **Readmissions.** The 30-day unplanned readmission rate is 12.1%. Cardiology (21.0%) and Pulmonary (18.9%) run well above it, as do discharges to a skilled nursing facility (20.2%).
<!-- KEY_FINDINGS:END -->

## Recommendations

<!-- RECOMMENDATIONS:START -->
1. **Send SMS reminders to every appointment booked more than 14 days out.** Make SMS (with a reply-to-confirm or reschedule link) the default for all visits booked 15+ days ahead, with a second touch 48 hours before the visit; keep phone calls for patients who opt out of text. *Impact:* 9,969 appointments booked 15+ days out had no reminder. Applying the SMS-vs-no-reminder gap within each lead-time band to their held appointments avoids about 732 no-shows over 23 months = 382 per year (x 12/23), worth about $81K per year at each department's assumed visit value.
2. **Fix Orthopedics provider templates and backfill bumped slots from a waitlist.** Publish OR block schedules before clinic templates open (6-8 weeks out), stop booking clinic sessions that overlap tentative OR time for the two surgeons driving cancellations, and offer freed slots to a waitlist automatically. *Impact:* Orthopedics cancels 6.8% of its own appointments vs 1.9% elsewhere. Bringing it to the hospital norm removes about 118 clinic cancellations per year (4,582 appointments x 4.9 pts x 12/23), protecting about $31K in visit value per year.
3. **Post-discharge follow-up program for Cardiology + Pulmonary.** Call every patient within 48 hours of discharge, book a clinic follow-up within 7 days before the patient leaves, and add a medication reconciliation and SNF hand-off checklist for these lines. *Impact:* These two lines produced 233 readmissions from 1,158 index stays (20.1% vs 12.1% hospital-wide), about 127 per year. Assuming the program prevents 15% of them: about 19 readmissions and 92 bed-days avoided per year.
<!-- RECOMMENDATIONS:END -->

Full arithmetic, owners and KPIs for each recommendation are in the
[report](report/findings_and_recommendations.md).

## Dataset

All data is **synthetic** - generated by [`scripts/01_generate_data.py`](scripts/01_generate_data.py) with a fixed
random seed. Riverbend Community Hospital, its providers and patients are fictional; no real patient or employer
data is used. Payer names (Medicare, Medicaid, BCBS, Aetna, UnitedHealthcare, Cigna, Humana) are used only as
insurance categories.

| Table | Rows (clean) | Grain |
|---|---:|---|
| appointments (2 yearly files) | ~50,300 | one scheduled outpatient appointment, Jan 2025 - Nov 2026 |
| admissions | ~4,300 | one inpatient stay |
| patients | ~15,250 | one patient |
| departments / providers | 10 / 37 | reference tables |

The raw exports deliberately include the problems real scheduling and ADT extracts have: exact duplicates,
stale "Scheduled" snapshot rows, casing and alias variants ("Cardio", " pediatrics", "No Show", "UHC",
" bcbs "), three date formats, test patients, future appointments past the extract date, missing values,
booking dates after the visit, birth years implying age > 110 and discharge dates before admission. Every
cleaning rule and the rows it touched are logged in [`data/cleaning_log.md`](data/cleaning_log.md).
Column definitions: [`data/data_dictionary.md`](data/data_dictionary.md).

Planted patterns are kept realistic (a 17% no-show rate, not a cartoonish gap) and represent **access barriers**
- long waits, transportation distance, coverage churn, inflexible work hours - rather than patient blame.

## Tools

**I'm proficient in every tool used in this project** - Python, SQL, Excel, HTML/JavaScript and Power BI - and can walk through any step of it, from the data-cleaning rules to each SQL query, Excel formula and dashboard calculation.

| Tool | How it was used |
|---|---|
| Python 3 (stdlib) | Synthetic data generation, cleaning pipeline with a logged rule set, SQL runner, report builder |
| SQLite / SQL | Schema, 17 post-load data-quality checks, 29 business questions with joins, CTEs, CASE, window functions (LEAD, LAG, RANK, moving averages) |
| Excel (openpyxl) | Workbook with a filterable data table and live COUNTIFS / SUMIFS / AVERAGEIFS / INDEX-MATCH summaries, conditional formatting |
| HTML / JavaScript / SVG | Interactive dashboard (department, year and insurance filters) hosted on GitHub Pages - no external libraries |
| Headless Chrome | Dashboard screenshot and PDF report |
| Power BI (guide) | Star schema, Power Query steps and DAX measures to rebuild the dashboard: [`powerbi/README.md`](powerbi/README.md) |

## Process

1. **Generate** raw exports: [`scripts/01_generate_data.py`](scripts/01_generate_data.py) -> `data/raw/`
2. **Clean** and log every rule: [`scripts/02_clean_data.py`](scripts/02_clean_data.py) -> `data/clean/`, [`data/cleaning_log.md`](data/cleaning_log.md)
3. **SQL**: [`sql/01_schema.sql`](sql/01_schema.sql) (tables + analysis views),
   [`sql/02_data_quality_checks.sql`](sql/02_data_quality_checks.sql),
   [`sql/03_analysis.sql`](sql/03_analysis.sql) (one commented business question per query) -> [`sql/results/`](sql/results/)
   via [`scripts/03_run_analysis.py`](scripts/03_run_analysis.py), which also writes the dashboard data `docs/data.js`
4. **Excel**: [`scripts/04_build_excel.py`](scripts/04_build_excel.py) -> [`excel/hospital_operations_workbook.xlsx`](excel/hospital_operations_workbook.xlsx)
5. **Dashboard**: [`docs/index.html`](docs/index.html) (GitHub Pages, served from `/docs`)
6. **Report**: [`scripts/05_build_report.py`](scripts/05_build_report.py) fills the report from the SQL results ->
   [`report/`](report/) and refreshes the findings in this README

Definitions used everywhere: **no-show rate** = no-shows / held appointments (completed + no-show + late cancel,
i.e. still booked inside 24 hours); **utilization** = completed visits / (clinic days x daily slot capacity);
**visit value** is an assumed average net revenue per completed visit, used only to size lost capacity;
**30-day readmission** = the next admission is non-elective and starts within 30 days of an eligible discharge.

## SQL in action

Screenshots of four of the analysis queries with the result each one returns (code from [`sql/03_analysis.sql`](sql/03_analysis.sql), output from [`sql/results/`](sql/results/)).

**Q03 - Which departments have the highest no-show rate, and how far above the hospital rate?**

![Q03 SQL query and result](images/sql_q03_noshow_by_department.png)

**Q08 - Does the reminder effect hold within each lead-time band? (controls for lead time)**

![Q08 SQL query and result](images/sql_q08_reminder_by_lead_time.png)

**Q13 - Monthly volume with a 3-month moving average and same-month-last-year comparison**

![Q13 SQL query and result](images/sql_q13_monthly_volume.png)

**Q15 - Slot utilization vs capacity by department (target 85%)**

![Q15 SQL query and result](images/sql_q15_utilization_by_department.png)

## Sample SQL

No-show rate by department, ranked, with the gap to the hospital rate
([`q03`](sql/03_analysis.sql)):

```sql
WITH overall AS (
    SELECT 1.0 * SUM(is_noshow) / SUM(is_held) AS rate FROM v_appointments
), dept AS (
    SELECT department_name, COUNT(*) AS appointments, SUM(is_held) AS held, SUM(is_noshow) AS no_shows,
           1.0 * SUM(is_noshow) / SUM(is_held) AS rate
    FROM v_appointments
    GROUP BY department_name
)
SELECT d.department_name, d.appointments, d.held, d.no_shows,
       ROUND(d.rate, 6)                   AS no_show_rate,
       ROUND(d.rate - o.rate, 6)          AS diff_vs_hospital,
       RANK() OVER (ORDER BY d.rate DESC) AS rank_highest
FROM dept d CROSS JOIN overall o
ORDER BY d.rate DESC;
```

30-day unplanned readmission flag with a window function ([`v_admissions`](sql/01_schema.sql)):

```sql
WITH ordered AS (
    SELECT ad.*,
           LEAD(ad.admit_date)   OVER (PARTITION BY ad.patient_id ORDER BY ad.admit_date, ad.admission_id) AS next_admit_date,
           LEAD(ad.admit_source) OVER (PARTITION BY ad.patient_id ORDER BY ad.admit_date, ad.admission_id) AS next_admit_source
    FROM admissions ad
)
SELECT admission_id, service_line, discharge_disposition,
       CASE WHEN discharge_status = 'Discharged'
             AND discharge_disposition NOT IN ('Expired', 'Acute transfer')
             AND discharge_date <= '2026-10-31'                      -- full 30-day window observable
             AND julianday(next_admit_date) - julianday(discharge_date) BETWEEN 0 AND 30
             AND next_admit_source <> 'Elective'                     -- planned returns are not readmissions
            THEN 1 ELSE 0 END AS readmit_30d
FROM ordered;
```

Queries are written in the SQLite dialect and port to PostgreSQL / SQL Server with minor changes to date
functions (`strftime` -> `EXTRACT` / `DATEPART`, `julianday` differences -> date subtraction / `DATEDIFF`).

## Repository structure

```
hospital-operations-analysis/
  README.md
  build_all.sh                  rebuilds everything from scratch
  data/
    raw/                        synthetic "as exported" CSVs (messy)
    clean/                      cleaned tables
    cleaning_log.md             every cleaning rule + rows affected
    data_dictionary.md
  scripts/
    01_generate_data.py  02_clean_data.py  03_run_analysis.py  04_build_excel.py  05_build_report.py
    metrics.py                  shared: turns SQL results into the numbers quoted everywhere
  sql/
    01_schema.sql  02_data_quality_checks.sql  03_analysis.sql  04_dashboard_extracts.sql
    results/                    one CSV per query
  excel/hospital_operations_workbook.xlsx
  docs/                         GitHub Pages dashboard (index.html, viz.js, viz.css, data.js)
  images/dashboard.png
  report/findings_and_recommendations.md / .html / .pdf
  powerbi/README.md             Power BI rebuild guide with DAX
```

## How to reproduce

Requirements: Python 3.9+ with `openpyxl`, and Google Chrome (for the screenshot and PDF).

```bash
./build_all.sh
```

The script deletes all generated outputs, regenerates the synthetic data (seeded, so results are identical),
cleans it, runs the data-quality checks and analysis, builds the workbook, report and dashboard data, and
screenshots the dashboard. Open `docs/index.html` in a browser to use the dashboard locally.

## Power BI note

The dashboard is HTML/JavaScript so it can be hosted free on GitHub Pages and opened by anyone without a
license. [`powerbi/README.md`](powerbi/README.md) documents how to rebuild it in Power BI Desktop: the star
schema, Power Query cleaning steps, the DAX measure for every KPI, and the report pages and slicers.
