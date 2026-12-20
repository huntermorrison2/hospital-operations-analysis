-- 02_data_quality_checks.sql
-- Post-load checks on the CLEAN tables. Each query returns one row:
--   check_name, issue_rows, expectation
-- scripts/03_run_analysis.py stacks them into sql/results/00_data_quality_checks.csv
-- and fails the build if a "must be 0" check is not 0.

-- @name: dq_appt_duplicate_ids
SELECT 'Duplicate appointment_id' AS check_name,
       COUNT(*) - COUNT(DISTINCT appointment_id) AS issue_rows, 'must be 0' AS expectation
FROM appointments;

-- @name: dq_appt_orphan_patient
SELECT 'Appointments with no matching patient' AS check_name, COUNT(*) AS issue_rows, 'must be 0' AS expectation
FROM appointments a LEFT JOIN patients p ON p.patient_id = a.patient_id
WHERE p.patient_id IS NULL;

-- @name: dq_appt_unknown_department
SELECT 'Appointments with unknown department' AS check_name, COUNT(*) AS issue_rows, 'must be 0' AS expectation
FROM appointments a LEFT JOIN departments d ON d.department_id = a.department_id
WHERE d.department_id IS NULL;

-- @name: dq_appt_provider_dept_mismatch
SELECT 'Provider assigned to a different department than the appointment' AS check_name,
       COUNT(*) AS issue_rows, 'must be 0' AS expectation
FROM appointments a JOIN providers pr ON pr.provider_id = a.provider_id
WHERE pr.department_id <> a.department_id;

-- @name: dq_appt_out_of_window
SELECT 'Appointments outside 2025-01-01..2026-11-30' AS check_name, COUNT(*) AS issue_rows, 'must be 0' AS expectation
FROM appointments
WHERE scheduled_date < '2025-01-01' OR scheduled_date > '2026-11-30';

-- @name: dq_appt_negative_lead
SELECT 'Negative lead time' AS check_name, COUNT(*) AS issue_rows, 'must be 0' AS expectation
FROM appointments WHERE lead_time_days < 0;

-- @name: dq_appt_invalid_status
SELECT 'Status outside the six final outcomes' AS check_name, COUNT(*) AS issue_rows, 'must be 0' AS expectation
FROM appointments
WHERE status NOT IN ('Completed', 'No-show', 'Patient cancelled', 'Late cancel', 'Clinic cancelled', 'Rescheduled');

-- @name: dq_appt_weekend
SELECT 'Appointments on a weekend (clinics closed)' AS check_name, COUNT(*) AS issue_rows, 'must be 0' AS expectation
FROM appointments WHERE strftime('%w', scheduled_date) IN ('0', '6');

-- @name: dq_appt_null_lead
SELECT 'Lead time NULL (booked_at was after scheduled_at in source)' AS check_name, COUNT(*) AS issue_rows,
       'informational' AS expectation
FROM appointments WHERE lead_time_days IS NULL;

-- @name: dq_appt_null_provider
SELECT 'Provider NULL (missing in source)' AS check_name, COUNT(*) AS issue_rows, 'informational' AS expectation
FROM appointments WHERE provider_id IS NULL;

-- @name: dq_patient_age_range
SELECT 'Patients with age outside 0-110' AS check_name, COUNT(*) AS issue_rows, 'must be 0' AS expectation
FROM patients WHERE age < 0 OR age > 110;

-- @name: dq_patient_unknown_birth_year
SELECT 'Patients with unknown birth year (impossible value removed)' AS check_name, COUNT(*) AS issue_rows,
       'informational' AS expectation
FROM patients WHERE birth_year IS NULL;

-- @name: dq_adm_duplicate_ids
SELECT 'Duplicate admission_id' AS check_name, COUNT(*) - COUNT(DISTINCT admission_id) AS issue_rows,
       'must be 0' AS expectation
FROM admissions;

-- @name: dq_adm_negative_los
SELECT 'Negative length of stay' AS check_name, COUNT(*) AS issue_rows, 'must be 0' AS expectation
FROM admissions WHERE los_days < 0;

-- @name: dq_adm_los_matches_dates
SELECT 'LOS does not equal discharge - admit' AS check_name, COUNT(*) AS issue_rows, 'must be 0' AS expectation
FROM admissions
WHERE los_days IS NOT NULL
  AND los_days <> CAST(julianday(discharge_date) - julianday(admit_date) AS INTEGER);

-- @name: dq_adm_overlapping_stays
-- A patient cannot be admitted again before the previous stay ended.
SELECT 'Overlapping inpatient stays for the same patient' AS check_name, COUNT(*) AS issue_rows,
       'informational' AS expectation
FROM (
    SELECT patient_id, admit_date,
           LAG(discharge_date) OVER (PARTITION BY patient_id ORDER BY admit_date, admission_id) AS prev_discharge
    FROM admissions
) t
WHERE prev_discharge IS NOT NULL AND admit_date < prev_discharge;

-- @name: dq_adm_excluded_dates
SELECT 'Stays excluded from LOS (invalid dates or still in house)' AS check_name, COUNT(*) AS issue_rows,
       'informational' AS expectation
FROM admissions WHERE discharge_status <> 'Discharged';
