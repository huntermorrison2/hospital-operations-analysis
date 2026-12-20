-- 01_schema.sql
-- Riverbend Community Hospital (fictional) - outpatient scheduling + inpatient operations.
-- SQLite dialect. Ports to PostgreSQL / SQL Server with minor changes to date functions
-- (strftime -> EXTRACT/DATEPART, julianday differences -> date subtraction / DATEDIFF).
--
-- Star-ish model:
--   fact  appointments  (one row per scheduled outpatient appointment)
--   fact  admissions    (one row per inpatient stay)
--   dim   patients, departments, providers

DROP VIEW IF EXISTS v_appointments;
DROP VIEW IF EXISTS v_admissions;
DROP TABLE IF EXISTS appointments;
DROP TABLE IF EXISTS admissions;
DROP TABLE IF EXISTS patients;
DROP TABLE IF EXISTS providers;
DROP TABLE IF EXISTS departments;

CREATE TABLE departments (
    department_id        TEXT PRIMARY KEY,
    department_name      TEXT NOT NULL,
    daily_slot_capacity  INTEGER NOT NULL,   -- bookable visit slots per clinic day
    avg_visit_value_usd  REAL NOT NULL,      -- assumption: expected net revenue per completed visit
    clinic_open_hour     INTEGER NOT NULL
);

CREATE TABLE providers (
    provider_id     TEXT PRIMARY KEY,
    provider_label  TEXT NOT NULL,
    credential      TEXT,
    department_id   TEXT NOT NULL REFERENCES departments(department_id),
    fte             REAL
);

CREATE TABLE patients (
    patient_id          TEXT PRIMARY KEY,
    birth_year          INTEGER,
    age                 INTEGER,             -- as of 2026-11-30 (birth year only)
    sex                 TEXT,
    zip_code            TEXT,
    area_name           TEXT,
    miles_to_campus     REAL,
    distance_band       TEXT,
    insurance_payer     TEXT,
    insurance_type      TEXT,                -- Commercial / Medicare / Medicaid / Self-pay / Other / Unknown
    preferred_language  TEXT,
    registration_date   TEXT,
    patient_status      TEXT                 -- New (registered 2025+) / Established
);

CREATE TABLE appointments (
    appointment_id    TEXT PRIMARY KEY,
    patient_id        TEXT NOT NULL REFERENCES patients(patient_id),
    provider_id       TEXT REFERENCES providers(provider_id),
    department_id     TEXT NOT NULL REFERENCES departments(department_id),
    scheduled_date    TEXT NOT NULL,         -- YYYY-MM-DD
    scheduled_time    TEXT NOT NULL,         -- HH:MM
    booked_at         TEXT,                  -- YYYY-MM-DD HH:MM
    lead_time_days    INTEGER,               -- scheduled_date - booked date
    appointment_type  TEXT,                  -- New / Follow-up / Unknown
    reminder_type     TEXT,                  -- SMS / Call / None / Unknown
    status            TEXT NOT NULL          -- Completed / No-show / Patient cancelled / Late cancel / Clinic cancelled / Rescheduled
);

CREATE TABLE admissions (
    admission_id           TEXT PRIMARY KEY,
    patient_id             TEXT NOT NULL REFERENCES patients(patient_id),
    admit_date             TEXT NOT NULL,
    discharge_date         TEXT,
    los_days               INTEGER,
    admit_source           TEXT,             -- ER / Elective / Transfer
    service_line           TEXT,
    discharge_disposition  TEXT,
    discharge_status       TEXT              -- Discharged / In house / Invalid dates
);

CREATE INDEX ix_appt_patient ON appointments(patient_id);
CREATE INDEX ix_appt_dept_date ON appointments(department_id, scheduled_date);
CREATE INDEX ix_adm_patient ON admissions(patient_id, admit_date);

