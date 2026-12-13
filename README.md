# Ashby Demo Seeder

**One command builds a realistic, repeatable recruiting demo environment for any industry.**

**Watch the 5-minute walkthrough:** https://www.loom.com/share/5f38cafc443049cdb23c12e3daa8e186 

---

## What it does

Pick an industry, like a regional hospital system or a fintech startup, and the tool:

1. **Generates** jobs, candidates, applications, and hiring history from a short settings file
2. **Validates** the data so nothing fake-looking or broken gets through
3. **Loads** it through an Ashby-style API, in the order a real account needs
4. **Reports** what was created, with retries and failures called out

It runs against a local stand-in I built from [Ashby's public API docs](https://developers.ashbyhq.com/), since I don't have an Ashby account. The calls, fields, and auth follow the docs.

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate             # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt

python seeder/mock_api.py          # terminal 1: start the stand-in API
python seeder/load.py --profile hospital --today 2026-12-13 --reset   # terminal 2
```

Then open http://127.0.0.1:5000/_state to see what was created.

| To do this | Run |
| --- | --- |
| Generate data only | `python seeder/generate.py --profile fintech` |
| Check a dataset | `python seeder/validate.py data/fintech.json` |
| Preview every call, send nothing | `python seeder/load.py --data data/fintech.json --dry-run` |
| Watch it retry through errors | start the mock with `--fail-every 25` |

## Highlights

- **Same input, same demo.** A profile, seed, and date always rebuild the identical environment.
- **New industry, no new code.** Fintech is just a second settings file.
- **Realistic, not just random.** A believable hiring funnel, dates in order, local area codes.
- **Safe by default.** Only `example.com` emails and 555-01xx phone numbers.
- **Built for real APIs.** Right load order, ID lookups, retries, dry runs, and clear errors.

<details>
<summary><b>Design choices in detail</b></summary>

<br>

- **Repeatable vs. fresh.** Fixing `--today` gives an identical file every run; leaving it off keeps dates current. The flag makes it a choice.
- **Each industry gets its own people.** The seed is mixed with the profile name, so hospital and fintech don't share candidates.
- **Realistic funnel.** Most candidates are early in the process and very few reach an offer. Archived candidates get partway through first.
- **Required fields live in one place.** `fields.py` holds Ashby's required fields, copied from the docs. The validator, mock, and loader all read it.
- **Readable data, translated on load.** The data file uses names like "Nursing" and "Spokane, WA". The loader looks up the real IDs.
- **Load order is owned by the loader.** Jobs, candidates, applications, then stage moves (oldest first), tracked through a lookup from each record's `ref` to its new ID.
- **Look before you touch anything.** `--dry-run` sends nothing. `--reset` only works against the local mock.
- **Failures don't stop the run.** Rate limits and server errors are retried with a growing wait; anything that still fails is logged and skipped.
- **The stand-in follows the docs.** Basic auth, 401/403 errors, required and unknown field checks, and fixed IDs for teams, locations, and stages.
- **A Windows lesson.** `localhost` can add a 2-second delay per call on Windows, so the tools use `127.0.0.1`.

</details>

## What I'd add next

- Carry the full hiring timeline into Ashby through `application.create`'s `applicationHistory` field
- A cleanup step built on Ashby's own calls
- Send each candidate's source through `sourceId`
- More industries and languages, plus a scheduled data refresh

The [demo readiness checklist](docs/demo-readiness-checklist.md) covers how I'd get a new feature demo-ready before it ships.

<details>
<summary><b>Sample output</b></summary>

```
> python seeder/validate.py data/hospital.json
  PASS  Required fields
  PASS  Links between records
  PASS  No duplicates
  PASS  Safe contact data
  PASS  Dates in order
  PASS  Funnel shape
  PASS  Industry sense
  PASS  Enough to demo
hospital.json: 8 of 8 checks passed.

> python seeder/load.py --data data/hospital.json --reset
Found 9 teams, 6 locations, 1 interview plan, 7 stages.
Loaded hospital: 6 jobs, 82 candidates, 82 applications, 81 stage moves in 0.5s. 0 failures (0 retried).
```

</details>

<details>
<summary><b>Project layout</b></summary>

```
profiles/        industry settings (hospital.json, fintech.json)
data/            generated datasets, plus a hand-written sample.json
seeder/
  fields.py      Ashby's required fields, written once
  generate.py    builds a dataset from a profile
  validate.py    the 8 checks
  mock_api.py    local stand-in for the Ashby API
  load.py        loads a dataset, or runs everything with --profile
docs/
  demo-readiness-checklist.md
```

</details>

## How I built it

I wrote a short spec, then used Claude to draft each piece and worked through it myself: running it, reading it until I could explain every line, breaking it on purpose, and fixing what didn't hold up.