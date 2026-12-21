# jira-issue-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/jira-issue-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/jira-issue-doctor/issues)

A zero-dependency Python CLI that audits a Jira issues
CSV export offline. Jira will happily keep a Done issue
with no resolution, an In Progress issue carrying a
resolution, a Highest priority bug with no assignee, a
story with no points in the sprint, and the same summary
filed twice in the open backlog, and nobody notices
until the sprint report, the velocity chart, or the
release notes quietly stop adding up. Jira's own reports
chart the data as recorded. This tool audits the export
itself for the contradictions: status, resolution, and
resolved date disagreeing, overdue and stale open work,
missing owners and estimates, duplicate summaries,
orphan subtasks, childless epics, label case variants
splitting filters, and open issues left behind in a
closed sprint.

It runs on your own machine, in CI, or inside a cleanup
script, with no account, no API token and no network. No
backlog data leaves the machine, which matters when the
file is the whole product backlog.

## Install

Requires Python 3.9 or newer. No dependencies beyond the
standard library.

```bash
pip install jira-issue-doctor
```

Or run it straight from the source checkout:

```bash
python3 jira_issue_doctor.py samples/sample.csv --as-of 2026-12-18
```

## Input

One issue per row, as Jira exports it. The only required
column is `Issue key` or `Summary`; a file with neither
is rejected with exit 2. Optional columns the checks use
when present: `Issue id`, `Issue Type`, `Status`,
`Priority`, `Assignee`, `Reporter`, `Created`, `Updated`,
`Due date`, `Resolved`, `Labels`, `Components`,
`Sprint`, `Story Points` (also `Custom field (Story
Points)`), `Parent`, `Epic Link`, `Parent summary`,
`Time Spent`, `Original Estimate`, `Remaining
Estimate`, `Resolution`, `Fix versions`, `Affects
versions`, and `Description`. Extra columns are ignored,
so a full export works as-is. An optional column that is
absent entirely switches its checks off instead of
flagging every row.

Header matching is case-insensitive, and underscores,
hyphens, and parentheses fold to spaces, so `Issue key`,
`issue_key`, `ISSUE-KEY`, and `Custom field (Story
Points)` all match.

Jira repeats columns: `Labels`, `Components`, and
`Sprint` each appear once per value on the widest issue
in the export. Repeated headers are merged, so every
value is read, and a label repeated across two `Labels`
columns is reported. Sprint cells in the raw
greenhopper form, a bracketed blob carrying `name=` and
`state=` pairs, are parsed for the sprint name and
state. Plain sprint names pass through as-is, and the
sprint state checks only fire when the export actually
carries a state.

Statuses are classified by the words they carry, because
Jira workflows are custom: Done, Resolved, Closed,
Complete, and Cancelled read as done; To Do, In
Progress, In Review, Backlog, Blocked, Reopened, and
similar read as open. A status matching neither is
reported as unknown and skipped by the status-dependent
checks, never guessed at.

For a custom workflow, run
`python3 jira_issue_doctor.py export.csv --status-map statuses.txt`.
Use one assignment per line in a local UTF-8 file:

```text
Terminé = done
Closed for review = open
```

The full status name matches case-insensitively before
the word rules, so "Closed for review" can still count
as open. Other statuses keep the usual rules. Blank
lines are ignored; a malformed line reports its line
number and exits with code 2.

Dates accept ISO 8601 with or without a timezone, the
Jira display form (`18/Dec/26 10:30 AM`), and a few
common export forms. Time values accept plain seconds,
as Jira exports them, and the duration form Jira shows
in the UI (`2h 30m`, with a 5 day week and 8 hour day).

Staleness and overdue are judged as of now by default.
`--as-of YYYY-MM-DD` pins the audit date, which is how
the bundled samples are run below so their numbers never
drift.

## Usage

```bash
# Audit an issues export (exit 1 if any error is found)
python3 jira_issue_doctor.py issues-export.csv

# CI gate: fail on warnings too
python3 jira_issue_doctor.py export.csv --strict

# A 14 day stale window instead of the default 30
python3 jira_issue_doctor.py export.csv --stale-days 14

# Machine-readable findings for a fixing spreadsheet
python3 jira_issue_doctor.py export.csv --format csv --out findings.csv
python3 jira_issue_doctor.py export.csv --json

# Read from stdin
cat issues.csv | python3 jira_issue_doctor.py -
```

