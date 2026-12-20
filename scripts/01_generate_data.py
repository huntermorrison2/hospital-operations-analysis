"""
01_generate_data.py - Generate the synthetic "as exported" raw data for
Riverbend Community Hospital (a fictional organization).

Everything in data/raw/ is synthetic. No real patients, providers or
facilities are represented. The generator is seeded (random.seed(42)) so the
whole project rebuilds byte-for-byte.

Outputs (data/raw/):
  departments.csv               outpatient departments, daily slot capacity, visit value
  providers.csv                 providers (no names - role labels only)
  zip_reference.csv             service-area zip codes -> area name, miles to campus
  patients.csv                  patient master (one row per patient, with export noise)
  appointments_export_2025.csv  outpatient appointments scheduled in 2025
  appointments_export_2026.csv  outpatient appointments scheduled 2026-01-01 onward
                                (includes future "Scheduled" rows past the as-of date)
  admissions.csv                inpatient admissions

Key modelling assumptions (documented so the planted patterns are explicit):
  * Period: appointments scheduled 2025-01-02 .. 2026-11-30; as-of date 2026-11-30.
  * Clinics run Monday-Friday, closed on six federal holidays per year.
  * Daily bookings per department ~= daily slot capacity x 1.03 x seasonality x noise.
    Winter (Dec-Feb respiratory season) runs higher, July lower; Pediatrics peaks in
    August (school physicals). 2026 volume is ~3% above 2025.
  * Lead time (days from booking to visit) depends on appointment type and department
    backlog: new-patient specialty visits wait longest (Dermatology, Gastroenterology,
    Cardiology), follow-ups are typically booked 3-6 weeks out at the prior visit,
    and ~12% of visits are same/next-day (sick visits, mostly Primary Care/Pediatrics).
  * Reminder program: SMS coverage grows from ~38% (2025) to ~55% (2026) of
    appointments booked 2+ days out; phone-call reminders shrink.
  * No-show probability is a logistic model. Positive terms (higher risk): long lead
    time, no reminder, Behavioral Health, Monday, slots before 9 AM, ages 18-34,
    Medicaid / self-pay coverage, living 30+ miles from campus, new-patient visits.
    These represent ACCESS BARRIERS (transportation, inflexible work hours, coverage
    churn, forgetting a visit booked months ago) - not patient fault.
  * Orthopedics has elevated clinic-initiated cancellations driven by two surgeons
    whose clinic blocks are bumped by OR time (a provider-template problem).
  * Inpatient LOS is log-normal by service line with a long tail; 30-day unplanned
    readmissions are concentrated in Cardiology (heart failure) and Pulmonary (COPD),
    and after discharge to a skilled nursing facility or against medical advice.
"""
import csv
import math
import random
from datetime import date, datetime, timedelta
from pathlib import Path

random.seed(42)

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

START = date(2025, 1, 1)
AS_OF = date(2026, 11, 30)
FUTURE_END = date(2027, 2, 26)  # export also contains appointments booked for the future

HOLIDAYS = {
    date(2025, 1, 1), date(2025, 5, 26), date(2025, 7, 4), date(2025, 9, 1), date(2025, 11, 27), date(2025, 12, 25),
    date(2026, 1, 1), date(2026, 5, 25), date(2026, 7, 3), date(2026, 9, 7), date(2026, 11, 26), date(2026, 12, 25),
    date(2027, 1, 1),
}

# ---------------------------------------------------------------- departments
# id, name, daily slot capacity, avg expected net revenue per completed visit (assumption),
# no-show log-odds offset, clinic-cancel rate, new-patient median lead days, open hour
DEPTS = [
    ("PC",    "Primary Care",       22, 165, 0.00, 0.018, 12, 8),
    ("CARD",  "Cardiology",          8, 285, -0.20, 0.028, 24, 8),
    ("ORTH",  "Orthopedics",         9, 260, -0.15, 0.000, 18, 8),   # clinic cancels set per provider
    ("BH",    "Behavioral Health",  10, 150, 0.55, 0.020, 21, 8),
    ("PEDS",  "Pediatrics",         10, 150, 0.05, 0.015, 7, 8),
    ("DERM",  "Dermatology",         7, 190, -0.25, 0.020, 35, 8),
    ("OBGYN", "OB/GYN",              8, 210, -0.05, 0.022, 16, 8),
    ("IMG",   "Imaging",             9, 320, -0.45, 0.012, 6, 7),
    ("PT",    "Physical Therapy",   10, 120, 0.10, 0.015, 8, 7),
    ("GI",    "Gastroenterology",    6, 300, -0.15, 0.025, 28, 8),
]
DEPT = {d[0]: d for d in DEPTS}

