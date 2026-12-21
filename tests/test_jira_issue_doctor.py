"""Tests for jira_issue_doctor."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import jira_issue_doctor as doctor

AS_OF = datetime(2026, 12, 18, tzinfo=timezone.utc)
SAMPLES = os.path.join(os.path.dirname(__file__), "..", "samples")

HEADER = ["Issue key", "Issue id", "Summary", "Issue Type", "Status",
          "Priority", "Assignee", "Reporter", "Created", "Updated",
          "Due date", "Resolved", "Labels", "Labels", "Components",
          "Components", "Sprint", "Sprint", "Story Points", "Parent",
          "Parent summary", "Time Spent", "Original Estimate",
          "Remaining Estimate", "Resolution", "Fix versions",
          "Affects versions", "Description"]
HEADER_LINE = ",".join(HEADER)
INDEX = {}
for _i, _name in enumerate(HEADER):
    INDEX.setdefault(_name, []).append(_i)

CLOSED_BLOB = ("[id=19,rapidViewId=3,state=CLOSED,name=Sprint 19,"
               "startDate=2026-11-16,endDate=2026-11-30,sequence=19]")
ACTIVE_BLOB = ("[id=24,rapidViewId=3,state=ACTIVE,name=Sprint 24,"
               "startDate=2026-12-14,endDate=2026-12-28,sequence=24]")
FUTURE_BLOB = ("[id=25,rapidViewId=3,state=FUTURE,name=Sprint 25,"
               "sequence=25]")


def make_row(**overrides):
    """One clean open task row, with field overrides."""
    row = {
        "key": "PROJ-1", "issue_id": "1001",
        "summary": "Fix login redirect", "type": "Task",
        "status": "To Do", "priority": "Medium",
        "assignee": "Sara Kim", "reporter": "Maya Chen",
        "created": "2026-12-10", "updated": "2026-12-15",
        "due": "2026-12-29", "resolved": "",
        "labels": ("backend",), "components": ("Web",),
        "sprints": ("Sprint 24",), "points": "2",
        "parent": "", "parent_summary": "", "spent": "",
        "original": "3600", "remaining": "3600",
        "resolution": "Unresolved", "fix": "", "affects": "",
        "description": "Users land on the home page after login.",
    }
    row.update(overrides)
    cells = [""] * len(HEADER)
    scalars = {
        "Issue key": "key", "Issue id": "issue_id",
        "Summary": "summary", "Issue Type": "type",
        "Status": "status", "Priority": "priority",
        "Assignee": "assignee", "Reporter": "reporter",
        "Created": "created", "Updated": "updated",
        "Due date": "due", "Resolved": "resolved",
        "Story Points": "points", "Parent": "parent",
        "Parent summary": "parent_summary",
        "Time Spent": "spent",
        "Original Estimate": "original",
        "Remaining Estimate": "remaining",
        "Resolution": "resolution",
        "Fix versions": "fix", "Affects versions": "affects",
        "Description": "description",
    }
    for header, field in scalars.items():
        cells[INDEX[header][0]] = str(row[field])
    for header, field in (("Labels", "labels"),
                          ("Components", "components"),
                          ("Sprint", "sprints")):
        for pos, value in zip(INDEX[header], row[field]):
            cells[pos] = value
    out = []
    for value in cells:
        if "," in value or '"' in value:
            value = '"%s"' % value.replace('"', '""')
        out.append(value)
    return ",".join(out)


def audit_text(text, **opt_overrides):
    opts = doctor.default_opts()
    opts.update(opt_overrides)
    issues, findings = doctor.parse_csv_text(text, AS_OF)
    findings.extend(doctor.audit(issues, AS_OF, opts))
    return issues, findings


def audit_rows(rows, **opt_overrides):
    return audit_text(HEADER_LINE + "\n" + "\n".join(rows) + "\n",
                      **opt_overrides)


def codes(findings):
    return [item.code for item in findings]


class TestParsingHelpers(unittest.TestCase):
    def test_parse_timestamp_iso(self):
        parsed = doctor.parse_timestamp("2026-12-12T09:30:00Z")
        self.assertEqual(parsed.hour, 9)
        self.assertEqual(parsed.tzinfo, timezone.utc)

    def test_parse_timestamp_space_form(self):
        parsed = doctor.parse_timestamp("2026-12-12 09:30")
        self.assertEqual((parsed.day, parsed.minute), (12, 30))

    def test_parse_timestamp_date_only(self):
        parsed = doctor.parse_timestamp("2026-12-12")
        self.assertEqual(parsed.hour, 0)

    def test_parse_timestamp_jira_display_form(self):
        parsed = doctor.parse_timestamp("18/Dec/26 10:30 AM")
        self.assertEqual((parsed.year, parsed.month, parsed.day,
                          parsed.hour), (2026, 12, 18, 10))

    def test_parse_timestamp_jira_display_pm(self):
        parsed = doctor.parse_timestamp("03/Jan/2027 2:15 PM")
        self.assertEqual((parsed.month, parsed.hour), (1, 14))

    def test_parse_timestamp_jira_date_only(self):
        parsed = doctor.parse_timestamp("18/Dec/26")
        self.assertEqual((parsed.month, parsed.day), (12, 18))

    def test_parse_timestamp_invalid(self):
        self.assertIsNone(doctor.parse_timestamp("not-a-date"))
        self.assertIsNone(doctor.parse_timestamp(""))
        self.assertIsNone(doctor.parse_timestamp(None))

    def test_parse_number(self):
        self.assertEqual(doctor.parse_number("5"), (5.0, True))
        self.assertEqual(doctor.parse_number("2.5"), (2.5, True))
        self.assertEqual(doctor.parse_number("1,000"), (1000.0, True))
        self.assertEqual(doctor.parse_number(""), (None, True))
        self.assertEqual(doctor.parse_number("five"), (None, False))

    def test_parse_time_seconds_plain(self):
        self.assertEqual(doctor.parse_time_seconds("7200"),
                         (7200.0, True))

    def test_parse_time_seconds_duration(self):
        self.assertEqual(doctor.parse_time_seconds("2h 30m"),
                         (9000.0, True))

    def test_parse_time_seconds_jira_week_day(self):
        # Jira calendar: 1w is 5 days, 1d is 8 hours.
        self.assertEqual(doctor.parse_time_seconds("1w"),
                         (5 * 8 * 3600.0, True))
        self.assertEqual(doctor.parse_time_seconds("1d"),
                         (8 * 3600.0, True))

    def test_parse_time_seconds_invalid(self):
        self.assertEqual(doctor.parse_time_seconds("soon"),
                         (None, False))
        self.assertEqual(doctor.parse_time_seconds(""), (None, True))

    def test_normalize_header(self):
        self.assertEqual(doctor.normalize_header("Issue key"),
                         "issue key")
        self.assertEqual(doctor.normalize_header("ISSUE-KEY"),
                         "issue key")
        self.assertEqual(
            doctor.normalize_header("Custom field (Story Points)"),
            "custom field story points")

    def test_normalize_summary(self):
        self.assertEqual(
            doctor.normalize_summary("Fix Login Redirect!"),
            doctor.normalize_summary("fix-login-redirect"))

    def test_placeholder_summary(self):
        self.assertTrue(doctor.is_placeholder_summary(""))
        self.assertTrue(doctor.is_placeholder_summary("TBD"))
        self.assertTrue(doctor.is_placeholder_summary("(No summary)"))
        self.assertFalse(
            doctor.is_placeholder_summary("Fix login redirect"))

    def test_classify_status_open(self):
        for status in ("To Do", "In Progress", "In Review",
                       "Backlog", "Selected for Development",
                       "Reopened", "Blocked", "Open"):
            self.assertEqual(doctor.classify_status(status),
                             "open", status)

    def test_classify_status_done(self):
        for status in ("Done", "Resolved", "Closed", "Cancelled",
                       "Complete"):
            self.assertEqual(doctor.classify_status(status),
                             "done", status)

    def test_classify_status_unknown_and_missing(self):
        self.assertEqual(doctor.classify_status("Frobnicate"),
                         "unknown")
        self.assertEqual(doctor.classify_status(""), "missing")
        self.assertEqual(doctor.classify_status(None), "missing")

    def test_has_resolution(self):
        self.assertFalse(doctor.has_resolution("Unresolved"))
        self.assertFalse(doctor.has_resolution(""))
        self.assertTrue(doctor.has_resolution("Done"))
        self.assertTrue(doctor.has_resolution("Won't Fix"))

    def test_person_is_missing(self):
        self.assertTrue(doctor.person_is_missing(""))
        self.assertTrue(doctor.person_is_missing("Unassigned"))
        self.assertFalse(doctor.person_is_missing("Sara Kim"))

    def test_extract_issue_key(self):
        self.assertEqual(doctor.extract_issue_key("PROJ-123"),
                         "PROJ-123")
        self.assertEqual(
            doctor.extract_issue_key("PROJ-123: Checkout revamp"),
            "PROJ-123")
        self.assertEqual(doctor.extract_issue_key(""), "")
        self.assertEqual(doctor.extract_issue_key("no key here"), "")

    def test_parse_sprint_plain_name(self):
        parsed = doctor.parse_sprint_cell("Sprint 24")
        self.assertEqual(parsed, {"name": "Sprint 24",
                                  "state": None})

    def test_parse_sprint_blob(self):
        parsed = doctor.parse_sprint_cell(CLOSED_BLOB)
        self.assertEqual(parsed["name"], "Sprint 19")
        self.assertEqual(parsed["state"], "closed")

    def test_parse_sprint_empty(self):
        self.assertIsNone(doctor.parse_sprint_cell("  "))

    def test_split_list_cell_labels(self):
        self.assertEqual(
            doctor.split_list_cell("labels", "backend;api,urgent"),
            ["backend", "api", "urgent"])

    def test_split_list_cell_components_keep_commas(self):
        self.assertEqual(
            doctor.split_list_cell("components", "Web, Mobile"),
            ["Web, Mobile"])

    def test_normalize_type(self):
        self.assertEqual(doctor.normalize_type("Sub-task"), "subtask")
        self.assertEqual(doctor.normalize_type("User Story"),
                         "userstory")


class TestParsing(unittest.TestCase):
    def test_clean_row_has_no_findings(self):
        _, findings = audit_rows([make_row()])
        self.assertEqual(findings, [])

    def test_repeated_label_columns_merge(self):
        issues, _ = audit_rows([make_row(
            labels=("backend", "api"))])
        self.assertEqual(issues[0]["labels"], ["backend", "api"])

    def test_repeated_component_and_sprint_columns_merge(self):
        issues, _ = audit_rows([make_row(
            components=("Web", "API"),
            sprints=("Sprint 23", "Sprint 24"))])
        self.assertEqual(issues[0]["components"], ["Web", "API"])
        self.assertEqual(
            [s["name"] for s in issues[0]["sprints"]],
            ["Sprint 23", "Sprint 24"])

    def test_custom_field_story_points_header(self):
        text = ("Issue key,Summary,Status,"
                "Custom field (Story Points)\n"
                "PROJ-1,Fix login,To Do,5\n")
        issues, _ = audit_text(text)
        self.assertEqual(issues[0]["story_points"], 5.0)

    def test_custom_field_sprint_header(self):
        text = ("Issue key,Summary,Status,Custom field (Sprint)\n"
                "PROJ-1,Fix login,To Do,Sprint 24\n")
        issues, _ = audit_text(text)
        self.assertEqual(issues[0]["sprints"][0]["name"],
                         "Sprint 24")

    def test_snake_case_headers(self):
        text = ("issue_key,summary,status,story_points\n"
                "PROJ-1,Fix login,To Do,3\n")
        issues, _ = audit_text(text)
        self.assertEqual(issues[0]["key"], "PROJ-1")
        self.assertEqual(issues[0]["story_points"], 3.0)

    def test_bom_header(self):
        text = "\ufeff" + HEADER_LINE + "\n" + make_row() + "\n"
        issues, findings = audit_text(text)
        self.assertEqual(len(issues), 1)
        self.assertEqual(findings, [])

    def test_no_key_or_summary_column_rejected(self):
        with self.assertRaises(ValueError):
            audit_text("Name,Value\nfoo,bar\n")

    def test_empty_file_rejected(self):
        with self.assertRaises(ValueError):
            audit_text("")

    def test_malformed_row_skipped_and_reported(self):
        _, findings = audit_rows([make_row(), make_row() + ",extra"])
        self.assertIn("malformed-row", codes(findings))

    def test_blank_lines_ignored(self):
        text = HEADER_LINE + "\n\n" + make_row() + "\n\n"
        issues, findings = audit_text(text)
        self.assertEqual(len(issues), 1)
        self.assertEqual(findings, [])

    def test_empty_issue_key(self):
        _, findings = audit_rows([make_row(key="")])
        self.assertIn("empty-issue-key", codes(findings))

    def test_duplicate_issue_key(self):
        _, findings = audit_rows([
            make_row(), make_row(summary="Another summary")])
        self.assertEqual(codes(findings).count(
            "duplicate-issue-key"), 1)

    def test_duplicate_issue_key_case_folded(self):
        _, findings = audit_rows([
            make_row(), make_row(key="proj-1",
                                 summary="Another summary")])
        self.assertIn("duplicate-issue-key", codes(findings))

    def test_missing_status(self):
        _, findings = audit_rows([make_row(status="")])
        self.assertIn("missing-status", codes(findings))

    def test_unknown_status_skips_status_checks(self):
        _, findings = audit_rows([make_row(
            status="Frobnicate", assignee="", priority="")])
        self.assertIn("unknown-status", codes(findings))
        self.assertNotIn("missing-assignee", codes(findings))
        self.assertNotIn("missing-priority", codes(findings))

    def test_unknown_priority(self):
        _, findings = audit_rows([make_row(priority="Critical")])
        self.assertIn("unknown-priority", codes(findings))

    def test_absent_optional_columns_switch_checks_off(self):
        text = ("Issue key,Summary,Status\n"
                "PROJ-1,Fix login,To Do\n")
        _, findings = audit_text(text)
        self.assertEqual(findings, [])

    def test_summary_only_export_accepted(self):
        text = "Summary,Status\nFix login,To Do\n"
        issues, _ = audit_text(text)
        self.assertEqual(issues[0]["key"], "row 2")


class TestStatusResolutionChecks(unittest.TestCase):
    def test_done_no_resolution(self):
        _, findings = audit_rows([make_row(
            status="Done", resolved="2026-12-16",
            remaining="0")])
        self.assertIn("done-no-resolution", codes(findings))

    def test_done_with_resolution_is_clean(self):
        _, findings = audit_rows([make_row(
            status="Done", resolved="2026-12-16",
            remaining="0", resolution="Done")])
        self.assertEqual(findings, [])

    def test_done_no_resolved_date(self):
        _, findings = audit_rows([make_row(
            status="Closed", resolution="Done", remaining="0")])
        self.assertIn("done-no-resolved-date", codes(findings))

    def test_open_with_resolution(self):
        _, findings = audit_rows([make_row(
            status="In Progress", resolution="Fixed")])
        self.assertIn("open-with-resolution", codes(findings))

    def test_open_unresolved_resolution_is_clean(self):
        _, findings = audit_rows([make_row(resolution="Unresolved")])
        self.assertEqual(findings, [])

    def test_reopened_smell(self):
        _, findings = audit_rows([make_row(
            status="In Progress", resolved="2026-12-01")])
        self.assertIn("reopened-smell", codes(findings))

    def test_cancelled_counts_as_done(self):
        _, findings = audit_rows([make_row(
            status="Cancelled", resolved="2026-12-16",
            remaining="0")])
        self.assertIn("done-no-resolution", codes(findings))


class TestDateChecks(unittest.TestCase):
    def test_resolved_before_created(self):
        _, findings = audit_rows([make_row(
            status="Done", resolution="Done", remaining="0",
            created="2026-12-10", resolved="2026-12-05",
            updated="2026-12-10")])
        self.assertIn("resolved-before-created", codes(findings))

    def test_updated_before_created(self):
        _, findings = audit_rows([make_row(
            created="2026-12-10", updated="2026-12-01")])
        self.assertIn("updated-before-created", codes(findings))

    def test_due_before_created(self):
        _, findings = audit_rows([make_row(
            status="Done", resolution="Done", remaining="0",
            created="2026-12-10", due="2026-12-01",
            resolved="2026-12-16")])
        self.assertIn("due-before-created", codes(findings))

    def test_invalid_date(self):
        _, findings = audit_rows([make_row(created="not-a-date")])
        self.assertIn("invalid-date", codes(findings))

    def test_future_created_date(self):
        _, findings = audit_rows([make_row(
            created="2027-01-05", updated="2027-01-05",
            due="2027-02-01")])
        self.assertEqual(codes(findings).count("future-date"), 2)

    def test_future_due_date_is_a_plan_not_an_error(self):
        _, findings = audit_rows([make_row(due="2027-06-01")])
        self.assertEqual(findings, [])

    def test_missing_created_date(self):
        _, findings = audit_rows([make_row(created="")])
        self.assertIn("missing-created-date", codes(findings))

    def test_jira_display_dates_accepted(self):
        _, findings = audit_rows([make_row(
            created="10/Dec/26 9:00 AM",
            updated="15/Dec/26 9:00 AM",
            due="29/Dec/26")])
        self.assertEqual(findings, [])


class TestOpenBacklogChecks(unittest.TestCase):
    def test_overdue_open(self):
        _, findings = audit_rows([make_row(
            created="2026-11-25", due="2026-12-01")])
        self.assertIn("overdue-open", codes(findings))

    def test_done_past_due_is_not_overdue(self):
        _, findings = audit_rows([make_row(
            status="Done", resolution="Done", remaining="0",
            created="2026-11-25", due="2026-12-01",
            resolved="2026-12-02", updated="2026-12-02")])
        self.assertNotIn("overdue-open", codes(findings))

    def test_due_on_as_of_is_not_overdue(self):
        _, findings = audit_rows([make_row(due="2026-12-18")])
        self.assertNotIn("overdue-open", codes(findings))

    def test_stale_open(self):
        _, findings = audit_rows([make_row(
            created="2026-09-01", updated="2026-10-01",
            due="2027-01-31")])
        self.assertIn("stale-open", codes(findings))

    def test_stale_boundary_exactly_stale_days_counts(self):
        # Updated 2026-11-18, as of 2026-12-18: 30 days.
        _, findings = audit_rows([make_row(
            created="2026-11-01", updated="2026-11-18",
            due="2027-01-31")])
        self.assertIn("stale-open", codes(findings))

    def test_stale_uses_created_when_no_updated(self):
        _, findings = audit_rows([make_row(
            created="2026-09-01", updated="", due="2027-01-31")])
        self.assertIn("stale-open", codes(findings))

    def test_stale_days_option(self):
        rows = [make_row(created="2026-12-01",
                         updated="2026-12-10", due="2027-01-31")]
        _, findings = audit_rows(rows, stale_days=7)
        self.assertIn("stale-open", codes(findings))
        _, findings = audit_rows(rows, stale_days=30)
        self.assertNotIn("stale-open", codes(findings))

    def test_done_issue_is_not_stale(self):
        _, findings = audit_rows([make_row(
            status="Done", resolution="Done", remaining="0",
            created="2026-09-01", updated="2026-10-01",
            resolved="2026-10-01", due="2026-10-02",
            sprints=())])
        self.assertNotIn("stale-open", codes(findings))

    def test_unassigned_high_priority_is_error(self):
        _, findings = audit_rows([make_row(
            priority="Highest", assignee="")])
        match = [f for f in findings
                 if f.code == "unassigned-high-priority"]
        self.assertEqual(len(match), 1)
        self.assertEqual(match[0].severity, "error")
        self.assertNotIn("missing-assignee", codes(findings))

    def test_unassigned_medium_is_warning(self):
        _, findings = audit_rows([make_row(assignee="Unassigned")])
        self.assertIn("missing-assignee", codes(findings))

    def test_missing_priority_open(self):
        _, findings = audit_rows([make_row(priority="")])
        self.assertIn("missing-priority", codes(findings))

    def test_missing_reporter_open(self):
        _, findings = audit_rows([make_row(reporter="")])
        self.assertIn("missing-reporter", codes(findings))

    def test_missing_due_date_open(self):
        _, findings = audit_rows([make_row(due="")])
        self.assertIn("missing-due-date", codes(findings))

    def test_epic_needs_no_due_date(self):
        _, findings = audit_rows([
            make_row(key="PROJ-9", summary="Big epic",
                     type="Epic", due="", points="",
                     original="", remaining=""),
            make_row(parent="PROJ-9")])
        self.assertNotIn("missing-due-date", codes(findings))

    def test_done_missing_fields_not_flagged(self):
        _, findings = audit_rows([make_row(
            status="Done", resolution="Done", remaining="0",
            resolved="2026-12-16", priority="", reporter="",
            due="", points="")])
        for code in ("missing-priority", "missing-reporter",
                     "missing-due-date", "missing-story-points"):
            self.assertNotIn(code, codes(findings))


class TestPointsAndTimeChecks(unittest.TestCase):
    def test_missing_story_points_story(self):
        _, findings = audit_rows([make_row(
            type="Story", points="")])
        self.assertIn("missing-story-points", codes(findings))

    def test_missing_story_points_task(self):
        _, findings = audit_rows([make_row(points="")])
        self.assertIn("missing-story-points", codes(findings))

    def test_bug_needs_no_story_points(self):
        _, findings = audit_rows([make_row(
            type="Bug", points="")])
        self.assertNotIn("missing-story-points", codes(findings))

    def test_zero_story_points(self):
        _, findings = audit_rows([make_row(
            type="Story", points="0")])
        self.assertIn("zero-story-points", codes(findings))
        self.assertNotIn("missing-story-points", codes(findings))

    def test_negative_story_points(self):
        _, findings = audit_rows([make_row(
            type="Story", points="-3")])
        self.assertIn("negative-story-points", codes(findings))

    def test_invalid_story_points(self):
        _, findings = audit_rows([make_row(
            status="Done", resolution="Done", remaining="0",
            resolved="2026-12-16", points="five")])
        self.assertIn("invalid-story-points", codes(findings))

    def test_fractional_story_points_ok(self):
        _, findings = audit_rows([make_row(points="0.5")])
        self.assertEqual(findings, [])

    def test_time_spent_no_estimate(self):
        _, findings = audit_rows([make_row(
            spent="7200", original="")])
        self.assertIn("time-spent-no-estimate", codes(findings))

    def test_time_spent_with_estimate_ok(self):
        _, findings = audit_rows([make_row(spent="7200")])
        self.assertEqual(findings, [])

    def test_remaining_estimate_on_done(self):
        _, findings = audit_rows([make_row(
            status="Done", resolution="Done",
            resolved="2026-12-16", remaining="7200")])
        self.assertIn("remaining-estimate-on-done",
                      codes(findings))

    def test_invalid_time_value(self):
        _, findings = audit_rows([make_row(remaining="soon")])
        self.assertIn("invalid-time-value", codes(findings))

    def test_negative_time_value(self):
        _, findings = audit_rows([make_row(spent="-3600")])
        self.assertIn("invalid-time-value", codes(findings))

    def test_duration_time_values_accepted(self):
        _, findings = audit_rows([make_row(
            spent="1h", original="2h", remaining="1h")])
        self.assertEqual(findings, [])


class TestContentAndHierarchyChecks(unittest.TestCase):
    def test_empty_summary(self):
        _, findings = audit_rows([make_row(summary="")])
        self.assertIn("empty-summary", codes(findings))

    def test_placeholder_summary(self):
        _, findings = audit_rows([make_row(summary="TBD")])
        self.assertIn("empty-summary", codes(findings))

    def test_empty_description(self):
        _, findings = audit_rows([make_row(description="")])
        self.assertIn("empty-description", codes(findings))

    def test_duplicate_summary_open(self):
        _, findings = audit_rows([
            make_row(),
            make_row(key="PROJ-2",
                     summary="Fix login redirect!")])
        match = [f for f in findings
                 if f.code == "duplicate-summary-open"]
        self.assertEqual(len(match), 1)
        self.assertEqual(match[0].issue, "PROJ-2")

    def test_duplicate_summary_done_not_flagged(self):
        _, findings = audit_rows([
            make_row(),
            make_row(key="PROJ-2", status="Done",
                     resolution="Done", remaining="0",
                     resolved="2026-12-16")])
        self.assertNotIn("duplicate-summary-open", codes(findings))

    def test_subtask_no_parent(self):
        _, findings = audit_rows([make_row(
            type="Sub-task", points="")])
        self.assertIn("subtask-no-parent", codes(findings))

    def test_subtask_with_parent_ok(self):
        _, findings = audit_rows([make_row(
            type="Subtask", points="", parent="PROJ-9")])
        self.assertNotIn("subtask-no-parent", codes(findings))

    def test_epic_no_children(self):
        _, findings = audit_rows([make_row(
            type="Epic", summary="Big epic", due="", points="",
            original="", remaining="")])
        self.assertIn("epic-no-children", codes(findings))

    def test_epic_with_child_by_parent_key(self):
        _, findings = audit_rows([
            make_row(key="PROJ-9", type="Epic",
                     summary="Big epic", due="", points="",
                     original="", remaining=""),
            make_row(parent="PROJ-9")])
        self.assertNotIn("epic-no-children", codes(findings))

    def test_epic_with_child_by_parent_summary(self):
        _, findings = audit_rows([
            make_row(key="PROJ-9", type="Epic",
                     summary="Big epic", due="", points="",
                     original="", remaining=""),
            make_row(parent_summary="Big epic")])
        self.assertNotIn("epic-no-children", codes(findings))

    def test_epic_not_judged_without_parent_column(self):
        text = ("Issue key,Summary,Issue Type,Status\n"
                "PROJ-9,Big epic,Epic,In Progress\n")
        _, findings = audit_text(text)
        self.assertNotIn("epic-no-children", codes(findings))

    def test_duplicate_label(self):
        _, findings = audit_rows([make_row(
            labels=("backend", "backend"))])
        self.assertIn("duplicate-label", codes(findings))

    def test_label_case_variant_minority_only(self):
        _, findings = audit_rows([
            make_row(key="PROJ-1", summary="First task"),
            make_row(key="PROJ-2", summary="Second task"),
            make_row(key="PROJ-3", summary="Third task",
                     labels=("Backend",))])
        match = [f for f in findings
                 if f.code == "label-case-variant"]
        self.assertEqual(len(match), 1)
        self.assertEqual(match[0].issue, "PROJ-3")

    def test_label_same_case_everywhere_ok(self):
        _, findings = audit_rows([
            make_row(key="PROJ-1", summary="First task"),
            make_row(key="PROJ-2", summary="Second task")])
        self.assertNotIn("label-case-variant", codes(findings))


class TestSprintChecks(unittest.TestCase):
    def test_open_in_closed_sprint(self):
        _, findings = audit_rows([make_row(
            sprints=(CLOSED_BLOB,))])
        self.assertIn("open-in-closed-sprint", codes(findings))

    def test_open_in_active_sprint_ok(self):
        _, findings = audit_rows([make_row(
            sprints=(ACTIVE_BLOB,))])
        self.assertEqual(findings, [])

    def test_open_in_future_sprint_ok(self):
        _, findings = audit_rows([make_row(
            sprints=(FUTURE_BLOB,))])
        self.assertEqual(findings, [])

    def test_plain_sprint_name_never_fires_state_checks(self):
        _, findings = audit_rows([make_row(
            sprints=("Sprint 19",))])
        self.assertEqual(findings, [])

    def test_done_in_active_sprint(self):
        _, findings = audit_rows([make_row(
            status="Done", resolution="Done", remaining="0",
            resolved="2026-12-16", sprints=(ACTIVE_BLOB,))])
        self.assertIn("done-in-active-sprint", codes(findings))

    def test_stale_sprint_on_old_done(self):
        _, findings = audit_rows([make_row(
            status="Done", resolution="Done", remaining="0",
            created="2026-05-20", updated="2026-06-01",
            due="2026-06-02", resolved="2026-06-01",
            sprints=("Sprint 12",))])
        self.assertIn("stale-sprint-on-done", codes(findings))

    def test_recent_done_sprint_is_history(self):
        _, findings = audit_rows([make_row(
            status="Done", resolution="Done", remaining="0",
            resolved="2026-12-16", sprints=("Sprint 23",))])
        self.assertEqual(findings, [])


class TestSummaryAndRender(unittest.TestCase):
    def test_hygiene_by_component_and_sprint(self):
        issues, findings = audit_rows([
            make_row(components=("Web", "Web"), points="",
                     sprints=(ACTIVE_BLOB, "Sprint 24"),
                     priority="High", assignee="", due="2026-12-17"),
            make_row(key="PROJ-2", components=("Web", "API"),
                     updated="2026-12-16", assignee="Unassigned",
                     sprints=("Sprint 25",), points="0"),
            make_row(key="PROJ-3", status="Done", components=("API",)),
        ], stale_days=2)
        summary = doctor.summarize(issues, findings)
        report = json.loads(doctor.render_json(summary, findings, AS_OF))
        api = {"open": 1, "stale": 1, "overdue": 0,
               "unassigned": 1, "missing_story_points": 0}
        self.assertEqual(report["summary"]["by_component_hygiene"], {
            "Web": {"open": 2, "stale": 2, "overdue": 1,
                    "unassigned": 2, "missing_story_points": 1},
            "API": api})
        self.assertEqual(report["summary"]["by_sprint_hygiene"], {
            "Sprint 24": {"open": 1, "stale": 1, "overdue": 1,
                          "unassigned": 1, "missing_story_points": 1},
            "Sprint 25": api})
        text = doctor.render_text(summary, findings, doctor.default_opts(), AS_OF)
        self.assertIn("Hygiene by component:", text)
        self.assertIn("Hygiene by sprint:", text)
        self.assertRegex(text, r"Web\s+2\s+2\s+1\s+2\s+1")
        self.assertRegex(text, r"Sprint 25\s+1\s+1\s+0\s+1\s+0")

    def test_absent_hygiene_columns(self):
        issues, findings = audit_text("Issue key,Status\nPROJ-1,Open\n")
        summary = doctor.summarize(issues, findings)
        self.assertNotIn("by_component_hygiene", summary)
        self.assertNotIn("by_sprint_hygiene", summary)
        text = doctor.render_text(summary, findings, doctor.default_opts(), AS_OF)
        self.assertNotIn("Hygiene by", text)

    def test_hygiene_columns_are_independent(self):
        summary = doctor.summarize(*audit_text("Issue key,Sprint\n"))
        self.assertEqual(summary["by_sprint_hygiene"], {})
        self.assertNotIn("by_component_hygiene", summary)
        summary = doctor.summarize(*audit_text(
            "Issue key,Status,Component\nPROJ-1,To Do,Web\n"))
        self.assertNotIn("by_sprint_hygiene", summary)
        self.assertEqual(summary["by_component_hygiene"]["Web"], {
            "open": 1, "stale": 0, "overdue": 0,
            "unassigned": 0, "missing_story_points": 0})

    def test_health_score_formula(self):
        issues, findings = audit_rows([
            make_row(key="PROJ-1", summary=""),
            make_row(key="PROJ-2", summary="Second task",
                     description="")])
        summary = doctor.summarize(issues, findings)
        # 1 error, 1 warning, 2 issues: 100 - 120 // 2.
        self.assertEqual(summary["health_score"], 40)

    def test_health_score_floored_at_zero(self):
        issues, findings = audit_rows([make_row(
            summary="", status="Done", due="2026-12-01",
            created="2026-11-01")])
        summary = doctor.summarize(issues, findings)
        self.assertEqual(summary["health_score"], 0)

    def test_summary_counts(self):
        issues, findings = audit_rows([
            make_row(key="PROJ-1", summary="First task"),
            make_row(key="PROJ-2", summary="Second task",
                     status="Done", resolution="Done",
                     remaining="0", resolved="2026-12-16")])
        summary = doctor.summarize(issues, findings)
        self.assertEqual(summary["issues"], 2)
        self.assertEqual(summary["open_issues"], 1)
        self.assertEqual(summary["done_issues"], 1)
        self.assertEqual(summary["by_status"]["To Do"], 1)
        self.assertEqual(summary["by_priority"]["medium"], 2)
        self.assertEqual(summary["open_story_points"], 2)

    def test_by_assignee_open_only(self):
        issues, findings = audit_rows([
            make_row(key="PROJ-1", summary="First task"),
            make_row(key="PROJ-2", summary="Second task",
                     status="Done", resolution="Done",
                     remaining="0", resolved="2026-12-16")])
        summary = doctor.summarize(issues, findings)
        self.assertEqual(len(summary["by_assignee"]), 1)
        self.assertEqual(summary["busiest_assignee"]["open"], 1)

    def test_findings_by_code(self):
        issues, findings = audit_rows([
            make_row(key="PROJ-1", description=""),
            make_row(key="PROJ-2", summary="Second task",
                     description="")])
        summary = doctor.summarize(issues, findings)
        self.assertEqual(
            summary["findings_by_code"]["empty-description"], 2)

    def test_per_issue_risk_order(self):
        issues, findings = audit_rows([
            make_row(key="PROJ-1", summary="Clean task"),
            make_row(key="PROJ-2", summary="")])
        summary = doctor.summarize(issues, findings)
        self.assertEqual(summary["per_issue"][0]["issue"],
                         "PROJ-2")
        self.assertEqual(summary["per_issue"][0]["risk"],
                         "MEDIUM")

    def test_risk_levels(self):
        self.assertEqual(doctor.risk_level(20), "HIGH")
        self.assertEqual(doctor.risk_level(6), "MEDIUM")
        self.assertEqual(doctor.risk_level(3), "LOW")

    def test_render_text_clean(self):
        issues, findings = audit_rows([make_row()])
        text = doctor.render_text(
            doctor.summarize(issues, findings), findings,
            doctor.default_opts(), AS_OF)
        self.assertIn("Health score: 100/100", text)
        self.assertIn("No findings", text)

    def test_render_text_max_examples(self):
        rows = [make_row(key="PROJ-%d" % i,
                         summary="Task %d" % i,
                         description="")
                for i in range(1, 8)]
        issues, findings = audit_rows(rows)
        opts = doctor.default_opts()
        opts["max_examples"] = 2
        text = doctor.render_text(
            doctor.summarize(issues, findings), findings,
            opts, AS_OF)
        self.assertIn("... and 5 more", text)

    def test_render_text_verbose_shows_all(self):
        rows = [make_row(key="PROJ-%d" % i,
                         summary="Task %d" % i,
                         description="")
                for i in range(1, 8)]
        issues, findings = audit_rows(rows)
        opts = doctor.default_opts()
        opts["verbose"] = True
        text = doctor.render_text(
            doctor.summarize(issues, findings), findings,
            opts, AS_OF)
        self.assertNotIn("more (use --verbose)", text)

    def test_render_json_shape(self):
        issues, findings = audit_rows([make_row(description="")])
        report = json.loads(doctor.render_json(
            doctor.summarize(issues, findings), findings, AS_OF))
        self.assertEqual(report["tool"], "jira-issue-doctor")
        self.assertEqual(report["summary"]["warnings"], 1)
        self.assertEqual(report["findings"][0]["code"],
                         "empty-description")

    def test_render_csv_shape(self):
        _, findings = audit_rows([make_row(description="")])
        text = doctor.render_csv(findings)
        lines = text.strip().split("\n")
        self.assertEqual(lines[0], "issue,code,severity,message")
        self.assertIn("empty-description", lines[1])


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = doctor.main(argv)
    return code, out.getvalue(), err.getvalue()


class TestCli(unittest.TestCase):
    def write_csv(self, text):
        handle = tempfile.NamedTemporaryFile(
            "w", suffix=".csv", delete=False, encoding="utf-8")
        handle.write(text)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return handle.name

    def test_clean_file_exits_zero(self):
        path = self.write_csv(
            HEADER_LINE + "\n" + make_row() + "\n")
        code, out, _ = run_cli([path, "--as-of", "2026-12-18"])
        self.assertEqual(code, 0)
        self.assertIn("Health score: 100/100", out)

    def test_error_exits_one(self):
        path = self.write_csv(
            HEADER_LINE + "\n" + make_row(summary="") + "\n")
        code, _, _ = run_cli([path, "--as-of", "2026-12-18"])
        self.assertEqual(code, 1)

    def test_warning_only_exits_zero_by_default(self):
        path = self.write_csv(
            HEADER_LINE + "\n" + make_row(description="") + "\n")
        code, _, _ = run_cli([path, "--as-of", "2026-12-18"])
        self.assertEqual(code, 0)

    def test_strict_fails_on_warnings(self):
        path = self.write_csv(
            HEADER_LINE + "\n" + make_row(description="") + "\n")
        code, _, _ = run_cli(
            [path, "--as-of", "2026-12-18", "--strict"])
        self.assertEqual(code, 1)

    def test_fail_on_never_is_report_only(self):
        path = self.write_csv(
            HEADER_LINE + "\n" + make_row(summary="") + "\n")
        code, _, _ = run_cli(
            [path, "--as-of", "2026-12-18",
             "--fail-on", "never"])
        self.assertEqual(code, 0)

    def test_fail_on_warning(self):
        path = self.write_csv(
            HEADER_LINE + "\n" + make_row(description="") + "\n")
        code, _, _ = run_cli(
            [path, "--as-of", "2026-12-18",
             "--fail-on", "warning"])
        self.assertEqual(code, 1)

    def test_check_flag(self):
        path = self.write_csv(
            HEADER_LINE + "\n" + make_row(summary="") + "\n")
        code, _, _ = run_cli(
            [path, "--as-of", "2026-12-18", "--check",
             "--fail-on", "never"])
        self.assertEqual(code, 1)

    def test_json_flag(self):
        path = self.write_csv(
            HEADER_LINE + "\n" + make_row() + "\n")
        code, out, _ = run_cli(
            [path, "--as-of", "2026-12-18", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["summary"]["issues"], 1)

    def test_format_csv(self):
        path = self.write_csv(
            HEADER_LINE + "\n" + make_row(description="") + "\n")
        code, out, _ = run_cli(
            [path, "--as-of", "2026-12-18", "--format", "csv"])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("issue,code,severity"))

    def test_missing_file_exits_two(self):
        code, _, err = run_cli(["/no/such/file.csv"])
        self.assertEqual(code, 2)
        self.assertIn("error", err)

    def test_bad_as_of_exits_two(self):
        path = self.write_csv(
            HEADER_LINE + "\n" + make_row() + "\n")
        code, _, _ = run_cli([path, "--as-of", "next week"])
        self.assertEqual(code, 2)

    def test_negative_stale_days_exits_two(self):
        path = self.write_csv(
            HEADER_LINE + "\n" + make_row() + "\n")
        code, _, _ = run_cli([path, "--stale-days", "-1"])
        self.assertEqual(code, 2)

    def test_not_a_jira_export_exits_two(self):
        path = self.write_csv("Name,Value\nfoo,bar\n")
        code, _, _ = run_cli([path])
        self.assertEqual(code, 2)

    def test_out_file(self):
        path = self.write_csv(
            HEADER_LINE + "\n" + make_row() + "\n")
        out_path = path + ".report"
        self.addCleanup(
            lambda: os.path.exists(out_path)
            and os.unlink(out_path))
        code, out, _ = run_cli(
            [path, "--as-of", "2026-12-18", "--out", out_path])
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        with open(out_path, encoding="utf-8") as handle:
            self.assertIn("jira-issue-doctor", handle.read())


class TestSamples(unittest.TestCase):
    def run_sample(self, name, extra=()):
        return run_cli([os.path.join(SAMPLES, name),
                        "--as-of", "2026-12-18"] + list(extra))

    def test_clean_sample(self):
        code, out, _ = self.run_sample("clean.csv")
        self.assertEqual(code, 0)
        self.assertIn("Issues: 10", out)
        self.assertIn("Health score: 100/100", out)
        self.assertIn("Errors: 0  Warnings: 0", out)

    def test_warnings_only_sample(self):
        code, out, _ = self.run_sample("warnings-only.csv")
        self.assertEqual(code, 0)
        self.assertIn("Issues: 11", out)
        self.assertIn("Health score: 73/100", out)
        self.assertIn("Errors: 0  Warnings: 15", out)

    def test_warnings_only_sample_strict(self):
        code, _, _ = self.run_sample(
            "warnings-only.csv", ["--strict"])
        self.assertEqual(code, 1)

    def test_sample(self):
        code, out, _ = self.run_sample("sample.csv")
        self.assertEqual(code, 1)
        self.assertIn("Issues: 28", out)
        self.assertIn("Health score: 28/100", out)
        self.assertIn("Errors: 16  Warnings: 22", out)

    def test_sample_json_counts(self):
        code, out, _ = self.run_sample("sample.csv", ["--json"])
        self.assertEqual(code, 1)
        summary = json.loads(out)["summary"]
        self.assertEqual(summary["open_issues"], 22)
        self.assertEqual(summary["done_issues"], 5)
        self.assertEqual(summary["open_story_points"], 35)


if __name__ == "__main__":
    unittest.main()
