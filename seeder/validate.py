"""Check that a demo dataset is complete, consistent, and believable.

Usage:
    python seeder/validate.py data/hospital.json
    python seeder/validate.py data/hospital.json --min-per-job 3

Exits with code 1 if any check fails, so the loader (and you) can stop early.
"""
import argparse
import json
import math
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from fields import DEMO_REQUIRED, REQUIRED
from generate import load_profile

# Which field in our data file holds each Ashby field.
# None means the loader fills it in at load time (an ID returned by the API).
FILE_FIELD = {
    "title": "title", "teamId": "team", "locationId": "location", "employmentType": "employmentType",
    "name": "name", "email": "email", "phoneNumber": "phoneNumber", "location": "location",
    "candidateId": "candidateRef", "jobId": "jobRef", "createdAt": "createdAt",
    "applicationId": None, "interviewStageId": "stage",
}
RECORDS = {  # Ashby call -> which list in our file it checks
    "job.create": "jobs",
    "candidate.create": "candidates",
    "application.create": "applications",
}
PHONE = re.compile(r"^\d{3}-555-01\d{2}$")  # 555-0100 to 555-0199 is reserved for fiction


def blank(value):
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, dict):
        return any(blank(v) for v in value.values())
    return False


def check_required(data, profile):
    problems = []
    for call, list_name in RECORDS.items():
        for ashby_field in REQUIRED.get(call, []) + DEMO_REQUIRED.get(call, []):
            key = FILE_FIELD.get(ashby_field)
            if key is None:
                continue
            for rec in data[list_name]:
                if blank(rec.get(key)):
                    problems.append(f"{rec.get('ref', '?')}: missing {key} (Ashby {call} {ashby_field})")
    for app in data["applications"]:
        if not app.get("stages"):
            problems.append(f"{app['ref']}: no stages")
        for s in app.get("stages", []):
            if blank(s.get("stage")) or blank(s.get("at")):
                problems.append(f"{app['ref']}: a stage is missing its name or date")
    return problems


def check_links(data, profile):
    jobs = {j["ref"] for j in data["jobs"]}
    cands = {c["ref"] for c in data["candidates"]}
    problems = []
    for app in data["applications"]:
        if app.get("candidateRef") not in cands:
            problems.append(f"{app['ref']}: candidateRef {app.get('candidateRef')} doesn't exist")
        if app.get("jobRef") not in jobs:
            problems.append(f"{app['ref']}: jobRef {app.get('jobRef')} doesn't exist")
    return problems


def check_duplicates(data, profile):
    refs = Counter(r["ref"] for name in ("jobs", "candidates", "applications") for r in data[name])
    emails = Counter(c.get("email", "").lower() for c in data["candidates"])
    return ([f"ref {r} is used {n} times" for r, n in refs.items() if n > 1] +
            [f"email {e} is used {n} times" for e, n in emails.items() if n > 1 and e])


def check_safe_contact(data, profile):
    problems = []
    for c in data["candidates"]:
        if not c.get("email", "").lower().endswith("@example.com"):
            problems.append(f"{c['ref']}: email {c.get('email')} isn't an example.com address")
        if not PHONE.match(c.get("phoneNumber", "")):
            problems.append(f"{c['ref']}: phone {c.get('phoneNumber')} isn't a 555-01xx number")
    return problems


def check_dates(data, profile):
    today = date.fromisoformat(data["generatedAt"])
    order = profile["stages"] + [profile["archivedStage"]]
    problems = []
    for app in data["applications"]:
        stages = app.get("stages", [])
        if not stages:
            continue
        try:
            dates = [date.fromisoformat(s["at"]) for s in stages]
            created = date.fromisoformat(app["createdAt"])
        except (KeyError, ValueError):
            problems.append(f"{app['ref']}: a date isn't in YYYY-MM-DD format")
            continue
        if created != dates[0]:
            problems.append(f"{app['ref']}: createdAt {created} doesn't match first stage date {dates[0]}")
        if any(later < earlier for earlier, later in zip(dates, dates[1:])):
            problems.append(f"{app['ref']}: stage dates go backward")
        if any(d > today for d in dates):
            problems.append(f"{app['ref']}: has a date after {today} (the file's generatedAt)")
        names = [s["stage"] for s in stages]
        if names[0] != profile["stages"][0]:
            problems.append(f"{app['ref']}: starts at {names[0]}, not {profile['stages'][0]}")
        positions = [order.index(n) for n in names if n in order]
        if positions != sorted(positions):
            problems.append(f"{app['ref']}: stages are out of order ({' > '.join(names)})")
    return problems


