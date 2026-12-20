-- 04_dashboard_extracts.sql
-- Pre-aggregated extracts for the GitHub Pages dashboard (docs/data.js).
-- Grain = the dashboard filters (department x year x insurance type) plus one chart dimension,
-- so the page can re-aggregate any filter combination in the browser with simple sums.
-- Same definitions as 03_analysis.sql (held / no-show / completed).

-- @name: dash_mix
SELECT department_id AS d, year AS y, insurance_type AS i, status AS s, COUNT(*) AS n
FROM v_appointments
GROUP BY department_id, year, insurance_type, status;

-- @name: dash_month
SELECT department_id AS d, insurance_type AS i, year_month AS m,
       COUNT(*) AS booked, SUM(is_completed) AS completed
FROM v_appointments
GROUP BY department_id, insurance_type, year_month;

-- @name: dash_lead
SELECT department_id AS d, year AS y, insurance_type AS i, SUBSTR(lead_band, 3) AS k,
       SUM(is_held) AS held, SUM(is_noshow) AS ns
FROM v_appointments
WHERE lead_time_days IS NOT NULL
GROUP BY department_id, year, insurance_type, lead_band;

-- @name: dash_reminder
SELECT department_id AS d, year AS y, insurance_type AS i, reminder_type AS k,
       SUM(is_held) AS held, SUM(is_noshow) AS ns
FROM v_appointments
WHERE lead_time_days >= 3 AND reminder_type <> 'Unknown'
GROUP BY department_id, year, insurance_type, reminder_type;

-- @name: dash_dow
SELECT department_id AS d, year AS y, insurance_type AS i, dow AS k,
       SUM(is_held) AS held, SUM(is_noshow) AS ns
FROM v_appointments
GROUP BY department_id, year, insurance_type, dow_num, dow;

-- @name: dash_capacity
WITH clinic_days AS (
    SELECT year, COUNT(DISTINCT scheduled_date) AS days FROM v_appointments GROUP BY year
)
SELECT d.department_id AS d, cd.year AS y, cd.days * d.daily_slot_capacity AS slots
FROM departments d CROSS JOIN clinic_days cd;

-- @name: dash_unique_patients
-- COUNT(DISTINCT) cannot be summed across filter cells, so every filter combination
-- (including "All") is computed here. UNION ALL emulates GROUPING SETS.
SELECT department_id AS d, year AS y, insurance_type AS i, COUNT(DISTINCT patient_id) AS n FROM v_appointments GROUP BY 1, 2, 3
UNION ALL SELECT department_id, year, 'ALL', COUNT(DISTINCT patient_id) FROM v_appointments GROUP BY 1, 2
UNION ALL SELECT department_id, 'ALL', insurance_type, COUNT(DISTINCT patient_id) FROM v_appointments GROUP BY 1, 3
UNION ALL SELECT 'ALL', year, insurance_type, COUNT(DISTINCT patient_id) FROM v_appointments GROUP BY 2, 3
UNION ALL SELECT department_id, 'ALL', 'ALL', COUNT(DISTINCT patient_id) FROM v_appointments GROUP BY 1
UNION ALL SELECT 'ALL', year, 'ALL', COUNT(DISTINCT patient_id) FROM v_appointments GROUP BY 2
UNION ALL SELECT 'ALL', 'ALL', insurance_type, COUNT(DISTINCT patient_id) FROM v_appointments GROUP BY 3
UNION ALL SELECT 'ALL', 'ALL', 'ALL', COUNT(DISTINCT patient_id) FROM v_appointments;

-- @name: dash_inpatient
SELECT discharge_year AS y, insurance_type AS i, service_line AS k,
       COUNT(*) AS discharges, SUM(los_days) AS los, SUM(is_index_stay) AS idx, SUM(readmit_30d) AS readmits
FROM v_admissions
WHERE discharge_status = 'Discharged'
GROUP BY discharge_year, insurance_type, service_line;