# Messy department spellings as they appear in the scheduling export
DEPT_ALIASES = {
    "PC": ["Primary Care", "PRIMARY CARE", "primary care", "Primary Care ", "Family Medicine"],
    "CARD": ["Cardiology", "CARDIOLOGY", "cardiology", "Cardio"],
    "ORTH": ["Orthopedics", "ORTHOPEDICS", "Ortho", "Orthopaedics"],
    "BH": ["Behavioral Health", "BEHAVIORAL HEALTH", "Behavioral Hlth", "behavioral health "],
    "PEDS": ["Pediatrics", "PEDIATRICS", "Peds", " pediatrics"],
    "DERM": ["Dermatology", "DERMATOLOGY", "Derm"],
    "OBGYN": ["OB/GYN", "OBGYN", "Ob-Gyn", "ob/gyn"],
    "IMG": ["Imaging", "IMAGING", "Radiology/Imaging", "imaging"],
    "PT": ["Physical Therapy", "PHYSICAL THERAPY", "Phys Therapy", "PT"],
    "GI": ["Gastroenterology", "GASTROENTEROLOGY", "GI", "Gastro"],
}

# ---------------------------------------------------------------- providers
PROV_COUNTS = {"PC": 7, "CARD": 3, "ORTH": 4, "BH": 5, "PEDS": 4, "DERM": 2, "OBGYN": 3, "IMG": 3, "PT": 4, "GI": 2}
CREDS = {"PC": ["MD", "DO", "NP", "MD", "PA", "MD", "NP"], "CARD": ["MD", "MD", "NP"], "ORTH": ["MD", "MD", "PA", "DO"],
         "BH": ["PhD", "LCSW", "MD", "LCSW", "PMHNP"], "PEDS": ["MD", "MD", "NP", "DO"], "DERM": ["MD", "PA"],
         "OBGYN": ["MD", "CNM", "DO"], "IMG": ["RT", "RT", "RT"], "PT": ["DPT", "DPT", "PTA", "DPT"], "GI": ["MD", "MD"]}
providers = []
pid_n = 1
for d in DEPTS:
    for i in range(PROV_COUNTS[d[0]]):
        providers.append({
            "provider_id": f"PR{pid_n:03d}",
            "provider_label": f"{d[0]}-{i + 1:02d}",
            "credential": CREDS[d[0]][i],
            "department_id": d[0],
            "fte": random.choice([1.0, 1.0, 1.0, 0.8, 0.9, 0.6]),
        })
        pid_n += 1
PROV_BY_DEPT = {d[0]: [p for p in providers if p["department_id"] == d[0]] for d in DEPTS}
# Orthopedics: two surgeons (the MDs) have clinic blocks bumped by OR schedule changes
ORTH_SURGEONS = {PROV_BY_DEPT["ORTH"][0]["provider_id"], PROV_BY_DEPT["ORTH"][1]["provider_id"]}

# ---------------------------------------------------------------- zip reference (fictional service area)
ZIPS = [
    ("47101", "Riverbend - Downtown", 1.8), ("47102", "Riverbend - Eastside", 3.2), ("47103", "Riverbend - Northgate", 4.1),
    ("47108", "Millbrook", 7.5), ("47110", "Cedar Hollow", 9.9), ("47114", "Lakeport", 12.6),
    ("47120", "Fairview Township", 16.4), ("47123", "Orchard Valley", 21.0), ("47131", "Pine Ridge", 27.8),
    ("47140", "Hollis County - North", 33.5), ("47145", "Hollis County - South", 38.9), ("47152", "Granite Falls", 46.2),
]
ZIP_W = [14, 13, 11, 10, 9, 8, 7, 6, 6, 6, 5, 5]


def distance_band(miles):
    if miles < 5:
        return "Under 5 mi"
    if miles < 15:
        return "5-14 mi"
    if miles < 30:
        return "15-29 mi"
    return "30+ mi"


ZIP_MILES = {z[0]: z[2] for z in ZIPS}

# ---------------------------------------------------------------- patients
N_POOL = 19000


def draw_age():
    r = random.random()
    if r < 0.17:
        return random.randint(0, 17)
    if r < 0.30:
        return random.randint(18, 29)
    if r < 0.46:
        return random.randint(30, 44)
    if r < 0.66:
        return random.randint(45, 59)
    if r < 0.86:
        return random.randint(60, 74)
    return min(99, int(75 + random.expovariate(1 / 7)))


