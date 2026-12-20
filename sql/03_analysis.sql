-- 03_analysis.sql
-- Riverbend Community Hospital (fictional) - outpatient access and inpatient operations.
-- Period: appointments scheduled 2025-01-01 .. 2026-11-30 (23 months); as-of 2026-11-30.
--
-- Definitions used throughout
--   Held appointment : still on the schedule inside 24 h of the visit (Completed, No-show, Late cancel)
--   No-show rate     : No-shows / held appointments
--   Slot utilization : completed visits / (clinic days x daily slot capacity)
--   Visit value      : departments.avg_visit_value_usd - an ASSUMED average expected net revenue per
--                      completed visit (synthetic), used only to size lost capacity in dollars
--   Annualized       : period total x 12 / 23 months (appointments) or x 12 / 22 months (readmission
--                      index stays, discharges Jan 2025 .. Oct 2026)
--
-- Each query is preceded by "-- @name: <file>"; scripts/03_run_analysis.py writes its result to
-- sql/results/<file>.csv. Sort prefixes like "1 " on band labels are removed with SUBSTR for output.

-- =====================================================================================
-- Q01. How many appointments, completed visits and unique patients did the clinics handle?
-- =====================================================================================
-- @name: q01_volume_summary
SELECT
    COUNT(*)                                                    AS appointments_scheduled,
    SUM(is_completed)                                           AS completed_visits,
    SUM(is_held)                                                AS held_appointments,
    SUM(is_noshow)                                              AS no_shows,
    ROUND(1.0 * SUM(is_noshow) / SUM(is_held), 6)               AS no_show_rate,
    COUNT(DISTINCT patient_id)                                  AS unique_patients,
    COUNT(DISTINCT CASE WHEN is_completed = 1 THEN patient_id END) AS unique_patients_seen,
    ROUND(1.0 * SUM(is_completed) / COUNT(DISTINCT CASE WHEN is_completed = 1 THEN patient_id END), 2)
                                                                AS visits_per_patient_seen,
    MIN(scheduled_date)                                         AS first_date,
    MAX(scheduled_date)                                         AS last_date,
    COUNT(DISTINCT scheduled_date)                              AS clinic_days
FROM v_appointments;

-- =====================================================================================
-- Q02. What share of appointments end as completed, no-show, cancelled or rescheduled?
-- =====================================================================================
-- @name: q02_outcome_mix
SELECT
    status,
    COUNT(*)                                                    AS appointments,
    ROUND(1.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 6)            AS share
FROM v_appointments
GROUP BY status
ORDER BY appointments DESC;

-- =====================================================================================
-- Q03. Which departments have the highest no-show rate, and how far above the hospital rate?
-- =====================================================================================
-- @name: q03_noshow_by_department
WITH overall AS (
    SELECT 1.0 * SUM(is_noshow) / SUM(is_held) AS rate FROM v_appointments
), dept AS (
    SELECT department_name,
           COUNT(*)        AS appointments,
           SUM(is_held)    AS held,
           SUM(is_noshow)  AS no_shows,
           1.0 * SUM(is_noshow) / SUM(is_held) AS rate
    FROM v_appointments
    GROUP BY department_name
)
SELECT
    d.department_name,
    d.appointments,
    d.held,
    d.no_shows,
    ROUND(d.rate, 6)                                            AS no_show_rate,
    ROUND(d.rate - o.rate, 6)                                   AS diff_vs_hospital,
    RANK() OVER (ORDER BY d.rate DESC)                          AS rank_highest
FROM dept d CROSS JOIN overall o
ORDER BY d.rate DESC;

-- =====================================================================================
-- Q04. Does the no-show rate vary by day of week?
-- =====================================================================================
-- @name: q04_noshow_by_weekday
SELECT dow AS weekday, SUM(is_held) AS held, SUM(is_noshow) AS no_shows,
       ROUND(1.0 * SUM(is_noshow) / SUM(is_held), 6) AS no_show_rate
