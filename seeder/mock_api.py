"""A local stand-in for the Ashby API, built from Ashby's public docs.

It answers the same calls the loader uses, with Ashby-style requests and responses,
so the seeder can be built and demoed without an Ashby account.

Usage:
    python seeder/mock_api.py
    python seeder/mock_api.py --port 5000 --fail-every 25

API key: send it as the Basic auth username with a blank password (like Ashby).
The mock accepts the key in the MOCK_API_KEY environment variable, or "demo-key".
"""
import argparse
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, request

from fields import REQUIRED

ROOT = Path(__file__).resolve().parent.parent
LOG_FILE = ROOT / "mock_log.jsonl"
API_KEY = os.environ.get("MOCK_API_KEY", "demo-key")

# Every field each call accepts, from Ashby's docs. Ashby rejects anything else.
ALLOWED = {
    "job.create": {"title", "teamId", "locationId", "defaultInterviewPlanId", "jobTemplateId",
                   "confidential", "employmentType", "brandId", "interviewPlan"},
    "candidate.create": {"name", "email", "phoneNumber", "linkedInUrl", "githubUrl", "website",
                         "alternateEmailAddresses", "sourceId", "creditedToUserId", "location", "createdAt"},
    "application.create": {"candidateId", "jobId", "interviewPlanId", "interviewStageId", "sourceId",
                           "creditedToUserId", "createdAt", "applicationHistory"},
    "application.changeStage": {"applicationId", "interviewStageId", "archiveReasonId", "archiveEmail"},
}
EMPLOYMENT_TYPES = {"FullTime", "PartTime", "Intern", "Contract", "Temporary"}

app = Flask(__name__)
settings = {"fail_every": 0}
counter = {"calls": 0}
ref = {"departments": {}, "locations": {}, "plans": {}, "stages": {}}  # reference data: exists before loading
db = {"jobs": {}, "candidates": {}, "applications": {}, "stage_moves": 0}  # what the loader creates


def fixed_id(*parts):
    """The same name always gets the same ID, so reference data is stable between runs."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "ashby-demo-seeder/" + "/".join(parts)))


def seed_reference_data():
    """Create the teams, locations, interview plans, and stages a real account would already have."""
    for path in sorted((ROOT / "profiles").glob("*.json")):
        profile = json.loads(path.read_text(encoding="utf-8"))
        for team in profile["teams"]:
            ref["departments"][fixed_id("department", team)] = {"name": team, "isArchived": False}
        for loc in profile["locations"]:
            ref["locations"][fixed_id("location", loc["name"])] = {"name": loc["name"], "isArchived": False}

        plan_id = fixed_id("plan", profile["profile"])
        ref["plans"][plan_id] = {"title": f"{profile['displayName']} hiring", "isArchived": False}
        stage_types = {"Offer": "Offer", "Hired": "Hired", profile["archivedStage"]: "Archived"}
        for order, title in enumerate(profile["stages"] + [profile["archivedStage"]]):
            ref["stages"][fixed_id("stage", profile["profile"], title)] = {
                "title": title,
                "type": stage_types.get(title, "PreInterviewScreen" if order == 0 else "Active"),
                "interviewPlanId": plan_id,
                "orderInInterviewPlan": order,
            }


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ok(results, status=200):
    return jsonify({"success": True, "results": results}), status


def fail(message, status=200):
    return jsonify({"success": False, "errors": [{"message": message}]}), status


def as_list(items):
    return jsonify({"success": True, "results": [{"id": i, **v} for i, v in items.items()],
                    "moreDataAvailable": False})


@app.before_request
def gatekeeper():
    """Auth like Ashby (401 missing key, 403 wrong key), plus optional planned failures."""
    if request.path.startswith("/_"):
        return None  # local helper routes skip auth
    auth = request.authorization
    if not auth or not auth.username:
        return fail("Missing API key", 401)
    if auth.username != API_KEY:
        return fail("Invalid API key", 403)

    counter["calls"] += 1
    if settings["fail_every"] and counter["calls"] % settings["fail_every"] == 0:
        return fail("Rate limit exceeded (planned failure from --fail-every)", 429)
    return None


@app.after_request
def log_call(response):
    """Write one line per call to mock_log.jsonl for the walkthrough."""
    if not request.path.startswith("/_"):
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps({"time": now(), "call": request.path.lstrip("/"),
                                "status": response.status_code}) + "\n")
    return response


def check_body(call):
    """Return (body, error). Mirrors Ashby: required fields present, no unknown fields."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return None, "Request body must be a JSON object"
    missing = [f for f in REQUIRED.get(call, []) if body.get(f) in (None, "")]
    if missing:
        return None, f"Missing required field(s): {', '.join(missing)}"
    unknown = sorted(set(body) - ALLOWED[call])
    if unknown:
        return None, f"Unknown field(s): {', '.join(unknown)}"
    return body, None


# ---------- Reference data (read-only) ----------

@app.post("/department.list")
def department_list():
    return as_list(ref["departments"])


@app.post("/location.list")
def location_list():
    return as_list(ref["locations"])


@app.post("/interviewPlan.list")
def interview_plan_list():
    return as_list(ref["plans"])


@app.post("/interviewStage.list")
def interview_stage_list():
    body = request.get_json(silent=True) or {}
    plan_id = body.get("interviewPlanId")
    if plan_id not in ref["plans"]:
        return fail("interviewPlanId is required and must exist")
    stages = {i: s for i, s in ref["stages"].items() if s["interviewPlanId"] == plan_id}
    return as_list(dict(sorted(stages.items(), key=lambda kv: kv[1]["orderInInterviewPlan"])))