def draw_payer(age):
    """Return (payer name as a canonical label). Insurance correlates with age."""
    r = random.random()
    if age >= 65:
        if r < 0.52: return "Medicare"
        if r < 0.80: return "Humana Medicare Advantage"
        if r < 0.86: return "Medicaid"  # dual eligible
        if r < 0.95: return random.choice(["BCBS", "Aetna", "UnitedHealthcare"])
        return "Tricare"
    if age < 18:
        if r < 0.42: return "Medicaid"
        if r < 0.94: return random.choice(["BCBS", "Aetna", "UnitedHealthcare", "Cigna", "BCBS"])
        if r < 0.97: return "Self-pay"
        return "Tricare"
    if r < 0.21: return "Medicaid"
    if r < 0.30: return "Self-pay"
    if r < 0.34: return random.choice(["Tricare", "Workers Comp"])
    if r < 0.37: return "Medicare"  # disability
    return random.choice(["BCBS", "BCBS", "Aetna", "UnitedHealthcare", "Cigna"])


PAYER_RAW_ALIASES = {
    "BCBS": ["BCBS", "Blue Cross Blue Shield", " bcbs ", "BlueCross BlueShield"],
    "Aetna": ["Aetna", "AETNA", "aetna"],
    "UnitedHealthcare": ["UnitedHealthcare", "UHC", "United Healthcare"],
    "Cigna": ["Cigna", "CIGNA"],
    "Medicare": ["Medicare", "MEDICARE ", "Medicare Part B"],
    "Humana Medicare Advantage": ["Humana Medicare Advantage", "Humana MA", "HUMANA MEDICARE ADV"],
    "Medicaid": ["Medicaid", "MEDICAID", "medicaid", "Medicaid Managed Care"],
    "Self-pay": ["Self-pay", "Self Pay", "SELF-PAY", "Uninsured"],
    "Tricare": ["Tricare", "TRICARE"],
    "Workers Comp": ["Workers Comp", "Workers' Compensation"],
}

patients = []
for i in range(N_POOL):
    age = draw_age()
    if age < 18:
        sex = random.choice(["F", "M"])
    else:
        sex = "F" if random.random() < 0.56 else "M"
    z = random.choices(ZIPS, weights=ZIP_W)[0]
    lang_r = random.random()
    lang = "English" if lang_r < 0.84 else ("Spanish" if lang_r < 0.95 else random.choice(["Vietnamese", "Arabic", "Haitian Creole", "Polish"]))
    patients.append({
        "patient_id": f"P{100001 + i}",
        "age": age,  # age as of 2026
        "birth_year": 2026 - age,
        "sex": sex,
        "zip": z[0],
        "payer": draw_payer(age),
        "lang": lang,
        "activity": random.lognormvariate(0, 0.9),
        "established": random.random() < 0.68,
    })
P_BY_ID = {p["patient_id"]: p for p in patients}


def payer_type(payer):
    if payer in ("Medicare", "Humana Medicare Advantage"): return "Medicare"
    if payer == "Medicaid": return "Medicaid"
    if payer == "Self-pay": return "Self-pay"
    if payer in ("Tricare", "Workers Comp"): return "Other"
    return "Commercial"


def dept_eligibility(dept, p):
    a, s = p["age"], p["sex"]
    if dept == "PEDS": return 1.0 if a < 18 else 0.0
    if a < 18 and dept not in ("IMG", "PT", "DERM", "BH"): return 0.0
    if a < 12 and dept in ("BH", "DERM"): return 0.0
    if dept == "OBGYN":
        if s != "F" or a < 15: return 0.0
        return 3.0 if a <= 42 else (1.0 if a <= 65 else 0.3)
    if dept == "CARD": return 0.1 if a < 40 else (0.6 if a < 55 else (1.6 if a < 70 else 2.2))
    if dept == "GI": return 0.2 if a < 40 else (1.3 if a < 75 else 0.8)
    if dept == "BH": return 1.4 if a < 45 else (0.9 if a < 65 else 0.4)
    if dept == "ORTH": return 0.6 if a < 30 else (1.2 if a < 75 else 0.9)
    if dept == "PC": return 1.0 if a >= 18 else 0.0
    if dept == "IMG": return 0.3 if a < 18 else (0.8 if a < 50 else 1.4)
    if dept == "PT": return 0.4 if a < 18 else 1.0
    if dept == "DERM": return 0.8 if a < 30 else 1.0
    return 1.0


CUM = {}
for d in DEPTS:
    acc, cum = 0.0, []
    for p in patients:
        acc += p["activity"] * dept_eligibility(d[0], p)
        cum.append(acc)
    CUM[d[0]] = cum

