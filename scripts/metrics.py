"""
metrics.py - shared helper: reads sql/results/*.csv and builds the key numbers,
findings and recommendation text used by the dashboard (03), Excel About sheet (04)
and the report/README (05). Keeping it in one place guarantees every surface
quotes the same computed numbers.
"""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "sql" / "results"


def load(name):
    with open(RES / f"{name}.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k, v in r.items():
            if v is None or v == "":
                r[k] = None
                continue
            try:
                r[k] = int(v)
            except ValueError:
                try:
                    r[k] = float(v)
                except ValueError:
                    pass
    return rows


def pct(x, d=1):
    return f"{x * 100:.{d}f}%"


def pts(x):
    return f"{x * 100:.1f} pts"


def num(x):
    return f"{int(round(x)):,}"


def money(x):
    if abs(x) >= 1e6:
        return f"${x / 1e6:.2f}M"
    if abs(x) >= 1e3:
        return f"${x / 1e3:,.0f}K"
    return f"${x:,.0f}"


def key_numbers():
    k = {}
    v = load("q01_volume_summary")[0]
    k.update(appointments=v["appointments_scheduled"], completed=v["completed_visits"], held=v["held_appointments"],
             no_shows=v["no_shows"], noshow_rate=v["no_show_rate"], unique_patients=v["unique_patients"],
             unique_seen=v["unique_patients_seen"], visits_per_patient=v["visits_per_patient_seen"],
             first_date=v["first_date"], last_date=v["last_date"], clinic_days=v["clinic_days"])
    mix = {r["status"]: r for r in load("q02_outcome_mix")}
    k["mix"] = mix
    dept = load("q03_noshow_by_department")
    k["dept_top"], k["dept_second"], k["dept_low"] = dept[0], dept[1], dept[-1]
    lead = load("q06_noshow_by_lead_time")
    k["lead"] = {r["lead_time_band"]: r for r in lead}
    k["share_15plus"] = sum(r["share_of_appointments"] for r in lead if r["lead_time_band"] in ("15-30 days", "31-60 days", "61+ days"))
    rem = {r["reminder_type"]: r for r in load("q07_noshow_by_reminder")}
    k["rem"] = rem
    dow = {r["weekday"]: r for r in load("q04_noshow_by_weekday")}
    k["dow"] = dow
    k["dow_best"] = min(dow.values(), key=lambda r: r["no_show_rate"])
    hb = {r["hour_band"]: r for r in load("q05_noshow_by_hour_band")}
    k["hour"] = hb
    age = {r["age_band"]: r for r in load("q09_noshow_by_age_band")}
    k["age"] = age
    ins = {r["insurance_type"]: r for r in load("q10_noshow_by_insurance")}
    k["ins"] = ins
    dist = {r["distance_band"]: r for r in load("q11_noshow_by_distance")}
    k["dist"] = dist
    util = load("q15_utilization_by_department")
    tot_cap = sum(r["capacity_slots"] for r in util)
    tot_comp = sum(r["completed_visits"] for r in util)
    k["util"] = util
    k["util_overall"] = tot_comp / tot_cap
    k["util_low"] = min(util, key=lambda r: r["utilization"])
    k["util_high"] = max(util, key=lambda r: r["utilization"])
    cc = load("q16_clinic_cancellations_by_department")
    k["cc_top"] = cc[0]
    lost = {r["department_name"]: r for r in load("q18_lost_capacity")}
    k["lost_all"] = lost["All departments"]
    k["lost"] = lost
    yoy = load("q28_year_over_year")
    k["yoy"] = {r["year"]: r for r in yoy}
    ip = load("q29_inpatient_summary")[0]
    k["ip"] = ip
    alos = load("q21_alos_by_service_line")
    k["alos"] = alos
    losd = {r["los_bucket"]: r for r in load("q22_los_distribution")}
    k["los_dist"] = losd
    rsl = load("q23_readmissions_by_service_line")
    k["readmit_sl"] = rsl
    rdisp = load("q24_readmissions_by_disposition")
    k["readmit_disp"] = {r["discharge_disposition"]: r for r in rdisp}
    k["readmit_disp_rows"] = rdisp
    k["r1"] = load("q25_rec1_sms_reminder_impact")[0]
    k["r2"] = load("q26_rec2_ortho_template_impact")[0]
    k["r3"] = load("q27_rec3_readmission_impact")[0]
    monthly = load("q13_monthly_volume")
    k["monthly"] = monthly
    k["peak_month"] = max(monthly, key=lambda r: r["completed"])
    k["low_month"] = min(monthly, key=lambda r: r["completed"])
    demo = load("q19_patient_demographics")
    k["demo"] = demo
    return k


def findings(k):
    """Numbered findings, plain text (shared by dashboard insights and report/README)."""
    top, low = k["dept_top"], k["dept_low"]
    l02, l61 = k["lead"]["0-2 days"], k["lead"]["61+ days"]
    r1 = k["r1"]
    r2 = k["r2"]
    rsl = k["readmit_sl"]
    snf = k["readmit_disp"].get("SNF")
    return [
        f"The overall no-show rate is {pct(k['noshow_rate'])} ({num(k['no_shows'])} no-shows across {num(k['held'])} held "
        f"appointments). {top['department_name']} is highest at {pct(top['no_show_rate'])}, "
        f"{pts(top['diff_vs_hospital'])} above the hospital rate; {low['department_name']} is lowest at {pct(low['no_show_rate'])}.",
        f"No-shows climb steadily with lead time: {pct(l02['no_show_rate'])} for visits booked 0-2 days out versus "
        f"{pct(l61['no_show_rate'])} for visits booked 61+ days out. {pct(k['share_15plus'], 0)} of appointments are booked "
        f"more than 14 days ahead.",
        f"For appointments booked 15+ days out, SMS-reminded visits no-show at {pct(r1['rate_sms_15plus'])} versus "
        f"{pct(r1['rate_no_reminder_15plus'])} with no reminder - yet {num(r1['appts_15plus_no_reminder'])} of these "
        f"appointments ({pct(r1['share_15plus_no_reminder'], 0)}) received no reminder at all.",
        f"Orthopedics has a clinic-initiated cancellation rate of {pct(r2['ortho_clinic_cancel_rate'])}, "
        f"{r2['ratio']:.1f}x the {pct(r2['other_dept_clinic_cancel_rate'])} seen in other departments; two surgeons account "
        f"for {pct(r2['top2_provider_share'], 0)} of those cancellations.",
        f"The 30-day unplanned readmission rate is {pct(k['ip']['readmit_rate'])}. {rsl[0]['service_line']} "
        f"({pct(rsl[0]['readmit_rate'])}) and {rsl[1]['service_line']} ({pct(rsl[1]['readmit_rate'])}) run well above it, "
        f"as do discharges to a skilled nursing facility ({pct(snf['readmit_rate'])}).",
    ]


def recommendations(k):
    r1, r2, r3 = k["r1"], k["r2"], k["r3"]
    return [
        {
            "title": "Send SMS reminders to every appointment booked more than 14 days out",
            "owner": "Patient Access / scheduling manager, with IT for the reminder-platform rule",
            "action": "Make SMS (with a reply-to-confirm or reschedule link) the default for all visits booked 15+ days ahead, "
                      "with a second touch 48 hours before the visit; keep phone calls for patients who opt out of text.",
            "impact": f"{num(r1['appts_15plus_no_reminder'])} appointments booked 15+ days out had no reminder. Applying the "
                      f"SMS-vs-no-reminder gap within each lead-time band to their held appointments avoids about "
                      f"{num(r1['noshows_avoided_period'])} no-shows over 23 months = {num(r1['noshows_avoided_per_year'])} per "
                      f"year (x 12/23), worth about {money(r1['revenue_recovered_per_year_usd'])} per year at each department's "
                      f"assumed visit value.",
            "math": f"sum over bands of held_no_reminder x (rate_none - rate_sms) = {num(r1['noshows_avoided_period'])}; "
                    f"x 12/23 = {num(r1['noshows_avoided_per_year'])}/yr",
            "kpi": "No-show rate for appointments booked 15+ days out; % of those appointments with a reminder sent",
        },
        {
            "title": "Fix Orthopedics provider templates and backfill bumped slots from a waitlist",
            "owner": "Orthopedics practice manager with the perioperative scheduling lead",
            "action": "Publish OR block schedules before clinic templates open (6-8 weeks out), stop booking clinic sessions "
                      "that overlap tentative OR time for the two surgeons driving cancellations, and offer freed slots to a "
                      "waitlist automatically.",
            "impact": f"Orthopedics cancels {pct(r2['ortho_clinic_cancel_rate'])} of its own appointments vs "
                      f"{pct(r2['other_dept_clinic_cancel_rate'])} elsewhere. Bringing it to the hospital norm removes about "
                      f"{num(r2['excess_cancels_per_year'])} clinic cancellations per year "
                      f"({num(r2['ortho_appts'])} appointments x {pts(r2['ortho_clinic_cancel_rate'] - r2['other_dept_clinic_cancel_rate'])} "
                      f"x 12/23), protecting about {money(r2['visit_value_at_risk_per_year_usd'])} in visit value per year.",
            "math": f"{num(r2['ortho_appts'])} x ({pct(r2['ortho_clinic_cancel_rate'])} - {pct(r2['other_dept_clinic_cancel_rate'])}) "
                    f"x 12/23 = {num(r2['excess_cancels_per_year'])}/yr",
            "kpi": "Clinic-initiated cancellation rate by provider (target: at or below the hospital average)",
        },
        {
            "title": f"Post-discharge follow-up program for {r3['target_service_lines']}",
            "owner": "Case management / transitions-of-care nurse lead, with Cardiology and Pulmonary medical directors",
            "action": "Call every patient within 48 hours of discharge, book a clinic follow-up within 7 days before the "
                      "patient leaves, and add a medication reconciliation and SNF hand-off checklist for these lines.",
            "impact": f"These two lines produced {num(r3['readmissions'])} readmissions from {num(r3['index_stays'])} index "
                      f"stays ({pct(r3['combined_readmit_rate'])} vs {pct(r3['hospital_readmit_rate'])} hospital-wide), about "
                      f"{num(r3['readmissions_per_year'])} per year. Assuming the program prevents 15% of them: about "
                      f"{num(r3['readmissions_avoided_per_year'])} readmissions and {num(r3['bed_days_freed_per_year'])} bed-days "
                      f"avoided per year.",
            "math": f"{num(r3['readmissions'])} x 12/22 = {num(r3['readmissions_per_year'])}/yr; x 15% = "
                    f"{num(r3['readmissions_avoided_per_year'])}; x {r3['avg_readmission_los']:.1f}-day avg readmission LOS = "
                    f"{num(r3['bed_days_freed_per_year'])} bed-days",
            "kpi": "30-day unplanned readmission rate for the two lines; % of discharges with a 7-day follow-up visit completed",
        },
    ]
