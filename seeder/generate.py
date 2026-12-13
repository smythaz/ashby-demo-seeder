"""Generate a realistic recruiting demo dataset from an industry profile.

Usage:
    python seeder/generate.py --profile hospital
    python seeder/generate.py --profile hospital --seed 42 --today 2026-12-13

The same profile, seed, and --today always produce the same file.
"""
import argparse
import json
import random
import re
import unicodedata
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from faker import Faker

ROOT = Path(__file__).resolve().parent.parent


def load_profile(name):
    """Read profiles/<name>.json (or a direct path to a profile file)."""
    path = Path(name)
    if not path.suffix:
        path = ROOT / "profiles" / f"{name}.json"
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def email_for(first, last, taken):
    """Build first.last@example.com, adding a number if that address is taken."""
    def clean(s):
        s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
        return re.sub(r"[^a-z]", "", s.lower())

    base = f"{clean(first)}.{clean(last)}"
    email, n = f"{base}@example.com", 2
    while email in taken:
        email, n = f"{base}{n}@example.com", n + 1
    taken.add(email)
    return email


def stage_path(profile, rng):
    """Pick where an application ends up, and return every stage it passed through."""
    stages = profile["stages"]
    archived = profile["archivedStage"]
    names = list(profile["funnel"].keys())
    weights = list(profile["funnel"].values())
    final = rng.choices(names, weights=weights)[0]

    if final == archived:
        # Archived people got somewhere first: anywhere before the offer stage.
        reached = rng.randint(0, stages.index("Offer") - 1)
        return stages[: reached + 1] + [archived]
    return stages[: stages.index(final) + 1]


def stage_dates(path, profile, today, rng):
    """Give each stage a date: moving forward, inside the window, never in the future."""
    low, high = profile["daysBetweenStages"]
    gaps = [rng.randint(low, high) for _ in path[1:]]
    latest_start = today - timedelta(days=sum(gaps))
    start = today - timedelta(days=rng.randint(0, profile["dateWindowDays"]))
    start = min(start, latest_start)

    dates, current = [start], start
    for gap in gaps:
        current += timedelta(days=gap)
        dates.append(current)
    return dates


def generate(profile, seed, today):
    # Mix the profile name into the seed, so each industry gets its own people
    # but the same profile and seed always give the same result.
    mixed_seed = f"{profile['profile']}:{seed}"
    rng = random.Random(mixed_seed)
    fake = Faker(profile.get("locale", "en_US"))
    fake.seed_instance(mixed_seed)

    locations = {loc["name"]: loc for loc in profile["locations"]}
    sources = list(profile["sources"].keys())
    source_weights = list(profile["sources"].values())

    jobs, candidates, applications = [], [], []
    taken_emails = set()

    for j, job in enumerate(profile["jobs"], start=1):
        job_ref = f"job-{j:02d}"
        jobs.append({
            "ref": job_ref,
            "title": job["title"],
            "team": job["team"],
            "location": job["location"],
            "employmentType": job["employmentType"],
        })

        for _ in range(job["candidates"]):
            n = len(candidates) + 1
            cand_ref = f"cand-{n:03d}"

            # Most candidates live near the job; the rest come from the profile's other locations.
            if rng.random() < profile["localCandidateShare"]:
                home = locations[job["location"]]
            else:
                home = rng.choice([loc for name, loc in locations.items() if name != job["location"]])

            first, last = fake.first_name(), fake.last_name()
            candidates.append({
                "ref": cand_ref,
                "name": f"{first} {last}",
                "email": email_for(first, last, taken_emails),
                # 555-01xx numbers are reserved for fiction, so they can never reach a real person.
                "phoneNumber": f"{home['areaCode']}-555-01{rng.randint(0, 99):02d}",
                "location": {"city": home["city"], "region": home["region"], "country": home["country"]},
            })

            path = stage_path(profile, rng)
            dates = stage_dates(path, profile, today, rng)
            applications.append({
                "ref": f"app-{n:03d}",
                "candidateRef": cand_ref,
                "jobRef": job_ref,
                "source": rng.choices(sources, weights=source_weights)[0],
                "createdAt": dates[0].isoformat(),
                "stages": [{"stage": s, "at": d.isoformat()} for s, d in zip(path, dates)],
            })

    return {
        "profile": profile["profile"],
        "seed": seed,
        "generatedAt": today.isoformat(),
        "jobs": jobs,
        "candidates": candidates,
        "applications": applications,
    }


def main():
    parser = argparse.ArgumentParser(description="Generate a recruiting demo dataset.")
    parser.add_argument("--profile", required=True, help="profile name (e.g. hospital) or path")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--today", help="YYYY-MM-DD; defaults to today. Fix it for identical output.")
    parser.add_argument("--out", help="output file; defaults to data/<profile>.json")
    args = parser.parse_args()

    profile = load_profile(args.profile)
    today = date.fromisoformat(args.today) if args.today else date.today()
    data = generate(profile, args.seed, today)

    out = Path(args.out) if args.out else ROOT / "data" / f"{profile['profile']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    final = Counter(app["stages"][-1]["stage"] for app in data["applications"])
    print(f"Wrote {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}: "
          f"{len(data['jobs'])} jobs, {len(data['candidates'])} candidates, "
          f"{len(data['applications'])} applications.")
    for stage in list(profile["stages"]) + [profile["archivedStage"]]:
        print(f"  {stage:<26}{final.get(stage, 0):>3}")


if __name__ == "__main__":
    main()