# ---------------------------------------------------------------- appointments
SEASON = {1: 1.08, 2: 1.07, 3: 1.03, 4: 1.00, 5: 0.98, 6: 0.94, 7: 0.90, 8: 0.97, 9: 1.00, 10: 1.02, 11: 0.99, 12: 0.93}
PEDS_SEASON = {1: 1.10, 2: 1.08, 8: 1.22, 9: 1.05, 6: 0.90, 7: 0.85}
SLOT_W = {7: 0.7, 8: 1.0, 9: 1.15, 10: 1.15, 11: 1.0, 12: 0.45, 13: 0.9, 14: 1.05, 15: 1.0, 16: 0.7, 17: 0.4}


def business_days(a, b):
    d = a
    while d <= b:
        if d.weekday() < 5 and d not in HOLIDAYS:
            yield d
        d += timedelta(days=1)


slots = []  # (date, dept, time, provider_id, patient)
for day in business_days(START, FUTURE_END):
    growth = 1.03 if day.year >= 2026 else 1.0
    for d in DEPTS:
        did, cap = d[0], d[2]
        seas = PEDS_SEASON.get(day.month, SEASON[day.month]) if did == "PEDS" else SEASON[day.month]
        if did in ("PC",) and day.month in (1, 2, 12):
            seas += 0.03  # respiratory season sick visits
        n = max(0, int(round(cap * 1.03 * seas * growth * random.gauss(1.0, 0.07))))
        open_h = d[7]
        hours = [h for h in SLOT_W if h >= open_h and (h < 17 or did in ("IMG", "PT"))]
        hw = [SLOT_W[h] for h in hours]
        provs = PROV_BY_DEPT[did]
        pw = [p["fte"] for p in provs]
        for _ in range(n):
            h = random.choices(hours, weights=hw)[0]
            m = random.choice([0, 0, 15, 30, 30, 45]) if did in ("IMG", "PT") else random.choice([0, 30])
            prov = random.choices(provs, weights=pw)[0]["provider_id"]
            pat = random.choices(patients, cum_weights=CUM[did])[0]
            slots.append([day, did, h, m, prov, pat])

slots.sort(key=lambda s: (s[0], s[2], s[3], s[1]))

# Appointment type: first visit of the patient in a department in this data is "New"
# for new patients, and for ~35% of established patients (new to that specialty).
seen = set()
LEAD_FU_MEDIAN = 30


def lognorm_days(median, sigma):
    return median * math.exp(random.gauss(0, sigma))


def sigmoid(x):
    return 1 / (1 + math.exp(-x))


LEAD_EFF = [(2, -0.75), (7, -0.35), (14, 0.0), (30, 0.30), (60, 0.55), (10 ** 6, 0.80)]
AGE_EFF = [(17, 0.05), (25, 0.45), (34, 0.35), (49, 0.10), (64, -0.10), (74, -0.30), (200, -0.20)]
INS_EFF = {"Commercial": 0.0, "Medicare": -0.05, "Medicaid": 0.42, "Self-pay": 0.50, "Other": 0.05}
DIST_EFF = {"Under 5 mi": -0.05, "5-14 mi": 0.0, "15-29 mi": 0.12, "30+ mi": 0.32}
DOW_EFF = {0: 0.24, 1: 0.0, 2: -0.05, 3: 0.0, 4: 0.12}
BASE = -1.80

