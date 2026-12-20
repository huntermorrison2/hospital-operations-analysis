# Rebuilding this dashboard in Power BI

The published dashboard (`docs/index.html`) is plain HTML/JavaScript so it runs free on GitHub Pages. This guide
rebuilds the same report in Power BI Desktop from the clean CSVs. The `.pbix` file is not included because the
project was built on macOS (Power BI Desktop is Windows-only); everything needed to reproduce it is below.

## 1. Data model (star schema)

| Table | Type | Source | Key |
|---|---|---|---|
| FactAppointments | fact | `data/clean/appointments_2025.csv` + `appointments_2026.csv` (append) | appointment_id |
| FactAdmissions | fact | `data/clean/admissions.csv` | admission_id |
| DimPatient | dimension | `data/clean/patients.csv` | patient_id |
| DimDepartment | dimension | `data/clean/departments.csv` | department_id |
| DimProvider | dimension | `data/clean/providers.csv` | provider_id |
| DimDate | dimension | DAX calendar (below) | Date |

Relationships (single direction, many-to-one):

- FactAppointments[patient_id] -> DimPatient[patient_id]
- FactAppointments[department_id] -> DimDepartment[department_id]
- FactAppointments[provider_id] -> DimProvider[provider_id]
- FactAppointments[scheduled_date] -> DimDate[Date] (active)
- FactAdmissions[patient_id] -> DimPatient[patient_id]
- FactAdmissions[discharge_date] -> DimDate[Date] (inactive; activate with USERELATIONSHIP in inpatient measures)

```DAX
DimDate =
ADDCOLUMNS (
    CALENDAR ( DATE ( 2025, 1, 1 ), DATE ( 2026, 12, 31 ) ),
    "Year", YEAR ( [Date] ),
    "Month", FORMAT ( [Date], "YYYY-MM" ),
    "Weekday", FORMAT ( [Date], "ddd" ),
    "WeekdayNum", WEEKDAY ( [Date], 2 )
)
```

## 2. Power Query steps

The clean CSVs already have the cleaning rules from `scripts/02_clean_data.py` applied. If you start from
`data/raw/` instead, reproduce them in Power Query:

1. **Appointments:** combine the two export files (Folder source or Append Queries).
2. Remove exact duplicates (Home > Remove Rows > Remove Duplicates on all columns).
3. Trim + Clean + Capitalize Each Word on `department`, `appointment_status`, `reminder_type`, `appointment_type`, then
   map aliases with a small mapping table and a Merge (e.g. `Cardio` -> Cardiology, `No Show`/`noshow` -> No-show,
   `Text`/`Text Message` -> SMS, `FU` -> Follow-up).
4. Parse `scheduled_at` / `booked_at` with `DateTime.FromText(x, [Format=..., Culture="en-US"])` inside `try ... otherwise`
   for the three formats (`yyyy-MM-dd HH:mm`, `M/d/yyyy h:mm tt`, ISO `T`).
5. Group by `appointment_id` and keep the row whose status is not `Scheduled` (stale snapshots).
6. Filter out `patient_id` starting with `TEST` and rows scheduled after 2026-11-30.
7. Add `lead_time_days = Duration.Days(Date(scheduled) - Date(booked))`; set it to null when negative.
8. **Patients:** remove duplicates, standardize payer aliases to payer + insurance type, null birth years implying age > 110
   or in the future, merge `zip_reference.csv` for distance band.
9. **Admissions:** remove duplicates, standardize source / service line / disposition, null discharge dates earlier
   than admit dates, add `los_days`.

## 3. Calculated columns

```DAX
// FactAppointments
Is Held = IF ( FactAppointments[status] IN { "Completed", "No-show", "Late cancel" }, 1, 0 )
Is No-show = IF ( FactAppointments[status] = "No-show", 1, 0 )
Is Completed = IF ( FactAppointments[status] = "Completed", 1, 0 )
Lead Band =
SWITCH (
    TRUE (),
    ISBLANK ( FactAppointments[lead_time_days] ), "Unknown",
    FactAppointments[lead_time_days] <= 2, "0-2 days",
    FactAppointments[lead_time_days] <= 7, "3-7 days",
    FactAppointments[lead_time_days] <= 14, "8-14 days",
    FactAppointments[lead_time_days] <= 30, "15-30 days",
    FactAppointments[lead_time_days] <= 60, "31-60 days",
    "61+ days"
)
Visit Value = RELATED ( DimDepartment[avg_visit_value_usd] )

// FactAdmissions - 30-day unplanned readmission flag (same rules as sql/01_schema.sql)
Is Index Stay =
IF (
    FactAdmissions[discharge_status] = "Discharged"
        && NOT FactAdmissions[discharge_disposition] IN { "Expired", "Acute transfer" }
        && FactAdmissions[discharge_date] <= DATE ( 2026, 10, 31 ),
    1, 0
)
Next Admit Date =
VAR p = FactAdmissions[patient_id]
VAR a = FactAdmissions[admit_date]
VAR id = FactAdmissions[admission_id]
RETURN
    CALCULATE (
        MIN ( FactAdmissions[admit_date] ),
        FILTER (
            ALL ( FactAdmissions ),
            FactAdmissions[patient_id] = p
                && ( FactAdmissions[admit_date] > a
                    || ( FactAdmissions[admit_date] = a && FactAdmissions[admission_id] > id ) )
        )
    )
Next Admit Source =
VAR p = FactAdmissions[patient_id]
VAR nxt = FactAdmissions[Next Admit Date]
RETURN
    CALCULATE (
        MIN ( FactAdmissions[admit_source] ),
        FILTER ( ALL ( FactAdmissions ), FactAdmissions[patient_id] = p && FactAdmissions[admit_date] = nxt )
    )
Readmit 30d =
IF (
    FactAdmissions[Is Index Stay] = 1
        && NOT ISBLANK ( FactAdmissions[Next Admit Date] )
        && DATEDIFF ( FactAdmissions[discharge_date], FactAdmissions[Next Admit Date], DAY ) <= 30
        && FactAdmissions[Next Admit Source] <> "Elective",
    1, 0
)
```

