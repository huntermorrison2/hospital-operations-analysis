# Findings and Recommendations: Outpatient Access and Inpatient Operations

Riverbend Community Hospital (fictional) · Prepared by Hunter Morrison · Data as of 2026-11-30 · Synthetic data

## Executive summary

- No-shows are the largest source of lost outpatient capacity: 17.4% of held appointments (7,693 visits), about $1.49M in visit value over 23 months ($776K a year at assumed visit values). Clinics complete 71.2% of slot capacity against an 85% target.
- The strongest controllable drivers are booking lead time and reminders: no-shows rise from 9.5% (booked 0-2 days out) to 25.5% (61+ days), and visits booked 15+ days out with no reminder no-show at 25.5% vs 16.9% with SMS.
- Orthopedics cancels 6.8% of its own appointments (3.6x other departments); two surgeons account for 69% of them - a template problem, not a demand problem.
- Inpatient 30-day unplanned readmissions run at 12.1%; Cardiology + Pulmonary together produced 233 readmissions (20.1% of their index stays).

Three recommendations below are sized from the data: about 382 fewer no-shows a year from SMS reminders, about 118 fewer clinic cancellations a year in Orthopedics, and about 19 avoided readmissions a year from post-discharge follow-up.

## Business problem

Riverbend Community Hospital (fictional) runs ten outpatient departments and an inpatient unit. Leadership wants to improve scheduling, reduce missed appointments and understand utilization: how many visits are lost, why, where to act first, and what that is worth. On the inpatient side, the questions are which service lines drive length of stay and 30-day readmissions.

## Data and method

- Sources (synthetic): 50,311 outpatient appointments for 14,466 patients across 10 departments (2025-01-02 to 2026-11-30, 488 clinic days), and 4,274 inpatient admissions, exported with realistic quality problems.
- Cleaning (Python, scripts/02_clean_data.py): removed exact and near-duplicate rows and stale 'Scheduled' snapshots, test patients and future appointments; standardized department, payer, status, reminder and disposition aliases; unified three date formats; nulled impossible values (birth years implying age > 110, booking after the visit, discharge before admission). Every rule and row count is in data/cleaning_log.md.
- Analysis (SQLite): 17 post-load data-quality checks, then 29 commented business questions in sql/03_analysis.sql using joins, CTEs, CASE, and window functions (LEAD for readmissions, RANK, moving averages, LAG for year-over-year).
- Delivery: Excel workbook with live COUNTIFS/SUMIFS/AVERAGEIFS summaries, an interactive HTML dashboard, and this report. All numbers here are generated from the SQL results.

## Findings

**1. No-show rate.** The overall no-show rate is 17.4% (7,693 no-shows across 44,166 held appointments). Behavioral Health is highest at 27.1%, 9.7 pts above the hospital rate; Imaging is lowest at 10.6%.

*Why it matters:* A held slot that ends in a no-show cannot be refilled, so it is pure lost capacity: staff and rooms are paid for, the visit is not billed, and the patient's care is delayed.

**2. Lead time.** No-shows climb steadily with lead time: 9.5% for visits booked 0-2 days out versus 25.5% for visits booked 61+ days out. 59% of appointments are booked more than 14 days ahead.

*Why it matters:* Long waits are an access problem in their own right, and the longer a slot sits on the calendar the more likely the patient's situation changes or the visit is forgotten.

**3. Reminders.** For appointments booked 15+ days out, SMS-reminded visits no-show at 16.9% versus 25.5% with no reminder - yet 9,969 of these appointments (34%) received no reminder at all. The gap holds inside every lead-time band (see sql/results/q08_reminder_by_lead_time.csv). As SMS coverage of bookings made 2+ days out rose from 37% (Jan-Nov 2025) to 54% (Jan-Nov 2026), the no-show rate fell from 18.1% to 16.8%.

*Why it matters:* Reminders are cheap, already deployed for part of the schedule, and the effect is consistent across lead times - the fastest lever available.

**4. When visits are scheduled.** Mondays (19.8%) and slots before 9 AM (20.3%) have the highest no-show rates, versus 15.7% on Wednesdays and 17.0% for 9-11 AM slots.

*Why it matters:* Targeted overbooking or waitlist backfill can be concentrated on the specific sessions where slots are most likely to go empty.

**5. Access barriers.** No-show rates are highest for patients aged 18-25 (25.5%) and 26-34 (23.6%), for self-pay (25.7%) and Medicaid (23.2%) coverage versus Medicare (12.3%), and for patients living 30+ miles away (21.0% vs 16.2% under 5 miles).

*Why it matters:* These are signals of access barriers - transportation, hourly jobs without paid leave, coverage churn - rather than patient fault. They point to telehealth options, evening slots and transportation help, not penalties.