appts = []
for idx, (day, did, h, m, prov, pat) in enumerate(slots):
    key = (pat["patient_id"], did)
    if key not in seen:
        seen.add(key)
        is_new = (not pat["established"]) or random.random() < 0.35
    else:
        is_new = False
    if did in ("IMG",):
        is_new = random.random() < 0.55
    appt_type = "New" if is_new else "Follow-up"

    # lead time
    same_day_share = {"PC": 0.24, "PEDS": 0.26, "BH": 0.06, "OBGYN": 0.08, "IMG": 0.14}.get(did, 0.04)
    if random.random() < same_day_share:
        lead = random.choice([0, 0, 1, 1, 1, 2])
    elif is_new:
        lead = int(round(lognorm_days(DEPT[did][6], 0.65)))
    else:
        lead = int(round(lognorm_days(LEAD_FU_MEDIAN if did not in ("PT", "BH") else 12, 0.6)))
    lead = max(0, min(lead, 200))
    sched_dt = datetime(day.year, day.month, day.day, h, m)
    booked_dt = sched_dt - timedelta(days=lead, hours=random.randint(0, 9), minutes=random.randint(0, 59))
    if lead == 0:
        booked_dt = sched_dt - timedelta(minutes=random.randint(45, 300))
    lead = (sched_dt.date() - booked_dt.date()).days

    # reminder (program changes over time; nothing sent for appointments booked <2 days out)
    if lead < 2:
        reminder = "None" if random.random() < 0.93 else "Call"
    else:
        r = random.random()
        if day.year == 2025:
            reminder = "SMS" if r < 0.38 else ("Call" if r < 0.60 else "None")
        else:
            reminder = "SMS" if r < 0.55 else ("Call" if r < 0.72 else "None")

    ptype = payer_type(pat["payer"])
    dband = distance_band(ZIP_MILES[pat["zip"]])
    age_v = day.year - pat["birth_year"]

    # Stage 1: advance changes (clinic cancel, patient cancel, reschedule)
    if did == "ORTH":
        cc = 0.135 if prov in ORTH_SURGEONS else 0.03
    else:
        cc = DEPT[did][5]
    pcancel = 0.035 + min(0.08, 0.0012 * lead) + (0.015 if did == "BH" else 0.0)
    resched = 0.022 + min(0.04, 0.0006 * lead)

    if sched_dt.date() > AS_OF:
        status = "Scheduled"
        if booked_dt.date() > AS_OF:
            continue  # not yet booked at export time
    else:
        r = random.random()
        if r < cc:
            status = "Clinic cancelled"
        elif r < cc + pcancel:
            status = "Patient cancelled"
        elif r < cc + pcancel + resched:
            status = "Rescheduled"
        else:
            # Stage 2: appointment still on the schedule inside 24 hours
            x = BASE + DEPT[did][4]
            x += next(e for lim, e in LEAD_EFF if lead <= lim)
            x += {"SMS": -0.50, "Call": -0.30, "None": 0.0}[reminder]
            x += DOW_EFF[day.weekday()]
            x += 0.28 if h < 9 else (0.08 if h >= 16 else 0.0)
            x += next(e for lim, e in AGE_EFF if age_v <= lim)
            x += INS_EFF[ptype]
            x += DIST_EFF[dband]
            x += 0.15 if is_new else 0.0
            x += -0.05 if day.year == 2026 else 0.0
            p_ns = sigmoid(x)
            p_late = 0.045 + (0.015 if did == "BH" else 0.0)
            r2 = random.random()
            if r2 < p_ns:
                status = "No-show"
            elif r2 < p_ns + p_late:
                status = "Late cancel"
            else:
                status = "Completed"
    appts.append({
        "appointment_id": f"A{200001 + idx}",
        "patient_id": pat["patient_id"],
        "provider_id": prov,
        "dept": did,
        "scheduled_at": sched_dt,
        "booked_at": booked_dt,
        "appt_type": appt_type,
        "reminder": reminder,
        "status": status,
    })

# ---------------------------------------------------------------- inpatient admissions
SERVICE_LINES = [  # name, share, LOS median, LOS sigma, ER share, transfer share, readmit base
    ("Medicine", 0.30, 3.6, 0.55, 0.85, 0.05, 0.120),
    ("Cardiology", 0.16, 3.3, 0.50, 0.70, 0.10, 0.190),
    ("Pulmonary", 0.11, 4.0, 0.55, 0.88, 0.04, 0.170),
    ("General Surgery", 0.12, 3.5, 0.65, 0.50, 0.04, 0.085),
    ("Orthopedic Surgery", 0.10, 2.4, 0.45, 0.30, 0.03, 0.050),
    ("Obstetrics", 0.11, 2.2, 0.30, 0.45, 0.02, 0.025),
    ("Behavioral Health", 0.06, 6.5, 0.60, 0.70, 0.25, 0.110),
    ("Neurology", 0.04, 3.8, 0.60, 0.80, 0.15, 0.090),
]
SL = {s[0]: s for s in SERVICE_LINES}
SL_ALIASES = {
    "Medicine": ["Medicine", "MEDICINE", "Internal Medicine", "Hospitalist"],
    "Cardiology": ["Cardiology", "CARDIOLOGY", "Cardiac"],
    "Pulmonary": ["Pulmonary", "PULMONARY", "Pulmonology"],
    "General Surgery": ["General Surgery", "GEN SURGERY", "Surgery - General"],
    "Orthopedic Surgery": ["Orthopedic Surgery", "Ortho Surgery", "ORTHOPEDICS"],
    "Obstetrics": ["Obstetrics", "OB", "Labor & Delivery"],
    "Behavioral Health": ["Behavioral Health", "Psych", "BEHAVIORAL HEALTH"],
    "Neurology": ["Neurology", "NEURO", "neurology"],
}
SRC_ALIASES = {"ER": ["ER", "Emergency", "ED", "emergency room"], "Elective": ["Elective", "Scheduled", "ELECTIVE"],
               "Transfer": ["Transfer", "Xfer", "Transfer In"]}