## 4. Measures (one per dashboard KPI and chart)

```DAX
Appointments = COUNTROWS ( FactAppointments )
Held Appointments = SUM ( FactAppointments[Is Held] )
No-shows = SUM ( FactAppointments[Is No-show] )
Completed Visits = SUM ( FactAppointments[Is Completed] )
No-show Rate = DIVIDE ( [No-shows], [Held Appointments] )
Unique Patients = DISTINCTCOUNT ( FactAppointments[patient_id] )
Clinic Cancel Rate =
DIVIDE ( CALCULATE ( [Appointments], FactAppointments[status] = "Clinic cancelled" ), [Appointments] )

Lost Visit Value =
SUMX ( FILTER ( FactAppointments, FactAppointments[status] = "No-show" ), FactAppointments[Visit Value] )

Clinic Days =
CALCULATE ( DISTINCTCOUNT ( FactAppointments[scheduled_date] ), ALL ( FactAppointments ), VALUES ( DimDate[Year] ) )
Capacity Slots =
SUMX ( VALUES ( DimDepartment[department_id] ), [Clinic Days] * CALCULATE ( MAX ( DimDepartment[daily_slot_capacity] ) ) )
Slot Utilization = DIVIDE ( [Completed Visits], [Capacity Slots] )
Utilization Target = 0.85

No-show Rate (all departments) = CALCULATE ( [No-show Rate], ALL ( DimDepartment ) )

Discharges =
CALCULATE ( COUNTROWS ( FactAdmissions ), FactAdmissions[discharge_status] = "Discharged" )
ALOS =
CALCULATE ( AVERAGE ( FactAdmissions[los_days] ), FactAdmissions[discharge_status] = "Discharged" )
Index Stays = SUM ( FactAdmissions[Is Index Stay] )
Readmissions = SUM ( FactAdmissions[Readmit 30d] )
Readmission Rate = DIVIDE ( [Readmissions], [Index Stays] )
Readmission Rate (by discharge year) =
CALCULATE ( [Readmission Rate], USERELATIONSHIP ( FactAdmissions[discharge_date], DimDate[Date] ) )
```

Note: `Capacity Slots` ignores the insurance slicer by design (capacity cannot be split by payer), matching the
HTML dashboard. With the Year slicer cleared it returns clinic days per year x slots, summed over both years.

## 5. Report pages and visuals

**Page 1 - Outpatient access**

| Visual | Fields |
|---|---|
| KPI cards (6) | No-show Rate (large), Appointments, Unique Patients, Slot Utilization (target 85%), Lost Visit Value, Readmission Rate |
| Line chart | DimDate[Month] x Appointments and Completed Visits |
| 100% stacked bar (single bar) | Appointments by status |
| Clustered bar, sorted descending | DimDepartment[department_name] x No-show Rate, constant line = No-show Rate (all departments) |
| Clustered bar | Department x Slot Utilization, constant line 0.85 |
| Column chart | Lead Band (custom sort) x No-show Rate |
| Bar chart | reminder_type x No-show Rate, visual filter lead_time_days >= 3 |
| Column chart | DimDate[Weekday] (sort by WeekdayNum) x No-show Rate |

**Page 2 - Inpatient**

| Visual | Fields |
|---|---|
| Bar chart | service_line x ALOS |
| Bar chart | service_line x Readmission Rate, constant line = overall rate |
| Bar chart | discharge_disposition x Readmission Rate |
| Column chart | LOS bucket x Discharges |

**Slicers (sync across pages):** DimDepartment[department_name], DimDate[Year], DimPatient[insurance_type].
Department does not filter inpatient visuals (no relationship), matching the HTML dashboard.

Use one color for single-series bars, keep the series order fixed for status colors, and reserve red/green for
target status (e.g., utilization below / above 85%).