def check_funnel(data, profile):
    apps = data["applications"]
    n = len(apps)
    if not n:
        return ["no applications"]
    final = Counter(a["stages"][-1]["stage"] for a in apps if a.get("stages"))
    problems = []
    for stage, target in profile["funnel"].items():
        p = target / 100
        actual = 100 * final.get(stage, 0) / n
        # Allow normal random wobble: 3 standard deviations for this many applications, plus 1 point.
        tolerance = 300 * math.sqrt(p * (1 - p) / n) + 1
        if abs(actual - target) > tolerance:
            problems.append(f"{stage}: {actual:.0f}% of applications, target {target}% (allowed +/-{tolerance:.0f})")
    late = 100 * (final.get("Offer", 0) + final.get("Hired", 0)) / n
    if late > 15:
        problems.append(f"Offer plus Hired is {late:.0f}% of applications; real funnels are much narrower")
    return problems


def check_industry(data, profile):
    teams = set(profile["teams"])
    loc_names = {l["name"] for l in profile["locations"]}
    loc_cities = {(l["city"], l["region"]) for l in profile["locations"]}
    sources = set(profile["sources"])
    stages = set(profile["stages"]) | {profile["archivedStage"]}
    problems = []
    for j in data["jobs"]:
        if j.get("team") not in teams:
            problems.append(f"{j['ref']}: team {j.get('team')} isn't in the {profile['profile']} profile")
        if j.get("location") not in loc_names:
            problems.append(f"{j['ref']}: location {j.get('location')} isn't in the profile")
    for c in data["candidates"]:
        loc = c.get("location") or {}
        if (loc.get("city"), loc.get("region")) not in loc_cities:
            problems.append(f"{c['ref']}: lives in {loc.get('city')}, {loc.get('region')}, not a profile location")
    for a in data["applications"]:
        if a.get("source") not in sources:
            problems.append(f"{a['ref']}: source {a.get('source')} isn't in the profile")
        for s in a.get("stages", []):
            if s.get("stage") not in stages:
                problems.append(f"{a['ref']}: stage {s.get('stage')} isn't in the profile")
    return problems


def check_enough(data, profile, min_per_job):
    per_job = Counter(a.get("jobRef") for a in data["applications"])
    problems = []
    for j in data["jobs"]:
        count = per_job.get(j["ref"], 0)
        if count < min_per_job:
            word = "application" if count == 1 else "applications"
            problems.append(f"{j['ref']} ({j['title']}): only {count} {word}, need {min_per_job}")
    return problems


def validate(data, min_per_job=3):
    """Run every check. Returns a list of (check name, problems) pairs."""
    profile = load_profile(data["profile"])
    return [
        ("Required fields", check_required(data, profile)),
        ("Links between records", check_links(data, profile)),
        ("No duplicates", check_duplicates(data, profile)),
        ("Safe contact data", check_safe_contact(data, profile)),
        ("Dates in order", check_dates(data, profile)),
        ("Funnel shape", check_funnel(data, profile)),
        ("Industry sense", check_industry(data, profile)),
        ("Enough to demo", check_enough(data, profile, min_per_job)),
    ]


def report(name, results, show=5):
    """Print the results. Returns True if every check passed."""
    passed = 0
    for check, problems in results:
        if problems:
            print(f"  FAIL  {check}")
            for p in problems[:show]:
                print(f"          - {p}")
            if len(problems) > show:
                print(f"          ...and {len(problems) - show} more")
        else:
            passed += 1
            print(f"  PASS  {check}")
    print(f"{name}: {passed} of {len(results)} checks passed.")
    return passed == len(results)


def main():
    parser = argparse.ArgumentParser(description="Validate a demo dataset.")
    parser.add_argument("file", help="dataset to check, e.g. data/hospital.json")
    parser.add_argument("--min-per-job", type=int, default=3, help="fewest applications a job can have")
    args = parser.parse_args()

    path = Path(args.file)
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    ok = report(path.name, validate(data, args.min_per_job))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