DISP_ALIASES = {
    "Home": ["Home", "Home/Self-care", "HOME"], "Home Health": ["Home Health", "HHA", "Home w/ Home Health"],
    "SNF": ["SNF", "Skilled Nursing Facility"], "Rehab": ["Rehab", "IRF", "Inpatient Rehab"],
    "Left AMA": ["Left AMA", "AMA"], "Expired": ["Expired", "Deceased"],
    "Acute transfer": ["Acute transfer", "Transfer to another hospital"],
}
DISP_READMIT_MULT = {"Home": 0.85, "Home Health": 1.05, "SNF": 1.55, "Rehab": 0.9, "Left AMA": 1.9}
ADM_SEASON = {1: 1.18, 2: 1.14, 3: 1.04, 4: 0.97, 5: 0.94, 6: 0.92, 7: 0.92, 8: 0.94, 9: 0.96, 10: 1.0, 11: 1.03, 12: 1.12}


def sl_eligibility(sl, p):
    a, s = p["age"], p["sex"]
    if a < 18: return 0.0
    if sl == "Obstetrics": return 1.0 if (s == "F" and 18 <= a <= 42) else 0.0
    if sl == "Behavioral Health": return 1.0 if a <= 70 else 0.2
    return 0.2 if a < 40 else (0.7 if a < 60 else (1.4 if a < 75 else 1.8))


SL_CUM = {}
for s in SERVICE_LINES:
    acc, cum = 0.0, []
    for p in patients:
        acc += sl_eligibility(s[0], p)
        cum.append(acc)
    SL_CUM[s[0]] = cum


def draw_disposition(sl, age):
    if sl == "Obstetrics":
        return random.choices(["Home", "Home Health"], weights=[97, 3])[0]
    if sl == "Behavioral Health":
        return random.choices(["Home", "Left AMA", "Acute transfer", "SNF"], weights=[80, 9, 7, 4])[0]
    w = {"Home": 60, "Home Health": 15, "SNF": 10, "Rehab": 3, "Left AMA": 2.5, "Acute transfer": 3, "Expired": 1.5}
    if age >= 75:
        w["SNF"] += 12; w["Home Health"] += 6; w["Expired"] += 2; w["Home"] -= 18
    if sl == "Orthopedic Surgery":
        w["Rehab"] += 12; w["SNF"] += 6; w["Expired"] = 0.2
    if sl == "Neurology":
        w["Rehab"] += 10
    if sl == "Pulmonary":
        w["Expired"] += 1.5
    keys = list(w)
    return random.choices(keys, weights=[w[k] for k in keys])[0]


def draw_los(sl, readmit=False):
    s = SL[sl]
    los = s[2] * math.exp(random.gauss(0, s[3]))
    if random.random() < 0.015:
        los *= random.uniform(2.5, 5)  # long-stay outliers (placement delays, complications)
    if readmit:
        los *= 1.15
    return max(1, int(round(los)))


admissions = []


def add_admission(pat, sl, admit_d, source, readmit_depth=0):
    los = draw_los(sl, readmit_depth > 0)
    disch = admit_d + timedelta(days=los)
    disp = draw_disposition(sl, pat["age"])
    adm = {"patient_id": pat["patient_id"], "sl": sl, "admit": admit_d, "discharge": disch, "source": source, "disp": disp}
    admissions.append(adm)
    # unplanned readmission within 30 days?
    if disp in ("Expired", "Acute transfer"):
        return
    p = 0.85 * SL[sl][6] * DISP_READMIT_MULT.get(disp, 1.0) * (1.15 if pat["age"] >= 75 else 1.0) * (1.25 if readmit_depth else 1.0)
    if random.random() < p:
        gap = min(30, max(1, int(random.expovariate(1 / 10)) + 1))
        r_sl = sl if random.random() < 0.6 else random.choice(["Medicine", "Medicine", "Cardiology", "Pulmonary"])
        if r_sl == "Obstetrics":
            r_sl = "Medicine"
        add_admission(pat, r_sl, disch + timedelta(days=gap), "ER", readmit_depth + 1)


day = START - timedelta(days=0)
while day <= AS_OF:
    for s in SERVICE_LINES:
        lam = 6.05 * s[1] * ADM_SEASON[day.month] * (1.0 if day.weekday() < 5 else 0.75)
        if s[0] in ("Pulmonary", "Medicine") and day.month in (12, 1, 2):
            lam *= 1.12
        if s[0] in ("Orthopedic Surgery", "General Surgery") and day.weekday() >= 5:
            lam *= 0.5  # few elective cases on weekends
        # Poisson draw
        n, L, prod = 0, math.exp(-lam), random.random()
        while prod > L:
            n += 1
            prod *= random.random()
        for _ in range(n):
            pat = random.choices(patients, cum_weights=SL_CUM[s[0]])[0]
            r = random.random()
            src = "ER" if r < s[4] else ("Transfer" if r < s[4] + s[5] else "Elective")
            if src == "Elective" and day.weekday() >= 5:
                src = "ER"
            add_admission(pat, s[0], day, src)
    day += timedelta(days=1)