FROM v_appointments
GROUP BY dow_num, dow
ORDER BY dow_num;

-- =====================================================================================
-- Q05. Does the no-show rate vary by time of day?
-- =====================================================================================
-- @name: q05_noshow_by_hour_band
SELECT SUBSTR(hour_band, 3) AS hour_band, SUM(is_held) AS held, SUM(is_noshow) AS no_shows,
       ROUND(1.0 * SUM(is_noshow) / SUM(is_held), 6) AS no_show_rate
FROM v_appointments
GROUP BY v_appointments.hour_band
ORDER BY v_appointments.hour_band;

-- =====================================================================================
-- Q06. How does lead time (days between booking and visit) relate to no-shows?
-- =====================================================================================
-- @name: q06_noshow_by_lead_time
SELECT SUBSTR(lead_band, 3) AS lead_time_band,
       COUNT(*) AS appointments, SUM(is_held) AS held, SUM(is_noshow) AS no_shows,
       ROUND(1.0 * SUM(is_noshow) / SUM(is_held), 6) AS no_show_rate,
       ROUND(1.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 6) AS share_of_appointments
FROM v_appointments
WHERE lead_time_days IS NOT NULL
GROUP BY v_appointments.lead_band
ORDER BY v_appointments.lead_band;

-- =====================================================================================
-- Q07. Are reminders associated with fewer no-shows? (appointments booked 3+ days ahead,
--      so same/next-day visits that rarely get a reminder do not distort the comparison)
-- =====================================================================================
-- @name: q07_noshow_by_reminder
SELECT reminder_type,
       COUNT(*) AS appointments, SUM(is_held) AS held, SUM(is_noshow) AS no_shows,
       ROUND(1.0 * SUM(is_noshow) / SUM(is_held), 6) AS no_show_rate
FROM v_appointments
WHERE lead_time_days >= 3 AND reminder_type <> 'Unknown'
GROUP BY reminder_type
ORDER BY no_show_rate DESC;

-- =====================================================================================
-- Q08. Does the reminder effect hold within each lead-time band? (controls for lead time)
-- =====================================================================================
-- @name: q08_reminder_by_lead_time
SELECT SUBSTR(lead_band, 3) AS lead_time_band,
       ROUND(1.0 * SUM(CASE WHEN reminder_type = 'None' THEN is_noshow END)
                 / SUM(CASE WHEN reminder_type = 'None' THEN is_held END), 6) AS rate_no_reminder,
       ROUND(1.0 * SUM(CASE WHEN reminder_type = 'Call' THEN is_noshow END)
                 / SUM(CASE WHEN reminder_type = 'Call' THEN is_held END), 6) AS rate_call,
       ROUND(1.0 * SUM(CASE WHEN reminder_type = 'SMS'  THEN is_noshow END)
                 / SUM(CASE WHEN reminder_type = 'SMS'  THEN is_held END), 6) AS rate_sms,
       SUM(CASE WHEN reminder_type = 'None' THEN 1 ELSE 0 END) AS appts_no_reminder,
       SUM(CASE WHEN reminder_type = 'SMS'  THEN 1 ELSE 0 END) AS appts_sms
FROM v_appointments
WHERE lead_time_days >= 3 AND reminder_type <> 'Unknown'
GROUP BY v_appointments.lead_band
ORDER BY v_appointments.lead_band;

-- =====================================================================================
-- Q09. No-show rate by patient age band (age at visit)
-- =====================================================================================
-- @name: q09_noshow_by_age_band
SELECT SUBSTR(age_band, 3) AS age_band, COUNT(DISTINCT patient_id) AS patients,
       SUM(is_held) AS held, SUM(is_noshow) AS no_shows,
       ROUND(1.0 * SUM(is_noshow) / SUM(is_held), 6) AS no_show_rate
