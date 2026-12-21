# Changelog

## Unreleased

* `--status-map FILE` classifies named Jira statuses as
  open or done before the built-in word checks.

## 1.0.0 - 2026-12-18

Initial release.

* Offline audit of one Jira issues CSV export, one issue
  per row. Only the Issue key or Summary column is
  required; a file with neither is rejected with exit 2.
  Header matching is case-insensitive and folds
  underscores, hyphens, and parentheses to spaces, so
  Custom field (Story Points) and Custom field (Sprint)
  match. Absent optional columns switch their checks
  off.
* Repeated Jira columns merge: Labels, Components,
  Sprint, and version columns each appear once per value
  in a real export, and every repeated column is read.
  Sprint cells in the raw greenhopper blob form are
  parsed for sprint name and state; plain sprint names
  pass through.
* Statuses are classified by the words they carry (Done,
  Resolved, Closed, Cancelled read as done; To Do, In
  Progress, In Review, Backlog, Blocked, Reopened read as
  open), because Jira workflows are custom. An
  unrecognised status warns once and is skipped by the
  status-dependent checks.
* Errors: done with no resolution (Unresolved counts as
  none), done with no resolved date, open with a real
  resolution, resolved or updated before created, overdue
  open issues, unassigned High or Highest priority open
  issues, empty or placeholder summaries, subtasks with
  no parent, negative or non-numeric story points,
  invalid dates, future created, updated, or resolved
  dates (a future due date is a plan, never flagged),
  empty or duplicate issue keys, missing status,
  malformed rows.
* Warnings: stale open issues (not updated for at least
  `--stale-days`, default 30, exactly 30 counts), open
  issues missing priority, assignee, reporter, or due
  date (epics need no due date), duplicate summaries
  among open issues, open stories and tasks with missing
  or zero story points, time spent with no original
  estimate, remaining estimate on done issues, reopened
  smells (a resolved date on an open issue), empty
  descriptions, epics with no children in the export,
  label case variants (minority spelling only), duplicate
  labels across repeated columns, open issues in a
  closed sprint and done issues in an active sprint
  (only when the export carries sprint state), sprints
  still carried by work resolved at least 90 days ago,
  unknown status or priority values, missing created
  dates, due dates before created dates, invalid time
  values.
* Dates accept ISO 8601, the Jira display form
  (18/Dec/26 10:30 AM), and common export forms. Time
  values accept plain seconds and Jira duration form
  (2h 30m, 5 day week, 8 hour day).
* Report: issues, open and done counts, health score
  (100 minus (100 times errors plus 20 times warnings)
  divided by issues, floored at 0), audit date and stale
  limit, open story points, busiest assignee, by-status,
  by-type, and by-priority breakdowns, top labels,
  components, and sprints, open issues per assignee,
  per-issue health table ranked riskiest first,
  findings by code, findings grouped by code.
* Flags: `--format text|json|csv`, `--json`, `--check`,
  `--strict`, `--fail-on error|warning|never`,
  `--stale-days`, `--as-of`, `--verbose`,
  `--max-examples`, `--out`. Exit codes 0 clean at the
  fail level, 1 findings at or above it, 2 file or usage
  error.
* Samples: `samples/clean.csv` (10 issues, health 100,
  exit 0), `samples/warnings-only.csv` (11 issues, 0
  errors, 15 warnings, health 73, exit 0 by default and
  1 with `--strict`), `samples/sample.csv` (29 data
  rows, one malformed, 28 issues, 16 errors, 22
  warnings, health 28, exit 1), all run with
  `--as-of 2026-12-18`.
* Judgment calls: statuses classified by their words,
  never guessed; Unresolved is not a resolution;
  missing-field warnings judge open issues only;
  duplicate summaries warn and only among open issues;
  label case variants flag only the minority spelling;
  sprint state checks need sprint state in the export;
  a sprint on recently done work is history.
* Zero dependencies, Python 3.9 or newer. 141 tests.