| Flag | Default | Meaning |
| --- | --- | --- |
| `csv_file` | required | Jira issues CSV path, or `-` for stdin |
| `--format text\|json\|csv` | `text` | Report format; csv is one finding per row |
| `--json` | off | Shortcut for `--format json` |
| `--check` | off | CI gate: exit 1 when any error is found |
| `--strict` | off | Exit 1 on warnings as well as errors |
| `--fail-on error\|warning\|never` | `error` | Fail level; `--strict` and `--check` override it |
| `--stale-days DAYS` | `30` | Days with no update before an open issue is stale; exactly this many counts |
| `--as-of YYYY-MM-DD` | now | Judge overdue, staleness, and future dates as of this date |
| `--status-map FILE` | off | Map exact workflow names to open or done before matching words |
| `--verbose` | off | Show every finding, not just examples |
| `--max-examples N` | `5` | Example findings per check code in text mode |
| `--out FILE` | stdout | Write the report to a file |

Exit codes: 0 clean at the fail level, 1 findings at or
above the fail level, 2 file or usage error (missing
file, or no Issue key or Summary column, so the file is
not a Jira issues export).

## Example

Real output from the bundled messy sample
(`samples/sample.csv`, 29 data rows, one of them
malformed, so 28 issues), first 45 lines:

```text
jira-issue-doctor 1.0.0
Issues: 28  Open: 22  Done: 5
Audit date: 2026-12-18 00:00  Stale limit: 30 days
Health score: 28/100
Errors: 16  Warnings: 22
Open story points: 35
Busiest assignee: Ana Ruiz with 7 open issues

By status:
  To Do: 14
  In Progress: 8
  Done: 4
  Closed: 1
  Frobnicate: 1
By type:
  Task: 16
  Story: 7
  Bug: 2
  Epic: 2
  Sub-task: 1
By priority:
  highest    1
  high       5
  medium     16
  low        4
  lowest     0
  unknown    2
Top labels:
  checkout: 4
  data: 4
  backend: 3
  admin: 2
  billing: 2
Top components:
  Web: 13
  API: 11
  Billing: 2
  Mobile: 2
Top sprints:
  Sprint 24: 22
  Sprint 23: 3
  Sprint 12: 1
  Sprint 18: 1
  Sprint 19: 1

```

Every finding then prints grouped by code, with the
issue key and what is wrong. The sample exits 1. Its 16
errors and 22 warnings cover nearly every check in the
tool: a Done issue with no resolution, a Closed issue
with no resolved date, an In Progress issue carrying a
resolution, a resolved date before the created date, an
overdue open task, an unassigned Highest priority bug,
negative and non-numeric story points, a subtask with no
parent, an empty summary, invalid and future dates, a
duplicate and an empty issue key, and a malformed row,
plus warnings for stale and duplicate open work, missing
priority, assignee, reporter, due date, and story
points, a reopened smell in a closed sprint, a childless
epic, and a label spelled two ways.

The other bundled samples:

* `samples/clean.csv`: 10 issues, 0 errors, 0 warnings,
  health 100/100, exit 0. It covers an epic with children,
  a subtask with a parent, done issues with resolutions
  and resolved dates, and repeated Labels, Components,
  and Sprint columns.
* `samples/warnings-only.csv`: 11 issues, 0 errors,
  15 warnings (a stale story, missing priority, assignee,
  reporter, due date, and story points, zero points, time
  logged with no estimate, remaining estimate on a done
  issue, a childless epic, a duplicate open summary, a
  label case variant, an empty description, a reopened
  smell, and an open bug in a closed sprint), health
  73/100, exit 0 by default and exit 1 with `--strict`.

## What it checks

Errors:

* `done-no-resolution`: a done status with no resolution,
  or the placeholder `Unresolved`, so reports cannot tell
  fixed from wont-fix.
* `done-no-resolved-date`: a done status with no resolved
  date, so cycle time cannot be measured.
* `open-with-resolution`: an open status carrying a real
  resolution, so done reports and open reports both claim
  the issue.
* `resolved-before-created`, `updated-before-created`:
  dates that read backwards.
* `overdue-open`: due date passed and the issue is still
  open. Due exactly on the audit date is not overdue.
* `unassigned-high-priority`: High or Highest priority,
  open, and no assignee. The most urgent work has no
  owner.
* `empty-summary`: an empty summary or a bare placeholder
  such as TBD, so the issue cannot be searched or triaged.
* `subtask-no-parent`: a subtask with no parent and no
  epic link, rolling up into nothing.
* `negative-story-points`, `invalid-story-points`: points
  below zero, or not a number, corrupting velocity totals.
* `invalid-date`, `future-date`: a created, updated, due,
  or resolved date that does not parse, or a created,
  updated, or resolved date after the audit date. A
  future due date is a plan, never flagged.
* `empty-issue-key`, `duplicate-issue-key`: a row with no
  key, reported by row number, or the same key exported
  twice, compared after case folding.
* `missing-status`: no status at all, outside every
  workflow column.
* `malformed-row`: more or fewer cells than the header,
  the sign of an unquoted comma shifting the columns. The
  row is skipped and reported.

Warnings:

* `stale-open`: open and not updated for at least
  `--stale-days` (default 30, exactly 30 counts). Falls
  back to the created date when there is no updated date.