FROM v_appointments
WHERE age_band <> '9 Unknown'
GROUP BY v_appointments.age_band
ORDER BY v_appointments.age_band;

-- =====================================================================================
-- Q10. No-show rate by insurance type (a proxy for access barriers such as coverage churn,
--      transportation and inflexible work hours - not a measure of patient responsibility)
-- =====================================================================================
-- @name: q10_noshow_by_insurance
SELECT insurance_type, COUNT(DISTINCT patient_id) AS patients, SUM(is_held) AS held, SUM(is_noshow) AS no_shows,
       ROUND(1.0 * SUM(is_noshow) / SUM(is_held), 6) AS no_show_rate
FROM v_appointments
WHERE insurance_type <> 'Unknown'
GROUP BY insurance_type
ORDER BY no_show_rate DESC;

-- =====================================================================================
-- Q11. Does distance from campus (transportation burden) relate to no-shows?
-- =====================================================================================
-- @name: q11_noshow_by_distance
SELECT distance_band, COUNT(DISTINCT patient_id) AS patients, SUM(is_held) AS held, SUM(is_noshow) AS no_shows,
       ROUND(1.0 * SUM(is_noshow) / SUM(is_held), 6) AS no_show_rate
FROM v_appointments
WHERE distance_band <> 'Unknown'
GROUP BY distance_band
ORDER BY CASE distance_band WHEN 'Under 5 mi' THEN 1 WHEN '5-14 mi' THEN 2 WHEN '15-29 mi' THEN 3 ELSE 4 END;

-- =====================================================================================
-- Q12. New-patient vs follow-up visits: lead time and no-show rate
-- =====================================================================================
-- @name: q12_noshow_by_appointment_type
SELECT appointment_type, COUNT(*) AS appointments,
       ROUND(AVG(lead_time_days), 1) AS avg_lead_time_days,
       ROUND(1.0 * SUM(is_noshow) / SUM(is_held), 6) AS no_show_rate
FROM v_appointments
WHERE appointment_type <> 'Unknown'
GROUP BY appointment_type;