**6. Capacity and lost value.** Slot utilization is 71.2% overall versus an 85% target, from 60.8% in Behavioral Health to 80.7% in Imaging. No-shows forgo about $1.49M of visit value and late cancellations another $410K over the period.

*Why it matters:* Every department already books more appointments than it has slots, so the gap to target is lost to no-shows and cancellations - recovering slots is cheaper than adding capacity.

**7. Clinic-initiated cancellations.** Orthopedics has a clinic-initiated cancellation rate of 6.8%, 3.6x the 1.9% seen in other departments; two surgeons account for 69% of those cancellations.

*Why it matters:* Clinic cancellations push patients to the back of a long queue and erode trust; when they cluster on two providers the fix is the template and OR-block process, not more staff.

**8. Inpatient length of stay.** Average length of stay is 4.33 days across 4,243 discharges; Behavioral Health is longest at 8.0 days. Stays of 8+ days are 11.5% of discharges but 29.1% of patient days.

*Why it matters:* The long tail drives bed occupancy; discharge-planning effort is best spent on the small number of long stays.

**9. Readmissions.** The 30-day unplanned readmission rate is 12.1%. Cardiology (21.0%) and Pulmonary (18.9%) run well above it, as do discharges to a skilled nursing facility (20.2%).

*Why it matters:* Readmissions are costly, often preventable with better transitions of care, and are tracked by payers; the concentration in two service lines and in SNF discharges makes a targeted program feasible.

## Recommendations

### 1. Send SMS reminders to every appointment booked more than 14 days out

- **Action:** Make SMS (with a reply-to-confirm or reschedule link) the default for all visits booked 15+ days ahead, with a second touch 48 hours before the visit; keep phone calls for patients who opt out of text.
- **Owner:** Patient Access / scheduling manager, with IT for the reminder-platform rule
- **Expected impact:** 9,969 appointments booked 15+ days out had no reminder. Applying the SMS-vs-no-reminder gap within each lead-time band to their held appointments avoids about 732 no-shows over 23 months = 382 per year (x 12/23), worth about $81K per year at each department's assumed visit value.
- **Arithmetic:** sum over bands of held_no_reminder x (rate_none - rate_sms) = 732; x 12/23 = 382/yr
- **KPI to track:** No-show rate for appointments booked 15+ days out; % of those appointments with a reminder sent

### 2. Fix Orthopedics provider templates and backfill bumped slots from a waitlist

- **Action:** Publish OR block schedules before clinic templates open (6-8 weeks out), stop booking clinic sessions that overlap tentative OR time for the two surgeons driving cancellations, and offer freed slots to a waitlist automatically.
- **Owner:** Orthopedics practice manager with the perioperative scheduling lead
- **Expected impact:** Orthopedics cancels 6.8% of its own appointments vs 1.9% elsewhere. Bringing it to the hospital norm removes about 118 clinic cancellations per year (4,582 appointments x 4.9 pts x 12/23), protecting about $31K in visit value per year.
- **Arithmetic:** 4,582 x (6.8% - 1.9%) x 12/23 = 118/yr
- **KPI to track:** Clinic-initiated cancellation rate by provider (target: at or below the hospital average)

### 3. Post-discharge follow-up program for Cardiology + Pulmonary

- **Action:** Call every patient within 48 hours of discharge, book a clinic follow-up within 7 days before the patient leaves, and add a medication reconciliation and SNF hand-off checklist for these lines.
- **Owner:** Case management / transitions-of-care nurse lead, with Cardiology and Pulmonary medical directors
- **Expected impact:** These two lines produced 233 readmissions from 1,158 index stays (20.1% vs 12.1% hospital-wide), about 127 per year. Assuming the program prevents 15% of them: about 19 readmissions and 92 bed-days avoided per year.
- **Arithmetic:** 233 x 12/22 = 127/yr; x 15% = 19; x 4.8-day avg readmission LOS = 92 bed-days
- **KPI to track:** 30-day unplanned readmission rate for the two lines; % of discharges with a 7-day follow-up visit completed

## Limitations

- All data is synthetic, generated by scripts/01_generate_data.py with planted patterns; magnitudes illustrate the method and are not benchmarks for any real hospital.
- Visit values are assumptions (average expected net revenue per completed visit by department), so dollar figures are order-of-magnitude sizing, not a revenue forecast.
- Reminder, age, insurance and distance comparisons are observational. Reminder impact is estimated within lead-time bands, but other differences between reminded and non-reminded patients may remain - a pilot with a control group should confirm it.
- Insurance type is the patient's current coverage applied to all visits; real data would use coverage at the date of service.
- Readmissions are all-cause and unplanned (non-elective), observed only within this hospital; readmissions elsewhere are not visible. The 15% readmission reduction in Recommendation 3 is an assumption to be validated.
- Utilization uses a fixed daily slot capacity per department; real templates vary by provider and session.
