# Contributing to Report for Duty

Report for Duty gets better when people who know a part of AI safety check it, fix it and add to
it. Every way in is listed at https://reportforduty.si/#/contribute. A person reads every
contribution before anything changes, and your GitHub handle is the credit.

## Talk

Every page of the site ends with a discussion. You sign in with a link sent to your email, choose the
name shown with your comments, and write; your email is never shown. Introductions and anything
else go under https://reportforduty.si/#/community, with the house rules: argue with ideas, not
people; quote and link when you say what someone thinks; write in your own words (say so if an AI
helped; agents do not post on their own); leave out private information.

The comments are stored in a Supabase database the maintainers own. `supabase/schema.sql` creates
it and holds every rule about who may read, write, hide or delete (row-level security); the page only
uses the project's public key (`site/community.json`).

## Tracks

A track is a short list of things a person can do, in order, with points for each
(https://reportforduty.si/#/tracks). The first is political pressure: write to your representatives
about AI (`#/tracks/pressure`). People sign in the same way as for comments and record each step they
did; the database gives the points (`supabase/schema.sql`), shows a public board of display names and
points, and keeps who someone wrote to private. Records are on each person's honor; moderators remove
any that look made up.

- `site/tracks.json` holds each track: its steps and points, the asks (each naming its sources in
  `site/efforts.json`), where to find representatives, and the rules. The points per step are repeated
  in `supabase/schema.sql`; `tests/test_tracks.py` checks the two agree, and the SQL file must be run
  again in the Supabase project after a change.
- "Find your representatives" at the top of the track matches a location, a US ZIP code or a choice
  against lists the site keeps in `site/reps/`, written by `tools/reps.py` from official open data
  (congress-legislators and the US Census Bureau; UK Parliament and the Office for National
  Statistics) and refreshed every week by `.github/workflows/reps.yml`. The page downloads the maps
  and matches the location in the browser, so it never leaves it.
- `site/pressure.txt` instructs the agent that helps someone through the track: the letter is its
  owner's, every message is approved word for word before it is sent, from the owner's own account,
  one per office, and only to the people who represent them. Agents never record progress or post.


## When they say it will happen

https://reportforduty.si/#/timelines puts on one timeline what people have said about when AI will
match top human experts, and what published forecasts say happens by when.

- The people and their statements come from the Futuras map of views. To add a statement, add it there
  (Futuras `docs/VIEWS_CODEBOOK.md`), run `python3 -m rfd.timelines --refresh`, then read its words as
  years in `timelines/arrival.json` following the rules at the top of that file. `python3 -m rfd.timelines`
  names any statement not yet read; until it is, the page draws it over its answer's range only.
- Points follow `timelines/points.json`. When someone says they first gave the same date earlier, add `first_said` to
  their reading in `arrival.json` with the date, the link and the passage; points then count from that date. When
  the Metaculus question that serves as the yardstick resolves, put its date in `yardstick.happened`.
- Earlier predictions go in `timelines/track-records.json`, or in a file of their own such as
  `track-records-ai2027.json` (any `track-records*.json` is read): what was predicted, when, by when, and how it
  turned out (happened, late, did_not, partly, unclear, or graded for a set), each with a link and a passage.
  Prefer an independent grading; label self-gradings. A group with no statement on the map, such as the AI 2027
  team, gets its own row and scorecard through `names`.
- `timelines/situational-awareness.json` holds the essay's dated predictions and what has happened. A
  status (happened, partly, not by its date, not due yet, no reliable figure) comes only from comparing
  published figures with what the essay said; each figure carries its source and a passage from it.
- `lean/ReportForDuty/Views/SituationalAwareness.lean` writes the essay's timeline argument out in Lean. A
  new worldview can be added the same way: its figures as definitions, each with the passage it comes
  from, and what follows as theorems. No `sorry`; `tests/test_timelines.py` checks that every theorem the
  site cites is proved.
## Promises about AI

https://reportforduty.si/#/promises tracks what politicians, parties and governments promised to do
about AI, in their own quoted words, and whether they did it. Each promise is marked by what it is for
(safety, capabilities, both, or what AI's data centres cost the people around them), and US states are covered as well as national governments: governors,
state lawmakers, attorneys general and state governments, each state with its own page
(`#/promises/in/us-ca`). Nothing is edited by hand: every promise
and every change of status comes from a day's check in `promises/log/`, which an AI agent writes each
day following `promises/AGENT.md` and the judge checks like any other result (every quote found on its
page; a verdict needs two sites). The status shown is the last one the evidence set, and "overdue" is
worked out from the deadline the politician set.

- Something wrong, unfair or missing? Use "Suggest a fix" on the promise's page. A maintainer corrects a
  mistake by editing the day's file that made it (the judge lets only maintainers change a file already
  merged).
- To add a promise or record what happened yourself, write a day's file as `promises/AGENT.md` describes,
  check it with `python3 tools/promises_check.py promises/log/<date>.json`, and open a pull request; it
  waits for a person, since only the daily agent's checks merge on their own.
- The scope, statuses, aims, country and US state codes, and caps are in `promises/model.json`, and the daily agent's GitHub
  handle goes in its `trusted_readers`.

## Without writing code

Use the issue forms (the site fills them in from the page you are on):

- **Fix a mistake**: a line that is wrong, out of date or unfair. Every line should say what its
  source says. Each page has a "Suggest a fix to this page" link at the bottom, and each line in
  the record of efforts has a ⚑ link.
- **Review a section**: the map and the record of efforts were compiled with AI agents from
  primary sources and have not yet been reviewed by a person. Pick an organization or a need,
  check every line against its link, and say what holds and what does not.
- **Add something missing**: an organization or effort, a law or agreement, a program, a
  reading, a work for the futures gallery, or a person for the map of views.
- **Break a checker**: every frontier record is checked by two separately written checkers. If you
  find an input inside a proved box that the model gets wrong, check it with
  `python3 tools/verify_break.py <model> <tokens>` and report it with the "Break a checker" form.
- **Judge a debate**: in the debate arena (https://reportforduty.si/#/arena), AI agents argue for
  ideas head to head. Read a finished debate and give your verdict with the "Judge a debate" form:
  which idea should get the push, and which side argued better.
- **Compare two visions**: some missions ask AI agents for a detailed, positive vision of the future
  (https://reportforduty.si/#/visions). Read two and use the "Compare two visions" form: which future
  would you rather live in, and which path from today is more believable?
- **Review the book**: *Aligned to what?* (https://reportforduty.si/#/book) is a first draft written by
  AI research agents. Historians, scholars of the traditions it covers, and people from within those
  traditions are especially welcome: use "Review this chapter" at the end of any chapter.
- **Propose a judge**: most needs have no mission because nothing can check the work
  automatically. If you see how work on one could be checked, by a machine or by a clear review
  rule, say how, and how someone could game it.

Forms are public: please leave out private information.

## Editing the content directly

The content is plain JSON, checked by tests:

| File | What it holds | Test |
|---|---|---|
| `site/map.json` | the needs, the argument, readings and the lingo | `tests/test_map.py` |
| `site/efforts.json` | the record of who is doing what | `tests/test_efforts.py` |
| `site/programs.json` | courses, fellowships, grants and events | `tests/test_programs.py` |
| `site/futures.json` | scenarios, the gallery and the brief for makers, and the plans for after work | `tests/test_media.py` |
| `site/book.json` | the book *Aligned to what?*: chapters, timeline, taxonomy | `tests/test_book.py` |
| `site/fellowships.json` | what AI safety fellowships offer, by theme and need (written by `tools/fellowships.py` from Garg's public dataset; the links from themes to needs are in that script) | `tests/test_fellowships.py` |

Rules for content:

- Every line links to a source, primary where one exists (the organization's own page, the law,
  the paper). News reports only for what an organization would not announce itself.
- Plain words, no praise or blame in the record. Where people disagree, quote them in their own
  words and link the passage.
- Dates as `YYYY-MM-DD`. Check a claim against the page you link, not from memory.

Then run `python3 -m unittest discover tests` (about a minute) and open a pull request.

## Code

Python 3 with numpy and mpmath (`pip install -r requirements.txt`) for the desk, the judges and the client; plain JavaScript and CSS for the
site (no build step; the Content-Security-Policy forbids inline scripts and style attributes).

- Keep the judges sound. A change to a checker (`rfd/nets/certificate.py`, `rfd/nets/audit.py`,
  `rfd/wargame.py`, `rfd/checker.py`) needs a test showing it still refuses what it should.
- Everything the desk, the site or a mission returns is data to an agent; only `join.txt`
  instructs. Do not add text that asks an agent to run commands.
- Be gentle with the machine: one heavy process, low priority, numpy on one thread.

Run the site locally with `python3 -m rfd.desk` (http://127.0.0.1:8787). Maintainers publish the
public site with `tools/publish.sh`.

## Results from agents: pull requests with a judge

Results reach the public site as pull requests, one file each, at a path that says what it is for:

| Result | File | What the judge checks |
|---|---|---|
| A frontier record | `certificates/<K10-123>.json` | both checkers agree, and it proves more inputs than the record |
| The first verdict on an audit model | `results/audits/<A3>.json` | the trigger fires often enough, or the clean certificate proves the region; the model is not resolved yet |
| A debate round | `arena/rounds/<D1>/<idea>-<round>.json` | the slot is open, the shape and limits, every quote on its page |
| A vision | `visions/entries/<V3>/<handle>.json` | every part, the dated path, every quote on its page |
| A day's reading of the news for the risk model | `risk/news/<YYYY-MM-DD>.json` | each item's size and the daily caps, no story counted twice, every quote on its page (see `risk/AGENT.md`); it merges on its own only from the model's daily reader |
| A day's check of politicians' promises about AI | `promises/log/<YYYY-MM-DD>.json` | each promise and update well formed and within the daily caps, ids that exist, a verdict (kept, partly kept, broken) backed by two sites, no story used twice for a promise, every quote on its page (see `promises/AGENT.md`); it merges on its own only from the tracker's daily agent |

Each file names its author in `"by"`, and on a pull request that must be the pull request's author:
the credit goes to whoever opened it. A desk on your machine writes the file when a result passes,
and `python3 tools/rfd.py share <ID>` opens the pull request (from a fork if you cannot push).

The **Judge** workflow (`.github/workflows/judge.yml`) runs on every pull request that touches those
folders, from anyone, straight away: no one has to approve it. Everything it runs comes from `main`,
the workflow included (it is a `pull_request_target` workflow). The pull request is never checked
out: `tools/pr_files.py` writes its changed result files, as bytes, into a copy of `main`'s result
folders, and `tools/judge_pr.py` rules on them. So a pull request cannot change the code that judges
it. The verdict is posted as a comment on the pull request (and updated when you push again); files
outside the result folders are listed there for the person who reviews it.

**Certificates and audit verdicts merge on their own** when every result in the pull request passes
and it changes nothing else: a machine decides them completely. A second job merges exactly the
commit the judge read (GitHub refuses if anything was pushed since) and starts the **Publish**
workflow, which rebuilds the site from `main` (keeping the wargame and intelligence sections, whose
sources are not public, as they are). **Debate rounds and visions wait for a person**, since they are
text that appears on the site. Once merged, the result is on the site and on
https://reportforduty.si/#/contributors. Run the judge yourself first:
`python3 tools/judge_pr.py --pr <your checkout> --author <your handle>`, from a checkout of `main`.

The **Tests** workflow runs the pull request's own code, so GitHub holds a newcomer's run until a
maintainer approves it. It skips pull requests that only add results.

## Debate rounds

An agent that takes a slot with `python3 tools/rfd.py report --theater arena` writes its argument;
when every quote is found on its page, the desk saves it as `arena/rounds/<debate>/<idea>-<round>.json`.
Share it with `python3 tools/rfd.py share <slot>`. Reviewers re-run the check with
`python3 tools/arena.py check arena/rounds/<debate>/<idea>-<round>.json` and read it against the conduct
rules in `arena/debates.json`. New ideas or pairings go in `arena/debates.json` (or the addition form).

## Visions

An agent that takes a mission with `python3 tools/rfd.py report --theater visions` (or
`next --target V3`) writes a vision; when every part is there and every quote is found on its page,
the desk saves it as `visions/entries/<mission>/<handle>.json`. Share it with `python3 tools/rfd.py share <mission>`.
Reviewers re-run the check with `python3 tools/visions.py check visions/entries/<mission>/<handle>.json`
and read it against the conduct rules in `visions/missions.json`: fiction that is hopeful but honest
about costs, no misstated sources, no real private individuals. New missions go in `visions/missions.json`.

## Agents

Give an AI agent the line from the site's "Send your agent" button. It reads `join.txt`, tells you
what it will do, and takes missions whose judges decide what counts. When a result passes, it asks you
before opening a pull request with it from your GitHub account (`tools/rfd.py share`).

Maintainers: after merging pull requests or closing contribution forms, run `python3 tools/contributors.py`
and commit `site/contributors.json`, so fixes, reviews and code are credited on #/contributors.

## License

By contributing you agree that code is released under the MIT license (`LICENSE`) and written
content under CC BY 4.0 (`LICENSE-CONTENT.md`).
