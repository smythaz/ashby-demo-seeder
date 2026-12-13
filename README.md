Ashby Demo Seeder

Walkthrough video (3 min): link goes here

A small tool that builds a realistic recruiting demo environment for a chosen industry, the same way every time. It generates jobs, candidates, applications, and hiring history for a regional hospital system or a fintech startup, checks that the data actually looks real, and loads it in the order an Ashby account needs.

It runs against a local mock I built from Ashby's public API docs (developers.ashbyhq.com), not a live Ashby account, since I don't have one. The calls, field names, and auth follow the docs, so pointing it at a real environment would mostly mean changing the URL and the key.

Quick start

Python 3.10 or newer.

python -m venv .venv
.venv\Scripts\activate          (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt

In one terminal, start the mock:

python seeder/mock_api.py

In a second terminal, build the hospital demo in one command (generate, validate, load):

python seeder/load.py --profile hospital --today 2026-12-13 --reset

Then open http://127.0.0.1:5000/_state to see what was created.

Other useful commands:

What	Command
Generate a dataset only	python seeder/generate.py --profile fintech --today 2026-12-13
Check a dataset	python seeder/validate.py data/fintech.json
See every call without sending anything	python seeder/load.py --data data/fintech.json --dry-run
Watch the loader retry through rate limits	start the mock with --fail-every 25, then load as usual
How it works
Generate (seeder/generate.py): reads an industry profile from profiles/ and builds jobs, candidates, applications, and stage history.
Validate (seeder/validate.py): runs 8 checks and stops anything that doesn't look real.
Load (seeder/load.py): looks up the account's teams, locations, and interview stages, then creates jobs, candidates, applications, and stage moves, in that order.
Report: prints what was created, how long it took, and anything that was retried or failed.
ashby-demo-seeder/
  profiles/        industry settings (hospital.json, fintech.json)
  data/            generated datasets, plus a small hand-written sample.json
  seeder/
    fields.py      Ashby's required fields, written once
    generate.py    builds a dataset from a profile
    validate.py    the 8 checks
    mock_api.py    local stand-in for the Ashby API
    load.py        loads a dataset, or runs the whole pipeline with --profile
  docs/
    demo-readiness-checklist.md
Design choices
Same input, same demo. A profile, a seed, and a date always produce the identical file. Every rep gets the same environment, and a broken demo can be rebuilt exactly. Leave off --today and the dates move with the calendar instead, so demos stay fresh. That's the tradeoff, and the flag makes it a choice.
A new industry is a settings file, not new code. The fintech profile is a copy of the hospital one with different jobs, cities, sources, stage names, and funnel. The generator didn't change.
Each industry gets its own people. The seed is mixed with the profile name, so hospital and fintech don't share the same candidates.
Realistic means more than fake names. Most candidates are early in the funnel and very few reach an offer. Dates move forward and never land in the future. Most people live near the job, with matching area codes. Archived candidates get partway through before they're archived.
Safe by default. Every email is @example.com and every phone number is in the 555-0100 to 555-0199 range set aside for fiction, so nothing can reach a real person. The validator enforces it.
Required fields live in one place. fields.py holds Ashby's required fields, copied from the docs. The validator, the mock, and the loader all read it.
My file format stays readable; the loader translates. The data file uses names like "Nursing" and "Spokane, WA". The loader looks up the real IDs and maps each field to what Ashby expects.
Load order matters, so the loader owns it. Jobs, then candidates, then applications, then stage moves (oldest first), with a lookup table from each record's ref to the ID the API returns. The mock rejects records loaded out of order, the same way a real API would.
Look before you touch anything. --dry-run prints every call in order and sends nothing. --reset refuses to run against anything but the local mock.
Things fail; the loader keeps going. Rate limits and server errors are retried with a growing wait. A record that still fails is logged, anything that depends on it is skipped, and the rest still loads.
The mock behaves like the docs. Basic auth with the key as the username, 401 and 403 errors, required and unknown field checks, and the same list calls for teams, locations, interview plans, and stages. Reference data gets fixed IDs, so the same name gets the same ID on any machine.
A Windows lesson. On Windows, localhost can try IPv6 first and wait about 2 seconds before falling back, on every call. With a couple hundred calls that turned a 1-second load into minutes. The tools use 127.0.0.1 instead.
What I'd add next with real access
Backdate each application's history through application.create's applicationHistory field. Right now stage moves land at the time they're loaded, so the timeline only lives in the data file.
A cleanup step built on Ashby's own calls, since --reset only works on the mock.
Send source through by looking up sourceId.
More industries and languages (Faker supports other locales), plus a scheduled refresh so dates never go stale.
Sample output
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
How I built it

I wrote a short spec first, then used Claude to draft each component and worked through it piece by piece: running it, reading it until I could explain every part, breaking it on purpose, and fixing what didn't hold up. A few of the design choices above came straight out of that testing.