-- =====================================================================================
-- Q13. Monthly volume with a 3-month moving average and same-month-last-year comparison
-- =====================================================================================
-- @name: q13_monthly_volume
WITH m AS (
    SELECT year_month, COUNT(*) AS scheduled, SUM(is_completed) AS completed,
           SUM(is_held) AS held, SUM(is_noshow) AS no_shows
    FROM v_appointments
    GROUP BY year_month
)
SELECT
    year_month,
    scheduled,
    completed,
    ROUND(1.0 * no_shows / held, 6)                                             AS no_show_rate,
    ROUND(AVG(completed) OVER (ORDER BY year_month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 0)
                                                                                AS completed_3mo_avg,
    LAG(completed, 12) OVER (ORDER BY year_month)                               AS completed_same_month_ly,
    ROUND(1.0 * completed / LAG(completed, 12) OVER (ORDER BY year_month) - 1, 6) AS yoy_change
FROM m
ORDER BY year_month;

-- =====================================================================================
-- Q14. Weekly volume (weeks start Monday) - spots holiday dips and winter peaks
-- =====================================================================================
-- @name: q14_weekly_volume
SELECT
    date(scheduled_date, '-' || ((CAST(strftime('%w', scheduled_date) AS INTEGER) + 6) % 7) || ' days') AS week_start,
    COUNT(*)            AS scheduled,
    SUM(is_completed)   AS completed,
    SUM(is_noshow)      AS no_shows,
    ROUND(1.0 * SUM(is_noshow) / SUM(is_held), 6) AS no_show_rate
FROM v_appointments
GROUP BY week_start
ORDER BY week_start;

-- =====================================================================================
-- Q15. Slot utilization vs capacity by department (target 85%)
-- =====================================================================================
-- @name: q15_utilization_by_department
WITH clinic_days AS (
    SELECT year, COUNT(DISTINCT scheduled_date) AS days FROM v_appointments GROUP BY year
), dept_year AS (
    SELECT department_id, year, COUNT(*) AS booked, SUM(is_completed) AS completed
    FROM v_appointments GROUP BY department_id, year
)
SELECT
    d.department_name,
    d.daily_slot_capacity,
    SUM(cd.days * d.daily_slot_capacity)                             AS capacity_slots,
    SUM(dy.booked)                                                   AS appointments_booked,
    SUM(dy.completed)                                                AS completed_visits,
    ROUND(1.0 * SUM(dy.completed) / SUM(cd.days * d.daily_slot_capacity), 6) AS utilization,
    ROUND(0.85 - 1.0 * SUM(dy.completed) / SUM(cd.days * d.daily_slot_capacity), 6) AS gap_to_85pct_target
FROM dept_year dy
JOIN clinic_days cd ON cd.year = dy.year
JOIN departments d  ON d.department_id = dy.department_id
GROUP BY d.department_name, d.daily_slot_capacity
ORDER BY utilization DESC;

-- =====================================================================================
-- Q16. Clinic-initiated cancellations by department (a scheduling-template signal)
-- =====================================================================================
-- @name: q16_clinic_cancellations_by_department
SELECT department_name, COUNT(*) AS appointments, SUM(is_clinic_cancel) AS clinic_cancellations,
       ROUND(1.0 * SUM(is_clinic_cancel) / COUNT(*), 6) AS clinic_cancel_rate
FROM v_appointments
GROUP BY department_name
ORDER BY clinic_cancel_rate DESC;

-- =====================================================================================
-- Q17. Within the department with the most clinic cancellations, which providers drive them?
-- =====================================================================================
-- @name: q17_clinic_cancellations_by_provider
WITH worst AS (
    SELECT department_id FROM v_appointments
    GROUP BY department_id ORDER BY 1.0 * SUM(is_clinic_cancel) / COUNT(*) DESC LIMIT 1
)
SELECT pr.provider_label, pr.credential, COUNT(*) AS appointments, SUM(a.is_clinic_cancel) AS clinic_cancellations,
       ROUND(1.0 * SUM(a.is_clinic_cancel) / COUNT(*), 6) AS clinic_cancel_rate,
       ROUND(1.0 * SUM(a.is_clinic_cancel) / SUM(SUM(a.is_clinic_cancel)) OVER (), 6) AS share_of_dept_cancellations
FROM v_appointments a
JOIN providers pr ON pr.provider_id = a.provider_id
WHERE a.department_id = (SELECT department_id FROM worst)
GROUP BY pr.provider_label, pr.credential
ORDER BY clinic_cancel_rate DESC;

-- =====================================================================================
-- Q18. Lost capacity: what do no-shows and late cancellations cost in visits and revenue?
--      Assumption: each missed slot forgoes the department's average visit value.
-- =====================================================================================
-- @name: q18_lost_capacity
SELECT
    department_name,
    MAX(visit_value)                                                     AS assumed_visit_value_usd,
    SUM(is_noshow)                                                       AS no_shows,
    SUM(CASE WHEN status = 'Late cancel' THEN 1 ELSE 0 END)              AS late_cancels,
    SUM(is_noshow * visit_value)                                         AS noshow_value_usd,
    SUM(CASE WHEN status = 'Late cancel' THEN visit_value ELSE 0 END)    AS late_cancel_value_usd,
    ROUND(SUM(is_noshow * visit_value) * 12.0 / 23, 0)                   AS noshow_value_annualized_usd
FROM v_appointments
GROUP BY department_name
UNION ALL
SELECT 'All departments', NULL, SUM(is_noshow), SUM(CASE WHEN status = 'Late cancel' THEN 1 ELSE 0 END),
       SUM(is_noshow * visit_value), SUM(CASE WHEN status = 'Late cancel' THEN visit_value ELSE 0 END),
       ROUND(SUM(is_noshow * visit_value) * 12.0 / 23, 0)
FROM v_appointments
ORDER BY noshow_value_usd DESC;

-- =====================================================================================
-- Q19. Who are the patients? (unique patients with at least one completed visit)
-- =====================================================================================
-- @name: q19_patient_demographics
WITH seen AS (
    SELECT DISTINCT a.patient_id FROM appointments a WHERE a.status = 'Completed'
)
SELECT 'Patients seen' AS measure, 'All' AS category, COUNT(*) AS patients, NULL AS share, ROUND(AVG(p.age), 1) AS avg_age
FROM seen s JOIN patients p ON p.patient_id = s.patient_id
UNION ALL
SELECT 'Sex', p.sex, COUNT(*), ROUND(1.0 * COUNT(*) / (SELECT COUNT(*) FROM seen), 6), ROUND(AVG(p.age), 1)
FROM seen s JOIN patients p ON p.patient_id = s.patient_id GROUP BY p.sex
UNION ALL
SELECT 'Insurance type', p.insurance_type, COUNT(*), ROUND(1.0 * COUNT(*) / (SELECT COUNT(*) FROM seen), 6), ROUND(AVG(p.age), 1)
FROM seen s JOIN patients p ON p.patient_id = s.patient_id GROUP BY p.insurance_type
UNION ALL
SELECT 'Preferred language', p.preferred_language, COUNT(*), ROUND(1.0 * COUNT(*) / (SELECT COUNT(*) FROM seen), 6), ROUND(AVG(p.age), 1)
FROM seen s JOIN patients p ON p.patient_id = s.patient_id GROUP BY p.preferred_language
UNION ALL
SELECT 'Distance band', p.distance_band, COUNT(*), ROUND(1.0 * COUNT(*) / (SELECT COUNT(*) FROM seen), 6), ROUND(AVG(p.age), 1)
FROM seen s JOIN patients p ON p.patient_id = s.patient_id GROUP BY p.distance_band
UNION ALL
SELECT 'Patient status', p.patient_status, COUNT(*), ROUND(1.0 * COUNT(*) / (SELECT COUNT(*) FROM seen), 6), ROUND(AVG(p.age), 1)
FROM seen s JOIN patients p ON p.patient_id = s.patient_id GROUP BY p.patient_status;

-- =====================================================================================
-- Q20. Inpatient admissions by month and admit source
-- =====================================================================================
-- @name: q20_admissions_trend
SELECT
    admit_month,
    COUNT(*)                                                    AS admissions,
    SUM(CASE WHEN admit_source = 'ER' THEN 1 ELSE 0 END)        AS from_er,
    SUM(CASE WHEN admit_source = 'Elective' THEN 1 ELSE 0 END)  AS elective,
    SUM(CASE WHEN admit_source = 'Transfer' THEN 1 ELSE 0 END)  AS transfer_in,
    ROUND(1.0 * SUM(CASE WHEN admit_source = 'ER' THEN 1 ELSE 0 END) / COUNT(*), 6) AS er_share
FROM v_admissions
GROUP BY admit_month
ORDER BY admit_month;

-- =====================================================================================
-- Q21. Average and median length of stay by service line (discharged stays)
-- =====================================================================================
-- @name: q21_alos_by_service_line
WITH ranked AS (
    SELECT service_line, los_days,
           ROW_NUMBER() OVER (PARTITION BY service_line ORDER BY los_days) AS rn,
           COUNT(*)     OVER (PARTITION BY service_line)                   AS n
    FROM v_admissions
    WHERE discharge_status = 'Discharged'
)
SELECT
    service_line,
    MAX(n)                                                              AS discharges,
    ROUND(AVG(los_days), 2)                                             AS alos_days,
    MAX(CASE WHEN rn = (n + 1) / 2 THEN los_days END)                   AS median_los_days,
    MAX(CASE WHEN rn = CAST(0.9 * n AS INTEGER) THEN los_days END)      AS p90_los_days,
    MAX(los_days)                                                       AS max_los_days,
    SUM(los_days)                                                       AS patient_days
FROM ranked
GROUP BY service_line
ORDER BY alos_days DESC;

-- =====================================================================================
-- Q22. Length-of-stay distribution (long tail)
-- =====================================================================================
-- @name: q22_los_distribution
SELECT SUBSTR(los_bucket, 3) AS los_bucket, COUNT(*) AS discharges,
       ROUND(1.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 6) AS share,
       SUM(los_days) AS patient_days,
       ROUND(1.0 * SUM(los_days) / SUM(SUM(los_days)) OVER (), 6) AS share_of_patient_days
FROM v_admissions
WHERE discharge_status = 'Discharged'
GROUP BY v_admissions.los_bucket
ORDER BY v_admissions.los_bucket;

-- =====================================================================================
-- Q23. 30-day unplanned readmission rate by service line
-- =====================================================================================
-- @name: q23_readmissions_by_service_line
SELECT service_line, SUM(is_index_stay) AS index_stays, SUM(readmit_30d) AS readmissions,
       ROUND(1.0 * SUM(readmit_30d) / SUM(is_index_stay), 6) AS readmit_rate
FROM v_admissions
GROUP BY service_line
HAVING SUM(is_index_stay) > 0
ORDER BY readmit_rate DESC;

-- =====================================================================================
-- Q24. 30-day unplanned readmission rate by discharge disposition
-- =====================================================================================
-- @name: q24_readmissions_by_disposition
SELECT discharge_disposition, SUM(is_index_stay) AS index_stays, SUM(readmit_30d) AS readmissions,
       ROUND(1.0 * SUM(readmit_30d) / SUM(is_index_stay), 6) AS readmit_rate
FROM v_admissions
WHERE discharge_disposition <> 'Unknown'
GROUP BY discharge_disposition
HAVING SUM(is_index_stay) > 0
ORDER BY readmit_rate DESC;

-- =====================================================================================
-- Q25. Recommendation 1 sizing - SMS reminders for every appointment booked 15+ days out.
--      Within each long lead-time band, apply the SMS-vs-no-reminder gap to the held
--      appointments that currently get no reminder. Annualized x 12/23.
-- =====================================================================================
-- @name: q25_rec1_sms_reminder_impact
WITH band_rates AS (
    SELECT lead_band,
           1.0 * SUM(CASE WHEN reminder_type = 'None' THEN is_noshow END)
               / SUM(CASE WHEN reminder_type = 'None' THEN is_held END) AS rate_none,
           1.0 * SUM(CASE WHEN reminder_type = 'SMS'  THEN is_noshow END)
               / SUM(CASE WHEN reminder_type = 'SMS'  THEN is_held END) AS rate_sms
    FROM v_appointments
    WHERE lead_time_days > 14
    GROUP BY lead_band
), target AS (
    SELECT a.lead_band, a.department_id, a.visit_value, SUM(a.is_held) AS held_no_reminder, COUNT(*) AS appts_no_reminder
    FROM v_appointments a
    WHERE a.lead_time_days > 14 AND a.reminder_type = 'None'
    GROUP BY a.lead_band, a.department_id, a.visit_value
)
SELECT
    (SELECT COUNT(*) FROM v_appointments WHERE lead_time_days > 14)                         AS appts_booked_15plus_days,
    SUM(t.appts_no_reminder)                                                                AS appts_15plus_no_reminder,
    ROUND(1.0 * SUM(t.appts_no_reminder) / (SELECT COUNT(*) FROM v_appointments WHERE lead_time_days > 14), 6)
                                                                                            AS share_15plus_no_reminder,
    ROUND(1.0 * (SELECT SUM(is_noshow) FROM v_appointments WHERE lead_time_days > 14 AND reminder_type = 'None')
              / (SELECT SUM(is_held)  FROM v_appointments WHERE lead_time_days > 14 AND reminder_type = 'None'), 6)
                                                                                            AS rate_no_reminder_15plus,
    ROUND(1.0 * (SELECT SUM(is_noshow) FROM v_appointments WHERE lead_time_days > 14 AND reminder_type = 'SMS')
              / (SELECT SUM(is_held)  FROM v_appointments WHERE lead_time_days > 14 AND reminder_type = 'SMS'), 6)
                                                                                            AS rate_sms_15plus,
    ROUND(SUM(t.held_no_reminder * (b.rate_none - b.rate_sms)), 0)                          AS noshows_avoided_period,
    ROUND(SUM(t.held_no_reminder * (b.rate_none - b.rate_sms)) * 12.0 / 23, 0)              AS noshows_avoided_per_year,
    ROUND(SUM(t.held_no_reminder * (b.rate_none - b.rate_sms) * t.visit_value) * 12.0 / 23, 0) AS revenue_recovered_per_year_usd
FROM target t
JOIN band_rates b ON b.lead_band = t.lead_band;

-- =====================================================================================
-- Q26. Recommendation 2 sizing - fix Orthopedics provider templates. Excess clinic
--      cancellations = Ortho appointments x (Ortho rate - rate in all other departments).
-- =====================================================================================
-- @name: q26_rec2_ortho_template_impact
WITH r AS (
    SELECT
        SUM(CASE WHEN department_id = 'ORTH' THEN 1 ELSE 0 END)                       AS ortho_appts,
        SUM(CASE WHEN department_id = 'ORTH' THEN is_clinic_cancel ELSE 0 END)        AS ortho_clinic_cancels,
        1.0 * SUM(CASE WHEN department_id = 'ORTH' THEN is_clinic_cancel ELSE 0 END)
            / SUM(CASE WHEN department_id = 'ORTH' THEN 1 ELSE 0 END)                 AS ortho_rate,
        1.0 * SUM(CASE WHEN department_id <> 'ORTH' THEN is_clinic_cancel ELSE 0 END)
            / SUM(CASE WHEN department_id <> 'ORTH' THEN 1 ELSE 0 END)                AS other_rate,
        MAX(CASE WHEN department_id = 'ORTH' THEN visit_value END)                    AS visit_value
    FROM v_appointments
), top2 AS (
    SELECT SUM(share_of_dept_cancellations) AS share FROM (
        SELECT 1.0 * SUM(a.is_clinic_cancel) / SUM(SUM(a.is_clinic_cancel)) OVER () AS share_of_dept_cancellations
        FROM v_appointments a WHERE a.department_id = 'ORTH' AND a.provider_id IS NOT NULL
        GROUP BY a.provider_id ORDER BY 1 DESC LIMIT 2
    )
)
SELECT
    ortho_appts, ortho_clinic_cancels,
    ROUND(ortho_rate, 6)                                               AS ortho_clinic_cancel_rate,
    ROUND(other_rate, 6)                                               AS other_dept_clinic_cancel_rate,
    ROUND(ortho_rate / other_rate, 1)                                  AS ratio,
    ROUND(top2.share, 6)                                               AS top2_provider_share,
    ROUND(ortho_appts * (ortho_rate - other_rate), 0)                  AS excess_cancels_period,
    ROUND(ortho_appts * (ortho_rate - other_rate) * 12.0 / 23, 0)      AS excess_cancels_per_year,
    ROUND(ortho_appts * (ortho_rate - other_rate) * 12.0 / 23 * visit_value, 0) AS visit_value_at_risk_per_year_usd
FROM r CROSS JOIN top2;

-- =====================================================================================
-- Q27. Recommendation 3 sizing - post-discharge follow-up for the two service lines with the
--      highest readmission rates. Assumption: a structured 48-hour call + 7-day follow-up visit
--      prevents 15% of their readmissions. Annualized x 12/22 (index discharges Jan 2025-Oct 2026).
-- =====================================================================================
-- @name: q27_rec3_readmission_impact
WITH sl AS (
    SELECT service_line, SUM(is_index_stay) AS index_stays, SUM(readmit_30d) AS readmissions,
           1.0 * SUM(readmit_30d) / SUM(is_index_stay) AS rate
    FROM v_admissions GROUP BY service_line HAVING SUM(is_index_stay) > 0
), top2 AS (
    SELECT * FROM sl ORDER BY rate DESC LIMIT 2
), readmit_los AS (
    -- average LOS of the readmission stays that follow a top-2 index stay
    SELECT AVG(nxt.los_days) AS avg_los
    FROM v_admissions idx
    JOIN v_admissions nxt
      ON nxt.patient_id = idx.patient_id
     AND nxt.admit_date = (SELECT MIN(a2.admit_date) FROM admissions a2
                           WHERE a2.patient_id = idx.patient_id AND a2.admit_date >= idx.discharge_date
                             AND a2.admission_id <> idx.admission_id)
    WHERE idx.readmit_30d = 1 AND idx.service_line IN (SELECT service_line FROM top2) AND nxt.los_days IS NOT NULL
)
SELECT
    (SELECT GROUP_CONCAT(service_line, ' + ') FROM top2)                          AS target_service_lines,
    SUM(index_stays)                                                              AS index_stays,
    SUM(readmissions)                                                             AS readmissions,
    ROUND(1.0 * SUM(readmissions) / SUM(index_stays), 6)                          AS combined_readmit_rate,
    (SELECT ROUND(1.0 * SUM(readmit_30d) / SUM(is_index_stay), 6) FROM v_admissions) AS hospital_readmit_rate,
    ROUND(SUM(readmissions) * 12.0 / 22, 0)                                       AS readmissions_per_year,
    ROUND(SUM(readmissions) * 12.0 / 22 * 0.15, 0)                                AS readmissions_avoided_per_year,
    ROUND((SELECT avg_los FROM readmit_los), 2)                                   AS avg_readmission_los,
    ROUND(SUM(readmissions) * 12.0 / 22 * 0.15 * (SELECT avg_los FROM readmit_los), 0) AS bed_days_freed_per_year
FROM top2;

-- =====================================================================================
-- Q28. Year over year: Jan-Nov 2025 vs Jan-Nov 2026 (same months, fair comparison)
-- =====================================================================================
-- @name: q28_year_over_year
SELECT
    year,
    COUNT(*)                                                    AS appointments,
    SUM(is_completed)                                           AS completed_visits,
    ROUND(1.0 * SUM(is_noshow) / SUM(is_held), 6)               AS no_show_rate,
    ROUND(1.0 * SUM(CASE WHEN reminder_type = 'SMS' THEN 1 ELSE 0 END)
              / SUM(CASE WHEN lead_time_days >= 2 THEN 1 ELSE 0 END), 6) AS sms_share_of_2plus_day_bookings
FROM v_appointments
WHERE CAST(strftime('%m', scheduled_date) AS INTEGER) <= 11
GROUP BY year
ORDER BY year;

-- =====================================================================================
-- Q29. Inpatient summary (for KPI tiles and the report)
-- =====================================================================================
-- @name: q29_inpatient_summary
SELECT
    COUNT(*)                                                     AS admissions,
    SUM(CASE WHEN discharge_status = 'Discharged' THEN 1 ELSE 0 END) AS discharges,
    ROUND(AVG(los_days), 2)                                      AS alos_days,
    SUM(is_index_stay)                                           AS index_stays,
    SUM(readmit_30d)                                             AS readmissions,
    ROUND(1.0 * SUM(readmit_30d) / SUM(is_index_stay), 6)        AS readmit_rate,
    ROUND(1.0 * SUM(CASE WHEN admit_source = 'ER' THEN 1 ELSE 0 END) / COUNT(*), 6) AS er_share
FROM v_admissions;
