"""Load a demo dataset into an Ashby-style API, in the order a real environment needs.

Usage:
    python seeder/load.py --profile hospital --reset          generate, validate, and load in one go
    python seeder/load.py --data data/hospital.json --reset   load an existing dataset
    python seeder/load.py --profile fintech --dry-run         show every call without sending anything

Set the API key in the ASHBY_API_KEY environment variable (the local mock accepts "demo-key").
"""
import argparse
import json
import os
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path

import requests

from generate import ROOT, generate, load_profile
from validate import report, validate


class LoadError(Exception):
    """A call that still failed after retries."""


class Client:
    """Sends Ashby-style calls: a POST to <base>/<call>, Basic auth with the key as username."""

    def __init__(self, base_url, api_key, retries=5):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.auth = (api_key, "")
        self.session.headers["Accept"] = "application/json; version=1"
        self.retries = retries
        self.retried = 0
        self.calls = 0

    def post(self, call, body=None):
        for attempt in range(self.retries + 1):
            self.calls += 1
            try:
                response = self.session.post(f"{self.base_url}/{call}", json=body or {}, timeout=30)
            except requests.ConnectionError:
                response = None  # the server wasn't reachable; treat like a temporary failure

            temporary = response is None or response.status_code == 429 or response.status_code >= 500
            if temporary and attempt < self.retries:
                # Wait longer each time: 0.5s, 1s, 2s, 4s... (or what the server asks for).
                wait = float(response.headers.get("Retry-After", 0)) if response is not None else 0
                time.sleep(max(wait, 0.5 * 2 ** attempt))
                self.retried += 1
                continue
            if response is None:
                raise LoadError(f"{call}: couldn't reach {self.base_url}. Is the mock running?")
            if response.status_code in (401, 403):
                raise LoadError(f"{call}: API key rejected ({response.status_code})")

            data = response.json()
            if not data.get("success"):
                messages = "; ".join(e.get("message", str(e)) for e in data.get("errors", []))
                raise LoadError(f"{call}: {messages or response.status_code}")
            return data["results"]
        raise LoadError(f"{call}: still failing after {self.retries} retries")


class DryRunClient:
    """Prints each call instead of sending it, and hands back placeholder IDs."""

    def __init__(self, profile):
        self.profile = profile
        self.counts = Counter()
        self.retried = 0
        self.calls = 0

    def post(self, call, body=None):
        self.calls += 1
        if call.endswith(".list"):  # reference data: answer with placeholder IDs by name
            p = self.profile
            names = {
                "department.list": [("name", t) for t in p["teams"]],
                "location.list": [("name", l["name"]) for l in p["locations"]],
                "interviewPlan.list": [("title", plan_name(p))],
                "interviewStage.list": [("title", s) for s in p["stages"] + [p["archivedStage"]]],
            }[call]
            return [{"id": f"<{call.split('.')[0]}: {v}>", key: v} for key, v in names]
        self.counts[call] += 1
        print(f"POST /{call} {json.dumps(body)}")
        return {"id": f"<{call.split('.')[0]} #{self.counts[call]}>"}


def plan_name(profile):
    """The interview plan this profile's jobs use (the mock names it '<displayName> hiring')."""
    return profile.get("interviewPlan", f"{profile['displayName']} hiring")


def lookup(client, call, key, wanted, body=None):
    """Map names to IDs from a list call, and stop if the environment is missing any."""
    found = {item[key]: item["id"] for item in client.post(call, body)}
    missing = sorted(set(wanted) - set(found))
    if missing:
        raise LoadError(f"{call}: this environment has no {', '.join(missing)}. Set those up first.")
    return found