* `missing-priority`, `missing-assignee`,
  `missing-reporter`, `missing-due-date`: open issues
  missing the fields that make a backlog sortable,
  ownable, confirmable, and decidable. Epics need no due
  date. An unassigned High or Highest issue gets the
  error above instead of the assignee warning, not both.
* `duplicate-summary-open`: the same normalized summary
  on another open issue, so the backlog carries the same
  work twice. The first open issue is the original; later
  ones are flagged against it. Done duplicates are
  history and never flagged.
* `missing-story-points`, `zero-story-points`: an open
  story or task with no points, or 0 points reading as
  free work. Bugs, epics, and subtasks need no points.
* `time-spent-no-estimate`: time logged against no
  original estimate, so estimate accuracy cannot be
  judged.
* `remaining-estimate-on-done`: a done issue still
  carrying remaining estimate, inflating remaining-work
  reports.
* `reopened-smell`: an open issue, In Progress included,
  still carrying a resolved date. It was resolved once
  and reopened, or the date was never cleared.
* `empty-description`: no description, so whoever picks
  the issue up starts from the summary alone.
* `epic-no-children`: an epic no issue in the export
  points at, by parent key, epic link, or parent summary.
  Only judged when the export carries a parent or epic
  column. A partial export can make a real epic look
  childless, so this is a warning, never an error.
* `label-case-variant`: a label spelled with different
  case than the export majority, which splits label
  filters. Only the minority spelling is flagged, once
  per issue carrying it.
* `duplicate-label`: the same label twice on one issue
  across the repeated Labels columns.
* `open-in-closed-sprint`: an open issue still sitting in
  a sprint whose state is CLOSED, so it fell out of the
  sprint without being replanned. Only determinable when
  the export carries sprint state in the greenhopper
  blob; plain sprint names never fire it.
* `done-in-active-sprint`: a done issue still in an
  ACTIVE sprint, distorting the sprint report.
* `stale-sprint-on-done`: resolved at least 90 days ago
  but still carrying a sprint value. A sprint on recently
  done work is normal history and never flagged.
* `unknown-status`, `unknown-priority`: a status that
  reads as neither open nor done, or a priority outside
  Highest, High, Medium, Low, and Lowest. Custom values
  warn rather than error.
* `missing-created-date`, `due-before-created`,
  `invalid-time-value`: an issue whose age cannot be
  judged, a due date before the issue was filed, or a
  time value that is neither seconds nor a duration.

The summary also prints open and done counts, open story
points, the busiest assignee, by-status, by-type, and
by-priority breakdowns, top labels, components, and
sprints, an open-issues-per-assignee table, a per-issue
health table ranked riskiest first (risk score 10 per
error and 3 per warning; HIGH at 20 or more, MEDIUM at 6
or more), and findings by code.

## Health score

```text
health = max(0, 100 - (100 * errors + 20 * warnings) // issues)
```

One error per issue scores 0. A clean file scores 100.
The score is a triage number for comparing exports over
time, not a grade.

## Judgment calls

* Statuses are classified by their words, not matched
  against one workflow. A custom status the tool cannot
  read is reported once as unknown and skipped by the
  status-dependent checks, because guessing whether
  "Frobnicate" means done would invent findings.
* `Unresolved` is not a resolution. Jira writes it on
  open issues, so it counts as no resolution everywhere:
  clean on open work, an error on done work.
* Missing-field warnings judge open issues only. A done
  issue with no priority, reporter, due date, or points
  is history; flagging it would bury the open backlog
  that still needs decisions.
* Duplicate summaries are a warning, not an error, and
  only among open issues. Recurring work can share a
  summary on purpose, so the merge decision is a human
  one.
* Label case variants flag only the minority spelling.
  Flagging every issue carrying either spelling would
  bury the one row that needs renaming.
* Sprint state checks need sprint state. Plain sprint
  names carry none, so open-in-closed-sprint and
  done-in-active-sprint only fire on the greenhopper
  blob form. The tool never infers a sprint is closed
  from its number or name.
* A sprint on recently done work is history. Only done
  work resolved at least 90 days ago still carrying a
  sprint is flagged.
* Thresholds are inclusive: exactly 30 days silent is
  stale. It is configurable with `--stale-days`.
* Optional columns that are absent entirely switch their
  checks off: no Story Points column means no
  missing-points findings, and likewise for assignee,
  reporter, due date, description, and the rest.
* The audit date defaults to now, and `--as-of` pins it,
  so a scheduled export can be re-audited later with the
  same answer.

## Development

```bash
python3 -m unittest discover -s tests
```

144 tests, zero dependencies. Samples live in `samples/`
and are covered by the test suite, so the numbers in
this README cannot drift silently.

## License

MIT. Copyright (c) 2026 Amir Hussain.