admissions = [a for a in admissions if a["admit"] <= AS_OF]
admissions.sort(key=lambda a: (a["admit"], a["patient_id"]))

# ---------------------------------------------------------------- write raw files with realistic export noise
used_ids = {a["patient_id"] for a in appts} | {a["patient_id"] for a in admissions}


def fmt_dt(dt):
    """Scheduling export mixes three datetime formats (system migration mid-feed)."""
    r = random.random()
    if r < 0.80:
        return dt.strftime("%Y-%m-%d %H:%M")
    if r < 0.93:
        return dt.strftime("%m/%d/%Y %I:%M %p").lstrip("0")
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def fmt_d(d):
    r = random.random()
    if r < 0.82:
        return d.strftime("%Y-%m-%d")
    if r < 0.95:
        return f"{d.month}/{d.day}/{d.year}"
    return d.strftime("%d-%b-%Y")


def alias(options, p_main=0.82):
    return options[0] if random.random() < p_main else random.choice(options[1:])


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


# departments / providers / zips (reference tables, clean apart from small issues)
write_csv(RAW / "departments.csv",
          ["department_id", "department_name", "daily_slot_capacity", "avg_visit_value_usd", "clinic_open_hour"],
          [[d[0], d[1], d[2], d[3], d[7]] for d in DEPTS])
write_csv(RAW / "providers.csv", ["provider_id", "provider_label", "credential", "department_id", "fte"],
          [[p["provider_id"], p["provider_label"], p["credential"], p["department_id"], p["fte"]] for p in providers])
write_csv(RAW / "zip_reference.csv", ["zip_code", "area_name", "miles_to_campus"], [[z[0], z[1], z[2]] for z in ZIPS])

# patients
first_booked = {}
for a in appts:
    pid = a["patient_id"]
    if pid not in first_booked or a["booked_at"] < first_booked[pid]:
        first_booked[pid] = a["booked_at"]
for a in admissions:
    pid = a["patient_id"]
    adm_dt = datetime(a["admit"].year, a["admit"].month, a["admit"].day)
    if pid not in first_booked or adm_dt < first_booked[pid]:
        first_booked[pid] = adm_dt

p_rows = []
for p in patients:
    if p["patient_id"] not in used_ids:
        continue
    if p["established"]:
        reg = date(2008, 1, 1) + timedelta(days=random.randint(0, (date(2024, 12, 31) - date(2008, 1, 1)).days))
    else:
        fb = first_booked[p["patient_id"]].date()
        reg = max(date(2024, 9, 1), fb - timedelta(days=random.randint(0, 3)))
        if fb < date(2025, 1, 1):
            reg = fb - timedelta(days=random.randint(0, 3))
    by = str(p["birth_year"])
    sex = p["sex"]
    r = random.random()
    if r < 0.03:
        sex = {"F": random.choice(["Female", "f"]), "M": random.choice(["Male", "m"])}[sex]
    elif r < 0.035:
        sex = "U"
    zipc = p["zip"] if random.random() > 0.012 else ""
    lang = p["lang"]
    r = random.random()
    if r < 0.02:
        lang = ""
    elif r < 0.05:
        lang = {"English": "ENG", "Spanish": "es"}.get(lang, lang.upper())
    payer = alias(PAYER_RAW_ALIASES[p["payer"]], 0.8)
    if random.random() < 0.006:
        payer = ""
    p_rows.append([p["patient_id"], by, sex, zipc, payer, lang, fmt_d(reg)])

# impossible values: ages > 110 and birth years in the future (keying errors)
for row in random.sample(p_rows, 6):
    row[1] = random.choice(["1899", "1902", "1907"])
for row in random.sample(p_rows, 3):
    row[1] = random.choice(["2031", "2052"])
# test patients left in the production export
for i in range(4):
    p_rows.append([f"TEST{i + 1:04d}", "1980", "U", "47101", "TEST PLAN", "English", "2025-01-02"])
# exact duplicate patient rows
for row in random.sample(p_rows, 140):
    p_rows.append(list(row))
random.shuffle(p_rows)
write_csv(RAW / "patients.csv", ["patient_id", "birth_year", "sex", "zip_code", "insurance_payer", "preferred_language", "registration_date"], p_rows)

