Demo readiness checklist

Example feature (made up for this write-up): Interview Load Balancing, which spreads interviews across a hiring team so the same three people don't end up on every panel.

This is roughly what I'd walk through before a new feature ships, so a rep can demo it on day one instead of winging it. The feature isn't real. The habits behind the list are, and I've noted where each one comes from.

1. Before it ships
[ ] Turn it on in every demo template, not just the one I happen to test in. It's easy to fix the hospital demo and forget fintech exists.
[ ] Make sure everything the feature touches is on versions that actually work together: the feature flag, the interview plan setup, and anything it pulls from, like calendars.
[ ] Give the feature something to show off. For load balancing, that means a few interviewers with lopsided schedules, so the "before" looks like a real problem and the "after" looks like relief.
[ ] Update the profiles if the feature needs more data (more interviewers per team, for example), then rebuild and check everything in one go: python seeder/load.py --profile hospital --reset
[ ] Freshen up the dates. Nothing kills a demo faster than activity from four months ago.

Where this comes from: At Lumedx, I owned the sandbox environments we used for demos of our cardiology products, from the server up. The OS, the main application, the plugins each client used, and the interfaces all had to be on versions that agreed with each other, and the demo data had to be deep and realistic enough that the product had something real to show. Earlier, at SumTotal, I helped design a global VM lab so support always reproduced issues in the same environment. Same idea: everyone should be working from the same, known-good setup.

2. What to say
[ ] The problem, in one sentence: "Your best interviewers are burning out because they get booked for everything."
[ ] The three clicks that show it: open a job's interview plan, turn on load balancing, watch the schedule even out.
[ ] The question someone's going to ask, with a short answer ready: "Can I exclude a hiring manager who has to be on every panel?"
3. Run it like a rep would
[ ] Go through the whole demo, start to finish, in each industry template. Not just the new part.
[ ] Watch for anything that looks off: an empty list, a stale date, the same name twice, a team with one interviewer.
[ ] Try it over a screen share on a smaller screen, since that's how most demos actually happen.

Where this comes from: Our Lumedx demos ran remotely through a Citrix and VMware setup, so I learned early that what looks fine on your own monitor doesn't always hold up over a remote session. At Datarails, when sales pulled me in to set up generic integrations in the demo environment, I'd also check that the data was coming in correctly and that we were seeing what we expected for that integration type, before anyone stood in front of a prospect with it.

4. Hand it to the GTM team
[ ] A short how-to: what it does, the three clicks, and a couple of screenshots.
[ ] Which demo environments have it and which don't yet.
[ ] Known limits to steer around, written plainly. No one likes finding those live.
[ ] A quick recording, five minutes or less, for the people who'd rather watch than read.
[ ] A clear place to send feedback, so what reps hear in demos actually makes it back to Product.

Where this comes from: At Datarails, I wrote knowledge base articles, troubleshooting guides, and recorded video walkthroughs for complex integrations, and teammates kept reusing them. At Vector, I wrote the onboarding runbooks for our support and integrations teams so new hires could get up to speed on their own.

5. After it ships
[ ] Retire any old demo steps the feature replaces, so nobody's still showing the old way.
[ ] Put the next data refresh on the calendar, so dates don't quietly drift into the past.
[ ] Gather what reps heard in the first week of demos and fold it back into the templates and the talk track.

Where this comes from: At Lumedx, with dozens of demos running, sales and clients kept telling us what would have helped land a deal, whether that was easier access, how things were configured, which interfaces were set up, or the demo data itself, and I worked that back into how the sandboxes were built. At Vector, I built Make workflows for the go-to-market team that included gathering input on upcoming product enhancements and releases.