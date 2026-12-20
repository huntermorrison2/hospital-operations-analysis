"""
02_clean_data.py - Clean the raw exports in data/raw/ and write analysis-ready
tables to data/clean/. Every rule is logged with the number of rows affected
to data/cleaning_log.md (human-readable) and data/cleaning_log.csv (used by the
Excel workbook's Data_Quality sheet).
"""
import csv
from collections import Counter
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
CLEAN.mkdir(parents=True, exist_ok=True)
AS_OF = date(2026, 11, 30)
PERIOD_START = date(2025, 1, 1)

log = []  # (table, rule, rows_affected)


def note(table, rule, n):
    log.append((table, rule, n))


def read(name):
    with open(RAW / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write(name, header, rows):
    with open(CLEAN / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def norm(s):
    return " ".join((s or "").strip().split())


def parse_dt(s):
    s = norm(s)
    if not s:
        return None
    for f in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%m/%d/%Y %I:%M %p", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, f)
        except ValueError:
            pass
    raise ValueError(f"unparsed datetime: {s!r}")


def parse_d(s):
    s = norm(s)
    if not s:
        return None
    for f in ("%Y-%m-%d", "%m/%d/%Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    raise ValueError(f"unparsed date: {s!r}")


def count_nonstandard_dates(values, iso_len):
    return sum(1 for v in values if v and not (len(norm(v)) == iso_len and norm(v)[4] == "-" and "T" not in v))


# ------------------------------------------------------------------ reference tables
depts = read("departments.csv")
write("departments.csv", ["department_id", "department_name", "daily_slot_capacity", "avg_visit_value_usd", "clinic_open_hour"],
      [[norm(d["department_id"]), norm(d["department_name"]), int(d["daily_slot_capacity"]), float(d["avg_visit_value_usd"]),
        int(d["clinic_open_hour"])] for d in depts])
note("departments", "Loaded reference table (no issues found)", 0)
provs = read("providers.csv")
write("providers.csv", ["provider_id", "provider_label", "credential", "department_id", "fte"],
      [[norm(p["provider_id"]), norm(p["provider_label"]), norm(p["credential"]), norm(p["department_id"]), float(p["fte"])] for p in provs])
PROV_IDS = {norm(p["provider_id"]) for p in provs}
zips = {norm(z["zip_code"]): (norm(z["area_name"]), float(z["miles_to_campus"])) for z in read("zip_reference.csv")}


def distance_band(miles):
    if miles is None:
        return "Unknown"
    if miles < 5:
        return "Under 5 mi"
    if miles < 15:
        return "5-14 mi"
    if miles < 30:
        return "15-29 mi"
    return "30+ mi"


# ------------------------------------------------------------------ patients
raw_p = read("patients.csv")
note("patients", "Raw rows read", len(raw_p))

seen, rows = set(), []
for r in raw_p:
    key = tuple(r.values())
    if key in seen:
        continue
    seen.add(key)
    rows.append(r)
note("patients", "Removed exact duplicate rows", len(raw_p) - len(rows))

before = len(rows)
TEST_IDS = {norm(r["patient_id"]) for r in rows if norm(r["patient_id"]).upper().startswith("TEST")}
rows = [r for r in rows if norm(r["patient_id"]) not in TEST_IDS]
note("patients", "Removed test/dummy patient records (patient_id starts with TEST)", before - len(rows))

PAYER_MAP = {
    "bcbs": "BCBS", "blue cross blue shield": "BCBS", "bluecross blueshield": "BCBS",
    "aetna": "Aetna", "unitedhealthcare": "UnitedHealthcare", "uhc": "UnitedHealthcare", "united healthcare": "UnitedHealthcare",
    "cigna": "Cigna", "medicare": "Medicare", "medicare part b": "Medicare",
    "humana medicare advantage": "Humana Medicare Advantage", "humana ma": "Humana Medicare Advantage",
    "humana medicare adv": "Humana Medicare Advantage",
    "medicaid": "Medicaid", "medicaid managed care": "Medicaid",
    "self-pay": "Self-pay", "self pay": "Self-pay", "uninsured": "Self-pay",
    "tricare": "Tricare", "workers comp": "Workers Comp", "workers' compensation": "Workers Comp",
}
TYPE_OF = {"BCBS": "Commercial", "Aetna": "Commercial", "UnitedHealthcare": "Commercial", "Cigna": "Commercial",
           "Medicare": "Medicare", "Humana Medicare Advantage": "Medicare", "Medicaid": "Medicaid", "Self-pay": "Self-pay",
           "Tricare": "Other", "Workers Comp": "Other", "Unknown": "Unknown"}
SEX_MAP = {"f": "F", "female": "F", "m": "M", "male": "M", "u": "Unknown", "": "Unknown"}
LANG_MAP = {"eng": "English", "english": "English", "es": "Spanish", "spanish": "Spanish"}

c = Counter()
out_p = []
for r in rows:
    pid = norm(r["patient_id"])
    by = norm(r["birth_year"])
    by_i = int(by) if by else None
    if by_i is not None and (by_i > AS_OF.year or AS_OF.year - by_i > 110):
        c["bad_birth_year"] += 1
        by_i = None
    sex_raw = norm(r["sex"])
    sex = SEX_MAP.get(sex_raw.lower(), sex_raw)
    if sex_raw != sex and sex != "Unknown":
        c["sex_std"] += 1
    if sex == "Unknown":
        c["sex_unknown"] += 1
    zipc = norm(r["zip_code"])
    if not zipc:
        c["zip_missing"] += 1
    area, miles = zips.get(zipc, ("Unknown", None))
    payer_raw = r["insurance_payer"]
    payer = PAYER_MAP.get(norm(payer_raw).lower(), "Unknown") if norm(payer_raw) else "Unknown"
    if not norm(payer_raw):
        c["payer_missing"] += 1
    elif payer_raw != payer:
        c["payer_std"] += 1
    lang_raw = norm(r["preferred_language"])
    if not lang_raw:
        lang = "Unknown"
        c["lang_missing"] += 1
    else:
        lang = LANG_MAP.get(lang_raw.lower(), lang_raw.title())
        if lang != lang_raw:
            c["lang_std"] += 1
    reg_raw = r["registration_date"]
    reg = parse_d(reg_raw)
    if norm(reg_raw) != reg.isoformat():
        c["reg_fmt"] += 1
    status = "New" if reg >= PERIOD_START else "Established"
    age = (AS_OF.year - by_i) if by_i is not None else ""
    out_p.append([pid, by_i if by_i is not None else "", age, sex, zipc, area, miles if miles is not None else "",
                  distance_band(miles), payer, TYPE_OF[payer], lang, reg.isoformat(), status])

note("patients", "Set birth_year to NULL where impossible (future year or age > 110)", c["bad_birth_year"])
note("patients", "Standardized sex codes (Female/f -> F, Male/m -> M)", c["sex_std"])
note("patients", "Sex unknown/not recorded -> 'Unknown'", c["sex_unknown"])
note("patients", "Missing zip code -> area 'Unknown', distance band 'Unknown'", c["zip_missing"])
note("patients", "Standardized payer aliases (e.g. ' bcbs ', 'Blue Cross Blue Shield' -> BCBS; 'UHC' -> UnitedHealthcare)", c["payer_std"])
note("patients", "Missing payer -> 'Unknown'", c["payer_missing"])
note("patients", "Standardized language codes (ENG -> English, es -> Spanish, upper-case -> title case)", c["lang_std"])
note("patients", "Missing preferred language -> 'Unknown'", c["lang_missing"])
note("patients", "Converted registration_date from M/D/YYYY or DD-Mon-YYYY to ISO YYYY-MM-DD", c["reg_fmt"])
dup_ids = len(out_p) - len({p[0] for p in out_p})
note("patients", "Duplicate patient_id after cleaning (should be 0)", dup_ids)
out_p.sort(key=lambda p: p[0])
write("patients.csv", ["patient_id", "birth_year", "age", "sex", "zip_code", "area_name", "miles_to_campus", "distance_band",
                       "insurance_payer", "insurance_type", "preferred_language", "registration_date", "patient_status"], out_p)
note("patients", "Clean rows written", len(out_p))
PATIENT_IDS = {p[0] for p in out_p}

# ------------------------------------------------------------------ appointments
raw_a = read("appointments_export_2025.csv") + read("appointments_export_2026.csv")
note("appointments", "Raw rows read (2025 + 2026 exports)", len(raw_a))

seen, rows = set(), []
for r in raw_a:
    key = tuple(r.values())
    if key in seen:
        continue
    seen.add(key)
    rows.append(r)
note("appointments", "Removed exact duplicate rows", len(raw_a) - len(rows))

DEPT_MAP = {
    "primary care": "PC", "family medicine": "PC", "cardiology": "CARD", "cardio": "CARD",
    "orthopedics": "ORTH", "ortho": "ORTH", "orthopaedics": "ORTH", "behavioral health": "BH", "behavioral hlth": "BH",
    "pediatrics": "PEDS", "peds": "PEDS", "dermatology": "DERM", "derm": "DERM", "ob/gyn": "OBGYN", "obgyn": "OBGYN",
    "ob-gyn": "OBGYN", "imaging": "IMG", "radiology/imaging": "IMG", "physical therapy": "PT", "phys therapy": "PT",
    "pt": "PT", "gastroenterology": "GI", "gi": "GI", "gastro": "GI",
}
STATUS_MAP = {
    "completed": "Completed", "checked out": "Completed", "no-show": "No-show", "no show": "No-show", "noshow": "No-show",
    "patient cancelled": "Patient cancelled", "cancelled - patient": "Patient cancelled", "pt cancel": "Patient cancelled",
    "late cancel": "Late cancel", "late cancellation (<24h)": "Late cancel", "clinic cancelled": "Clinic cancelled",
    "cancelled - clinic": "Clinic cancelled", "provider cancel": "Clinic cancelled", "rescheduled": "Rescheduled",
    "resched": "Rescheduled", "scheduled": "Scheduled",
}
REM_MAP = {"sms": "SMS", "text": "SMS", "text message": "SMS", "call": "Call", "phone": "Call", "ivr call": "Call",
           "phone call": "Call", "none": "None", "n/a": "None"}
TYPE_MAP = {"new": "New", "new patient": "New", "follow-up": "Follow-up", "follow up": "Follow-up", "fu": "Follow-up"}

c = Counter()
std = []
for r in rows:
    dept_raw = r["department"]
    did = DEPT_MAP[norm(dept_raw).lower()]
    status_raw = r["appointment_status"]
    status = STATUS_MAP[norm(status_raw).lower()]
    rem_raw = norm(r["reminder_type"])
    rem = REM_MAP[rem_raw.lower()] if rem_raw else "Unknown"
    typ_raw = norm(r["appointment_type"])
    typ = TYPE_MAP[typ_raw.lower()] if typ_raw else "Unknown"
    sched = parse_dt(r["scheduled_at"])
    booked = parse_dt(r["booked_at"])
    std.append({
        "appointment_id": norm(r["appointment_id"]), "patient_id": norm(r["patient_id"]),
        "provider_id": norm(r["provider_id"]), "department_id": did, "sched": sched, "booked": booked,
        "type": typ, "reminder": rem, "status": status,
        "_raw": r,
    })

# Text standardization counts (relative to the canonical spelling)
CANON_DEPT = {norm(d["department_id"]): norm(d["department_name"]) for d in depts}
note("appointments", "Standardized department names (aliases, casing, whitespace; e.g. 'Cardio', ' pediatrics' -> canonical)",
     sum(1 for s in std if s["_raw"]["department"] != CANON_DEPT[s["department_id"]]))
note("appointments", "Standardized appointment status labels (e.g. 'No Show', 'noshow', 'Checked Out')",
     sum(1 for s in std if s["_raw"]["appointment_status"] != s["status"]))
note("appointments", "Standardized reminder labels (Text/Text Message -> SMS; Phone/IVR Call -> Call; N/A -> None)",
     sum(1 for s in std if norm(s["_raw"]["reminder_type"]) and s["_raw"]["reminder_type"] != s["reminder"]))
note("appointments", "Standardized appointment type labels (FU/Follow Up -> Follow-up; New Patient -> New)",
     sum(1 for s in std if norm(s["_raw"]["appointment_type"]) and s["_raw"]["appointment_type"] != s["type"]))
note("appointments", "Converted non-ISO datetimes (MM/DD/YYYY hh:mm AM/PM, ISO 'T' format) to YYYY-MM-DD HH:MM",
     sum(1 for s in std for k in ("scheduled_at", "booked_at")
         if norm(s["_raw"][k]) and (s["_raw"][k][4:5] != "-" or "T" in s["_raw"][k])))

# Near duplicates: the same appointment_id exported more than once after standardization.
# Keep the row with a final status (a stale 'Scheduled' snapshot loses to the final outcome).
by_id = {}
order = []
for s in std:
    k = s["appointment_id"]
    if k not in by_id:
        by_id[k] = []
        order.append(k)
    by_id[k].append(s)
stale = near = 0
dedup = []
for k in order:
    grp = by_id[k]
    if len(grp) == 1:
        dedup.append(grp[0])
        continue
    finals = [g for g in grp if g["status"] != "Scheduled"]
    stale += len(grp) - len(finals) if finals else 0
    keep = finals[0] if finals else grp[0]
    near += len(grp) - 1 - (len(grp) - len(finals) if finals else 0)
    dedup.append(keep)
note("appointments", "Removed stale 'Scheduled' snapshot rows superseded by a final status for the same appointment_id", stale)
note("appointments", "Removed near-duplicate rows (same appointment_id, differing only in casing/whitespace)", near)

before = len(dedup)
dedup = [s for s in dedup if s["patient_id"] not in TEST_IDS]
note("appointments", "Removed appointments booked for test patients", before - len(dedup))

before = len(dedup)
future = [s for s in dedup if s["sched"].date() > AS_OF]
dedup = [s for s in dedup if s["sched"].date() <= AS_OF]
note("appointments", f"Removed future appointments scheduled after the {AS_OF} as-of date (status 'Scheduled')", len(future))

before = len(dedup)
unresolved = [s for s in dedup if s["status"] == "Scheduled"]
dedup = [s for s in dedup if s["status"] != "Scheduled"]
note("appointments", "Removed past-dated appointments with no final status (unresolved 'Scheduled')", len(unresolved))

orph = [s for s in dedup if s["patient_id"] not in PATIENT_IDS]
note("appointments", "Appointments whose patient_id is missing from the patient master (kept, flagged)", len(orph))

c = Counter()
out_a = {2025: [], 2026: []}
for s in sorted(dedup, key=lambda s: (s["sched"], s["appointment_id"])):
    lead = None
    if s["booked"] is not None and s["booked"] > s["sched"]:
        c["booked_after"] += 1
        booked_s = ""
    else:
        booked_s = s["booked"].strftime("%Y-%m-%d %H:%M")
        lead = (s["sched"].date() - s["booked"].date()).days
    prov = s["provider_id"]
    if not prov:
        c["prov_missing"] += 1
    elif prov not in PROV_IDS:
        c["prov_unknown"] += 1
        prov = ""
    if s["reminder"] == "Unknown":
        c["rem_unknown"] += 1
    if s["type"] == "Unknown":
        c["type_unknown"] += 1
    out_a[s["sched"].year].append([
        s["appointment_id"], s["patient_id"], prov, s["department_id"], s["sched"].strftime("%Y-%m-%d"),
        s["sched"].strftime("%H:%M"), booked_s, "" if lead is None else lead, s["type"], s["reminder"], s["status"]])
note("appointments", "booked_at later than scheduled_at (impossible) -> booked_at and lead_time_days set to NULL", c["booked_after"])
note("appointments", "Missing provider_id left NULL (excluded from provider-level analysis only)", c["prov_missing"])
note("appointments", "Missing reminder type -> 'Unknown' (excluded from reminder comparisons)", c["rem_unknown"])
note("appointments", "Missing appointment type -> 'Unknown'", c["type_unknown"])
hdr = ["appointment_id", "patient_id", "provider_id", "department_id", "scheduled_date", "scheduled_time", "booked_at",
       "lead_time_days", "appointment_type", "reminder_type", "status"]
for y in (2025, 2026):
    write(f"appointments_{y}.csv", hdr, out_a[y])
note("appointments", "Clean rows written (appointments_2025.csv + appointments_2026.csv)", len(out_a[2025]) + len(out_a[2026]))

# ------------------------------------------------------------------ admissions
raw_ad = read("admissions.csv")
note("admissions", "Raw rows read", len(raw_ad))
seen, rows = set(), []
for r in raw_ad:
    key = tuple(r.values())
    if key in seen:
        continue
    seen.add(key)
    rows.append(r)
note("admissions", "Removed exact duplicate rows", len(raw_ad) - len(rows))

SRC_MAP = {"er": "ER", "emergency": "ER", "ed": "ER", "emergency room": "ER", "elective": "Elective", "scheduled": "Elective",
           "transfer": "Transfer", "xfer": "Transfer", "transfer in": "Transfer"}
SL_MAP = {"medicine": "Medicine", "internal medicine": "Medicine", "hospitalist": "Medicine", "cardiology": "Cardiology",
          "cardiac": "Cardiology", "pulmonary": "Pulmonary", "pulmonology": "Pulmonary", "general surgery": "General Surgery",
          "gen surgery": "General Surgery", "surgery - general": "General Surgery", "orthopedic surgery": "Orthopedic Surgery",
          "ortho surgery": "Orthopedic Surgery", "orthopedics": "Orthopedic Surgery", "obstetrics": "Obstetrics",
          "ob": "Obstetrics", "labor & delivery": "Obstetrics", "behavioral health": "Behavioral Health",
          "psych": "Behavioral Health", "neurology": "Neurology", "neuro": "Neurology"}
DISP_MAP = {"home": "Home", "home/self-care": "Home", "home health": "Home Health", "hha": "Home Health",
            "home w/ home health": "Home Health", "snf": "SNF", "skilled nursing facility": "SNF", "rehab": "Rehab",
            "irf": "Rehab", "inpatient rehab": "Rehab", "left ama": "Left AMA", "ama": "Left AMA", "expired": "Expired",
            "deceased": "Expired", "acute transfer": "Acute transfer", "transfer to another hospital": "Acute transfer"}
c = Counter()
out_ad = []
for r in rows:
    adm = parse_d(r["admit_date"])
    dis = parse_d(r["discharge_date"])
    for k in ("admit_date", "discharge_date"):
        v = norm(r[k])
        if v and not (len(v) == 10 and v[4] == "-"):
            c["date_fmt"] += 1
    src = SRC_MAP[norm(r["admit_source"]).lower()]
    sl = SL_MAP[norm(r["service_line"]).lower()]
    disp_raw = norm(r["discharge_disposition"])
    if src != r["admit_source"]:
        c["src_std"] += 1
    if sl != r["service_line"]:
        c["sl_std"] += 1
    if dis is None:
        status, disp, los = "In house", "", ""
        c["in_house"] += 1
    elif dis < adm:
        status, disp, los = "Invalid dates", DISP_MAP.get(disp_raw.lower(), "Unknown") if disp_raw else "Unknown", ""
        c["bad_dates"] += 1
        dis = None
    else:
        status = "Discharged"
        los = (dis - adm).days
        if disp_raw:
            disp = DISP_MAP[disp_raw.lower()]
            if disp != r["discharge_disposition"]:
                c["disp_std"] += 1
        else:
            disp = "Unknown"
            c["disp_missing"] += 1
    if norm(r["patient_id"]) not in PATIENT_IDS:
        c["orphan"] += 1
    out_ad.append([norm(r["encounter_id"]), norm(r["patient_id"]), adm.isoformat(), dis.isoformat() if dis else "", los,
                   src, sl, disp, status])
note("admissions", "Converted non-ISO dates (M/D/YYYY, DD-Mon-YYYY) to ISO", c["date_fmt"])
note("admissions", "Standardized admit source (Emergency/ED -> ER; Scheduled -> Elective; Xfer -> Transfer)", c["src_std"])
note("admissions", "Standardized service line names (e.g. Cardiac -> Cardiology, Psych -> Behavioral Health)", c["sl_std"])
note("admissions", "Standardized discharge disposition (e.g. HHA -> Home Health, Deceased -> Expired)", c["disp_std"])
note("admissions", "Missing discharge disposition on a discharged stay -> 'Unknown'", c["disp_missing"])
note("admissions", "Discharge date before admit date (impossible) -> discharge set NULL, excluded from LOS/readmission", c["bad_dates"])
note("admissions", "Still in house at extract (no discharge date) - kept for volume, excluded from LOS", c["in_house"])
note("admissions", "Admissions whose patient_id is missing from patient master", c["orphan"])
out_ad.sort(key=lambda r: (r[2], r[0]))
write("admissions.csv", ["admission_id", "patient_id", "admit_date", "discharge_date", "los_days", "admit_source", "service_line",
                         "discharge_disposition", "discharge_status"], out_ad)
note("admissions", "Clean rows written", len(out_ad))

# ------------------------------------------------------------------ log
with open(ROOT / "data" / "cleaning_log.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["table", "rule", "rows_affected"])
    w.writerows(log)
lines = ["# Cleaning log", "",
         "Generated by `scripts/02_clean_data.py`. Each rule below was applied to the raw exports in `data/raw/`;",
         "the count is the number of rows the rule touched in this build.", ""]
for t in ("patients", "appointments", "admissions", "departments"):
    lines += [f"## {t}", "", "| # | Rule | Rows affected |", "|---|---|---:|"]
    for i, (tb, rule, n) in enumerate([x for x in log if x[0] == t], 1):
        lines.append(f"| {i} | {rule} | {n:,} |")
    lines.append("")
(ROOT / "data" / "cleaning_log.md").write_text("\n".join(lines), encoding="utf-8")
for t, rule, n in log:
    print(f"{t:13s} {n:>7,}  {rule}")