def load(data, profile, client, log=print):
    stats = Counter()
    failures = []

    def attempt(call, body, label):
        try:
            return client.post(call, body)
        except LoadError as e:
            failures.append(f"{label}: {e}")
            stats["failed"] += 1
            return None

    # 1. Look up the reference data a real account already has.
    teams = lookup(client, "department.list", "name", {j["team"] for j in data["jobs"]})
    locations = lookup(client, "location.list", "name", {j["location"] for j in data["jobs"]})
    plan_id = lookup(client, "interviewPlan.list", "title", [plan_name(profile)])[plan_name(profile)]
    stage_names = {s["stage"] for a in data["applications"] for s in a["stages"]}
    stages = lookup(client, "interviewStage.list", "title", stage_names, {"interviewPlanId": plan_id})
    log(f"Found {len(teams)} teams, {len(locations)} locations, 1 interview plan, {len(stages)} stages.")

    # 2. Jobs, 3. candidates, 4. applications: each needs IDs from the step before.
    ids = {}  # our ref -> the ID the API returned
    for job in data["jobs"]:
        result = attempt("job.create", {
            "title": job["title"],
            "teamId": teams[job["team"]],
            "locationId": locations[job["location"]],
            "employmentType": job["employmentType"],
            "defaultInterviewPlanId": plan_id,
        }, job["ref"])
        if result:
            ids[job["ref"]] = result["id"]
            stats["jobs"] += 1

    for cand in data["candidates"]:
        result = attempt("candidate.create", {
            "name": cand["name"],
            "email": cand["email"],
            "phoneNumber": cand["phoneNumber"],
            "location": cand["location"],
        }, cand["ref"])
        if result:
            ids[cand["ref"]] = result["id"]
            stats["candidates"] += 1

    for app in data["applications"]:
        if app["candidateRef"] not in ids or app["jobRef"] not in ids:
            failures.append(f"{app['ref']}: skipped, its candidate or job wasn't created")
            continue
        result = attempt("application.create", {
            "candidateId": ids[app["candidateRef"]],
            "jobId": ids[app["jobRef"]],
            "createdAt": f"{app['createdAt']}T09:00:00Z",
        }, app["ref"])
        if result:
            ids[app["ref"]] = result["id"]
            stats["applications"] += 1

    # 5. Stage moves, oldest first across every application, so history plays out in order.
    #    application.create already puts each one in the first stage, so moves start at the second.
    moves = sorted(
        (s["at"], i, app["ref"], s["stage"])
        for app in data["applications"] if app["ref"] in ids
        for i, s in enumerate(app["stages"]) if i > 0
    )
    for _, _, app_ref, stage in moves:
        result = attempt("application.changeStage", {
            "applicationId": ids[app_ref],
            "interviewStageId": stages[stage],
        }, f"{app_ref} -> {stage}")
        if result:
            stats["stage moves"] += 1

    return stats, failures


def main():
    parser = argparse.ArgumentParser(description="Load a demo dataset into an Ashby-style API.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--profile", help="generate this profile first, then load it (e.g. hospital)")
    source.add_argument("--data", help="load an existing dataset, e.g. data/hospital.json")
    parser.add_argument("--seed", type=int, default=42, help="with --profile: the seed to generate with")
    parser.add_argument("--today", help="with --profile: YYYY-MM-DD, for identical output")
    parser.add_argument("--base-url", default="http://127.0.0.1:5000")
    parser.add_argument("--dry-run", action="store_true", help="print every call, send nothing")
    parser.add_argument("--reset", action="store_true", help="wipe the local mock first")
    args = parser.parse_args()

    # Get the data: generate it fresh, or read a file.
    if args.profile:
        profile = load_profile(args.profile)
        today = date.fromisoformat(args.today) if args.today else date.today()
        data = generate(profile, args.seed, today)
        path = ROOT / "data" / f"{profile['profile']}.json"
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"Generated {path.relative_to(ROOT)}")
    else:
        path = Path(args.data)
        data = json.loads(path.read_text(encoding="utf-8"))
        profile = load_profile(data["profile"])

    # Never load data that fails validation.
    print("Validating...")
    if not report(path.name, validate(data)):
        print("Stopped: fix the problems above before loading.")
        sys.exit(1)

    if args.dry_run:
        client = DryRunClient(profile)
        print("Dry run: these calls would be sent, in this order.")
    else:
        client = Client(args.base_url, os.environ.get("ASHBY_API_KEY", "demo-key"))
        if args.reset:
            if "localhost" not in args.base_url and "127.0.0.1" not in args.base_url:
                sys.exit("--reset only works against the local mock.")
            requests.post(f"{args.base_url.rstrip('/')}/_reset", timeout=10)
            print("Reset the local mock.")

    started = time.time()
    try:
        stats, failures = load(data, profile, client)
    except LoadError as e:
        sys.exit(f"Stopped: {e}")
    seconds = time.time() - started

    print(f"\n{'Dry run for' if args.dry_run else 'Loaded'} {data['profile']}: "
          f"{stats['jobs']} jobs, {stats['candidates']} candidates, {stats['applications']} applications, "
          f"{stats['stage moves']} stage moves in {seconds:.1f}s. "
          f"{len(failures)} failures ({client.retried} retried).")
    for f in failures[:10]:
        print(f"  - {f}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