# ---------- Writes the loader makes ----------

@app.post("/job.create")
def job_create():
    body, error = check_body("job.create")
    if error:
        return fail(error)
    if body["teamId"] not in ref["departments"]:
        return fail(f"teamId {body['teamId']} not found")
    if body["locationId"] not in ref["locations"]:
        return fail(f"locationId {body['locationId']} not found")
    if body.get("employmentType") and body["employmentType"] not in EMPLOYMENT_TYPES:
        return fail(f"employmentType must be one of {sorted(EMPLOYMENT_TYPES)}")
    plan_id = body.get("defaultInterviewPlanId") or next(iter(ref["plans"]))
    if plan_id not in ref["plans"]:
        return fail(f"defaultInterviewPlanId {plan_id} not found")

    job_id = str(uuid.uuid4())
    db["jobs"][job_id] = {**body, "defaultInterviewPlanId": plan_id, "status": "Draft", "createdAt": now()}
    return ok({"id": job_id, "title": body["title"], "status": "Draft",
               "employmentType": body.get("employmentType", "FullTime"),
               "departmentId": body["teamId"], "locationId": body["locationId"],
               "defaultInterviewPlanId": plan_id})


@app.post("/candidate.create")
def candidate_create():
    body, error = check_body("candidate.create")
    if error:
        return fail(error)
    cand_id = str(uuid.uuid4())
    db["candidates"][cand_id] = {**body, "applicationIds": []}
    return ok({"id": cand_id, "name": body["name"], "createdAt": body.get("createdAt") or now(),
               "primaryEmailAddress": {"value": body["email"], "type": "Personal", "isPrimary": True}
               if body.get("email") else None,
               "primaryPhoneNumber": {"value": body["phoneNumber"], "type": "Mobile", "isPrimary": True}
               if body.get("phoneNumber") else None,
               "applicationIds": []})


@app.post("/application.create")
def application_create():
    body, error = check_body("application.create")
    if error:
        return fail(error)
    if body["candidateId"] not in db["candidates"]:
        return fail(f"candidateId {body['candidateId']} not found (create the candidate first)")
    if body["jobId"] not in db["jobs"]:
        return fail(f"jobId {body['jobId']} not found (create the job first)")

    plan_id = db["jobs"][body["jobId"]]["defaultInterviewPlanId"]
    first_stage = min((i for i, s in ref["stages"].items() if s["interviewPlanId"] == plan_id),
                      key=lambda i: ref["stages"][i]["orderInInterviewPlan"])
    stage_id = body.get("interviewStageId") or first_stage

    app_id = str(uuid.uuid4())
    db["applications"][app_id] = {**body, "currentInterviewStageId": stage_id, "status": "Active",
                                  "createdAt": body.get("createdAt") or now()}
    db["candidates"][body["candidateId"]]["applicationIds"].append(app_id)
    return ok({"id": app_id, "status": "Active", "createdAt": db["applications"][app_id]["createdAt"],
               "candidate": {"id": body["candidateId"]}, "job": {"id": body["jobId"]},
               "currentInterviewStage": {"id": stage_id, **ref["stages"][stage_id]}})


@app.post("/application.changeStage")
def application_change_stage():
    body, error = check_body("application.changeStage")
    if error:
        return fail(error)
    application = db["applications"].get(body["applicationId"])
    if not application:
        return fail(f"applicationId {body['applicationId']} not found")
    stage = ref["stages"].get(body["interviewStageId"])
    plan_id = db["jobs"][application["jobId"]]["defaultInterviewPlanId"]
    if not stage or stage["interviewPlanId"] != plan_id:
        return fail("interviewStageId isn't a stage in this job's interview plan")

    application["currentInterviewStageId"] = body["interviewStageId"]
    application["status"] = {"Archived": "Archived", "Hired": "Hired"}.get(stage["type"], "Active")
    db["stage_moves"] += 1
    return ok({"id": body["applicationId"], "status": application["status"],
               "currentInterviewStage": {"id": body["interviewStageId"], **stage}})


# ---------- Local-only helpers (not part of Ashby's API) ----------

@app.get("/_state")
def state():
    return jsonify({"jobs": len(db["jobs"]), "candidates": len(db["candidates"]),
                    "applications": len(db["applications"]), "stageMoves": db["stage_moves"],
                    "callsSinceStart": counter["calls"]})


@app.post("/_reset")
def reset():
    db.update({"jobs": {}, "candidates": {}, "applications": {}, "stage_moves": 0})
    return jsonify({"reset": True})


def main():
    parser = argparse.ArgumentParser(description="Run the local mock of the Ashby API.")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--fail-every", type=int, default=0,
                        help="return a 429 rate-limit error on every Nth call (0 = never)")
    args = parser.parse_args()
    settings["fail_every"] = args.fail_every

    seed_reference_data()
    print(f"Mock Ashby API on http://127.0.0.1:{args.port}  "
          f"({len(ref['departments'])} teams, {len(ref['locations'])} locations, "
          f"{len(ref['plans'])} interview plans, {len(ref['stages'])} stages)")
    if args.fail_every:
        print(f"Planned failure: every {args.fail_every}th call returns 429")
    app.run(port=args.port, debug=False)


if __name__ == "__main__":
    main()