-- ---------------------------------------------------------------------------
-- Analysis view: one row per appointment with the derived fields every question uses.
-- "Held" = the appointment was still on the schedule inside 24 hours of the visit
-- (Completed, No-show, Late cancel). No-show rate = no-shows / held appointments.
-- ---------------------------------------------------------------------------
CREATE VIEW v_appointments AS
SELECT
    a.appointment_id,
    a.patient_id,
    a.provider_id,
    a.department_id,
    d.department_name,
    a.scheduled_date,
    a.scheduled_time,
    CAST(strftime('%Y', a.scheduled_date) AS INTEGER)              AS year,
    strftime('%Y-%m', a.scheduled_date)                            AS year_month,
    CAST(strftime('%w', a.scheduled_date) AS INTEGER)              AS dow_num,     -- 0 = Sunday
    CASE CAST(strftime('%w', a.scheduled_date) AS INTEGER)
        WHEN 1 THEN 'Mon' WHEN 2 THEN 'Tue' WHEN 3 THEN 'Wed' WHEN 4 THEN 'Thu' WHEN 5 THEN 'Fri'
        ELSE 'Weekend' END                                         AS dow,
    CASE
        WHEN a.scheduled_time < '09:00' THEN '1 Before 9 AM'
        WHEN a.scheduled_time < '12:00' THEN '2 9-11 AM'
        WHEN a.scheduled_time < '14:00' THEN '3 12-1 PM'
        ELSE '4 2 PM or later' END                                 AS hour_band,
    a.lead_time_days,
    CASE
        WHEN a.lead_time_days IS NULL THEN '9 Unknown'
        WHEN a.lead_time_days <= 2  THEN '1 0-2 days'
        WHEN a.lead_time_days <= 7  THEN '2 3-7 days'
        WHEN a.lead_time_days <= 14 THEN '3 8-14 days'
        WHEN a.lead_time_days <= 30 THEN '4 15-30 days'
        WHEN a.lead_time_days <= 60 THEN '5 31-60 days'
        ELSE '6 61+ days' END                                      AS lead_band,
    a.appointment_type,
    a.reminder_type,
    a.status,
    p.sex,
    p.insurance_type,
    p.distance_band,
    p.preferred_language,
    p.patient_status,
    CASE WHEN p.birth_year IS NULL THEN NULL
         ELSE CAST(strftime('%Y', a.scheduled_date) AS INTEGER) - p.birth_year END AS age_at_visit,
    CASE
        WHEN p.birth_year IS NULL THEN '9 Unknown'
        WHEN CAST(strftime('%Y', a.scheduled_date) AS INTEGER) - p.birth_year < 18 THEN '1 0-17'
        WHEN CAST(strftime('%Y', a.scheduled_date) AS INTEGER) - p.birth_year < 26 THEN '2 18-25'
        WHEN CAST(strftime('%Y', a.scheduled_date) AS INTEGER) - p.birth_year < 35 THEN '3 26-34'
        WHEN CAST(strftime('%Y', a.scheduled_date) AS INTEGER) - p.birth_year < 50 THEN '4 35-49'
        WHEN CAST(strftime('%Y', a.scheduled_date) AS INTEGER) - p.birth_year < 65 THEN '5 50-64'
        WHEN CAST(strftime('%Y', a.scheduled_date) AS INTEGER) - p.birth_year < 75 THEN '6 65-74'
        ELSE '7 75+' END                                           AS age_band,
    CASE WHEN a.status IN ('Completed', 'No-show', 'Late cancel') THEN 1 ELSE 0 END AS is_held,
    CASE WHEN a.status = 'No-show' THEN 1 ELSE 0 END               AS is_noshow,
    CASE WHEN a.status = 'Completed' THEN 1 ELSE 0 END             AS is_completed,
    CASE WHEN a.status = 'Clinic cancelled' THEN 1 ELSE 0 END      AS is_clinic_cancel,
    d.avg_visit_value_usd                                          AS visit_value
FROM appointments a
JOIN departments d ON d.department_id = a.department_id
LEFT JOIN patients p ON p.patient_id = a.patient_id;

-- ---------------------------------------------------------------------------
-- Inpatient view with a 30-day unplanned readmission flag (window function LEAD).
-- Index-stay rules (CMS-style, simplified):
--   * discharged alive and not transferred to another acute hospital
--   * discharged on/before 2026-10-31 so a full 30-day window is observable by the 2026-11-30 as-of date
--   * readmission = the patient's next admission begins 0-30 days after discharge and is not Elective
-- ---------------------------------------------------------------------------
CREATE VIEW v_admissions AS
WITH ordered AS (
    SELECT
        ad.*,
        LEAD(ad.admit_date)   OVER (PARTITION BY ad.patient_id ORDER BY ad.admit_date, ad.admission_id) AS next_admit_date,
        LEAD(ad.admit_source) OVER (PARTITION BY ad.patient_id ORDER BY ad.admit_date, ad.admission_id) AS next_admit_source
    FROM admissions ad
)
SELECT
    o.admission_id,
    o.patient_id,
    o.admit_date,
    o.discharge_date,
    o.los_days,
    o.admit_source,
    o.service_line,
    o.discharge_disposition,
    o.discharge_status,
    strftime('%Y-%m', o.admit_date)                       AS admit_month,
    CAST(strftime('%Y', o.discharge_date) AS INTEGER)    AS discharge_year,
    p.insurance_type,
    p.age,
    CASE
        WHEN o.los_days IS NULL THEN NULL
        WHEN o.los_days <= 1  THEN '1 1 day'
        WHEN o.los_days = 2   THEN '2 2 days'
        WHEN o.los_days = 3   THEN '3 3 days'
        WHEN o.los_days <= 5  THEN '4 4-5 days'
        WHEN o.los_days <= 7  THEN '5 6-7 days'
        WHEN o.los_days <= 14 THEN '6 8-14 days'
        ELSE '7 15+ days' END                             AS los_bucket,
    CASE WHEN o.discharge_status = 'Discharged'
          AND o.discharge_disposition NOT IN ('Expired', 'Acute transfer')
          AND o.discharge_date <= '2026-10-31'
         THEN 1 ELSE 0 END                                AS is_index_stay,
    CASE WHEN o.discharge_status = 'Discharged'
          AND o.discharge_disposition NOT IN ('Expired', 'Acute transfer')
          AND o.discharge_date <= '2026-10-31'
          AND o.next_admit_date IS NOT NULL
          AND julianday(o.next_admit_date) - julianday(o.discharge_date) BETWEEN 0 AND 30
          AND o.next_admit_source <> 'Elective'
         THEN 1 ELSE 0 END                                AS readmit_30d
FROM ordered o
LEFT JOIN patients p ON p.patient_id = o.patient_id;