# appointments
STATUS_ALIASES = {
    "Completed": ["Completed", "COMPLETED", "Checked Out", "completed"],
    "No-show": ["No-show", "No Show", "NO-SHOW", "noshow"],
    "Patient cancelled": ["Patient cancelled", "Cancelled - Patient", "Pt Cancel"],
    "Late cancel": ["Late cancel", "Late Cancellation (<24h)", "LATE CANCEL"],
    "Clinic cancelled": ["Clinic cancelled", "Cancelled - Clinic", "Provider Cancel"],
    "Rescheduled": ["Rescheduled", "Resched", "RESCHEDULED"],
    "Scheduled": ["Scheduled", "SCHEDULED"],
}
REM_ALIASES = {"SMS": ["SMS", "Text", "sms", "Text Message"], "Call": ["Call", "Phone", "IVR Call", "phone call"],
               "None": ["None", "N/A", "none"]}
TYPE_ALIASES = {"New": ["New", "NEW", "New Patient"], "Follow-up": ["Follow-up", "Follow Up", "FU", "follow-up"]}

test_ids = [f"TEST{i + 1:04d}" for i in range(4)]
a_rows = []
for a in appts:
    rem = alias(REM_ALIASES[a["reminder"]], 0.85)
    if random.random() < 0.018:
        rem = ""
    typ = alias(TYPE_ALIASES[a["appt_type"]], 0.85)
    if random.random() < 0.004:
        typ = ""
    prov = a["provider_id"] if random.random() > 0.004 else ""
    a_rows.append([a["appointment_id"], a["patient_id"], prov, alias(DEPT_ALIASES[a["dept"]], 0.8),
                   fmt_dt(a["scheduled_at"]), fmt_dt(a["booked_at"]), typ, rem, alias(STATUS_ALIASES[a["status"]], 0.85),
                   a["scheduled_at"]])

# booked-after-scheduled keying errors
for row in random.sample([r for r in a_rows if r[9].date() <= AS_OF], 45):
    bad = row[9] + timedelta(days=random.randint(1, 20))
    row[5] = bad.strftime("%Y-%m-%d %H:%M")
# stale snapshot rows: same appointment exported earlier while still "Scheduled"
stale = []
for row in random.sample([r for r in a_rows if r[9].date() <= AS_OF], 420):
    s = list(row)
    s[8] = "Scheduled"
    stale.append(s)
# exact duplicates
dups = [list(r) for r in random.sample(a_rows, 560)]
# near duplicates: same record re-exported with different casing / whitespace
near = []
for row in random.sample(a_rows, 190):
    s = list(row)
    s[3] = "  " + s[3].upper() + " "
    s[8] = s[8].lower()
    near.append(s)
# appointments booked for test patients
for i in range(30):
    d0 = datetime(2025, 1, 6) + timedelta(days=random.randint(0, 680), hours=9)
    a_rows.append([f"A{900001 + i}", random.choice(test_ids), "PR001", "Primary Care", d0.strftime("%Y-%m-%d %H:%M"),
                   (d0 - timedelta(days=5)).strftime("%Y-%m-%d %H:%M"), "New", "SMS", "Completed", d0])
a_rows += stale + dups + near
random.shuffle(a_rows)
a_rows.sort(key=lambda r: r[9].date())  # export roughly in date order, ties shuffled
header = ["appointment_id", "patient_id", "provider_id", "department", "scheduled_at", "booked_at", "appointment_type",
          "reminder_type", "appointment_status"]
write_csv(RAW / "appointments_export_2025.csv", header, [r[:9] for r in a_rows if r[9].year == 2025])
write_csv(RAW / "appointments_export_2026.csv", header, [r[:9] for r in a_rows if r[9].year >= 2026])

# admissions
ad_rows = []
for i, a in enumerate(admissions):
    disch = a["discharge"]
    disch_s = fmt_d(disch) if disch <= AS_OF else ""  # still in house at export
    disp = alias(DISP_ALIASES[a["disp"]], 0.85) if disch <= AS_OF else ""
    if disch_s and random.random() < 0.006:
        disp = ""
    ad_rows.append([f"E{500001 + i}", a["patient_id"], fmt_d(a["admit"]), disch_s, alias(SRC_ALIASES[a["source"]], 0.85),
                    alias(SL_ALIASES[a["sl"]], 0.85), disp])
for i in random.sample([i for i, r in enumerate(ad_rows) if r[3]], 4):  # discharge keyed before admit
    ad_rows[i][3] = (admissions[i]["admit"] - timedelta(days=random.randint(3, 40))).strftime("%Y-%m-%d")
ad_rows += [list(r) for r in random.sample(ad_rows, 45)]
random.shuffle(ad_rows)
write_csv(RAW / "admissions.csv", ["encounter_id", "patient_id", "admit_date", "discharge_date", "admit_source", "service_line",
                                   "discharge_disposition"], ad_rows)

print(f"patients: {len(p_rows):,} rows | appointments: {len(a_rows):,} rows | admissions: {len(ad_rows):,} rows")
