from datetime import date

from modules.auth import is_citizen, is_staff
from modules.display import format_value, print_fields, print_header, print_table
from modules.enum import load_location_types, load_review_states
from modules.prompts import (
    CANCEL_WORD,
    InputCancelled,
    choose_menu_option,
    confirm,
    prompt_choice,
    prompt_date,
    prompt_datetime,
    prompt_int,
    prompt_text,
    run_action,
    select_row,
)
from modules.reports.report import (
    ACCEPTED,
    DETAILS_MAX,
    NOTE_MAX,
    PENDING,
    REJECTED,
    SPOT_MAX,
    SUMMARY_COLUMNS,
    compatible_incidents,
    create_report,
    delete_report,
    eligible_accounts,
    eligible_staff,
    list_locations,
    open_report,
    parse_depth,
    review_report,
    search_reports,
    submission_summary,
    update_report,
)
from modules.validate import RuleViolation

SUMMARY_TITLE = "Report 3: Citizen Submission Summary"
DEFAULT_START = date(2025, 1, 1)
DEFAULT_END = date(2025, 12, 31)

DATE_BASIS_CHOICES = {
    "submitted": "Submission time - when the report was sent to the system.",
    "observed": "Observation time - when the conditions were seen.",
}

REPORT_LIST_COLUMNS = [
    ("Ref", "reportno"),
    ("Reporter", lambda row: f"{row['acctno']} {row['reporter']}"),
    ("Point", "point"),
    ("Observed", "obsat"),
    ("Submitted", "sentat"),
    ("Review", "review"),
    ("Depth (cm)", "depthcm"),
    ("Incident", "incno"),
]

ACCOUNT_COLUMNS = [
    ("Account", "acctno"),
    ("Username", "username"),
    ("Full name", "fullname"),
    ("Role", "role"),
]

LOCATION_COLUMNS = [
    ("Ref", "locno"),
    ("Point name", "locname"),
    ("Barangay", "brgyname"),
    ("Type", "loctype"),
]

INCIDENT_COLUMNS = [
    ("Incident", "incno"),
    ("State", "status"),
    ("Opened", "openedat"),
    ("Closed", "closedat"),
    ("Summary", "summary"),
]


# --------------------------------------------------------------------------
# Main menu
# --------------------------------------------------------------------------

def run_report_menu(connection, current_user):
    while True:
        print_header("Citizen Reports")
        if is_staff(current_user):
            search_label = "Search and view reports"
        else:
            search_label = "Search and view my reports"
        options = [
            ("1", search_label),
            ("2", "Submit a new report"),
            ("3", "Citizen Submission Summary (Report 3)"),
            ("0", "Back"),
        ]
        choice = choose_menu_option(options)
        if choice == "1":
            run_action(_search_and_open, connection, current_user)
        elif choice == "2":
            run_action(_submit_report, connection, current_user)
        elif choice == "3":
            run_action(run_submission_summary, connection, current_user)
        else:
            return


# --------------------------------------------------------------------------
# Search
# --------------------------------------------------------------------------

def _search_and_open(connection, current_user):
    print_header("Find a Report")
    print("Search filters - press Enter to skip any of them. Type /c to cancel.")
    reportno = prompt_text("Report reference (exact)", 8, required=False)

    account = None
    if is_staff(current_user):
        account = prompt_text("Reporting account reference, username or name", 100, required=False)

    location = prompt_text("Location reference, point name, barangay or landmark", 180, required=False)
    review = prompt_choice("Current review", load_review_states(connection), allow_all=True)
    incno = prompt_text("Linked incident reference (exact)", 8, required=False)

    date_basis = prompt_choice("Date range applies to", DATE_BASIS_CHOICES, default="submitted")
    date_from, date_to = _prompt_optional_period()

    rows = search_reports(connection, current_user, reportno=reportno, account=account,
                          location=location, review=review, incno=incno, date_basis=date_basis,
                          date_from=date_from, date_to=date_to)
    if not rows:
        print("  No reports match these filters. Try fewer or different filters.")
        return

    print(f"\n{len(rows)} report(s) found, newest submission first, then reference:")
    chosen = select_row(rows, REPORT_LIST_COLUMNS, "report")
    if chosen:
        run_report_workspace(connection, current_user, chosen["reportno"])


def _prompt_optional_period():
    while True:
        start = prompt_date("From date (inclusive)", required=False)
        end = prompt_date("To date (inclusive)", required=False)
        if start and end and start > end:
            print("  The start date must be no later than the end date.")
            continue
        return start, end


# --------------------------------------------------------------------------
# Report workspace (view, edit, review, delete)
# --------------------------------------------------------------------------

def run_report_workspace(connection, current_user, reportno):
    while True:
        try:
            report = open_report(connection, current_user, reportno)
        except RuleViolation as problem:
            print(f"  ! {problem}")
            return

        _show_report(connection, report)

        options = []
        if report["may_edit"]:
            options.append(("1", "Edit report details"))
        if report["may_review"]:
            if report["review"] == PENDING:
                options.append(("2", "Review (accept / reject)"))
            else:
                options.append(("2", "Correct review or incident link"))
        if report["may_delete"]:
            options.append(("3", "Delete this report (erroneous pending report only)"))
        options.append(("0", "Back"))

        if not report["may_edit"] and report["review"] != PENDING:
            print("  This report has been reviewed. Only authorized staff can correct it.")

        choice = choose_menu_option(options)
        if choice == "1":
            run_action(_edit_report, connection, current_user, report)
        elif choice == "2":
            run_action(_review_report, connection, current_user, report)
        elif choice == "3":
            deleted = _delete_report(connection, current_user, report)
            if deleted:
                return
        else:
            return


def _describe_depth(depth):
    if depth is None:
        return "(unknown - not supplied)"
    return f"{format_value(depth)} cm"


def _show_report(connection, report):
    print_header(f"Report {report['reportno']}")
    account = report["account"]
    location = report["location"]
    review_states = load_review_states(connection)
    fields = [
        ("Reference", report["reportno"]),
        ("Reporting account", f"{account['acctno']} - {account['fullname']} ({account['role']})"),
        ("Point", f"{location['locno']} - {location['locname']} ({location['loctype']})"),
        ("Barangay", f"{location['brgycode']} - {location['brgyname']}"),
        ("Current landmark", location["landmark"]),
        ("Observed at", report["obsat"]),
        ("Submitted at", report["sentat"]),
        ("Spot description", report["spotdesc"]),
        ("Details", report["details"]),
        ("Depth", _describe_depth(report["depthcm"])),
        ("Review", f"{report['review']} - {review_states[report['review']]}"),
    ]

    if report["review"] == PENDING:
        fields.append(("Reviewer", "(not reviewed yet)"))
        fields.append(("Incident link", "(none - pending reports are not linked)"))
    else:
        reviewer = report["reviewer"]
        if reviewer is None:
            fields.append(("Reviewer", report["reviewby"]))
        else:
            fields.append(("Reviewer", f"{reviewer['acctno']} - {reviewer['fullname']}"))
        fields.append(("Reviewed at", report["reviewat"]))
        if report["reviewnt"] is None:
            fields.append(("Review note", "(none)"))
        else:
            fields.append(("Review note", report["reviewnt"]))

        incident = report["incident"]
        if incident is None:
            fields.append(("Incident link", "(none)"))
        else:
            fields.append(("Incident link", f"{incident['incno']} - {incident['status']}"))
            fields.append(("Incident opened", incident["openedat"]))
            if incident["closedat"] is not None:
                fields.append(("Incident closed", incident["closedat"]))
            fields.append(("Incident summary", incident["summary"]))

    fields.append(("Revision", report["revno"]))
    print_fields(fields)


# --------------------------------------------------------------------------
# Create
# --------------------------------------------------------------------------

def _choose_reporting_account(connection, current_user):
    if not is_staff(current_user):
        return current_user["acctno"]

    # A "Both" account may file under itself or pick another citizen.
    if is_citizen(current_user) and confirm("File this report under your own account?"):
        return current_user["acctno"]

    accounts = eligible_accounts(connection)
    if not accounts:
        print("  No active Citizen or Both accounts exist, so no report can be filed.")
        return None
    print("\nEligible reporting accounts (active, role Citizen or Both):")
    chosen = select_row(accounts, ACCOUNT_COLUMNS, "account")
    if chosen is None:
        return None
    return chosen["acctno"]


def _choose_location(connection):
    locations = list_locations(connection)
    if not locations:
        print("  No locations are registered yet, so no report can be filed.")
        return None
    print("\nRegistered monitoring points:")
    chosen = select_row(locations, LOCATION_COLUMNS, "location")
    if chosen is None:
        return None
    return chosen["locno"]


def _prompt_depth(current=None, editing=False):
    if editing:
        if current is None:
            shown = "unknown"
        else:
            shown = format_value(current)
        prompt = f"Depth in cm [Enter = keep {shown}, '-' = unknown]: "
    else:
        prompt = "Depth in cm (0 is a real depth) [optional, Enter = unknown]: "

    while True:
        raw = input(prompt).strip()
        if raw.lower() == CANCEL_WORD:
            raise InputCancelled
        if raw == "":
            if editing:
                return current
            return None
        if raw == "-" and editing:
            return None
        try:
            return parse_depth(raw)
        except RuleViolation as problem:
            print(f"  {problem}")


def _submit_report(connection, current_user):
    print_header("Submit a Citizen Report")
    print("Type /c at any prompt to cancel. Nothing is saved until the end.")

    acctno = _choose_reporting_account(connection, current_user)
    if acctno is None:
        return
    locno = _choose_location(connection)
    if locno is None:
        return

    obsat = prompt_datetime("When did you see the conditions?", default="now")
    spotdesc = prompt_text("Spot description (where exactly)", SPOT_MAX)
    details = prompt_text("Details (what you observed)", DETAILS_MAX)
    depthcm = _prompt_depth()

    report = create_report(connection, current_user, acctno, locno, obsat, spotdesc, details, depthcm)
    print(f"\n  Report {report['reportno']} was submitted. Its review is Pending.")


# --------------------------------------------------------------------------
# Edit
# --------------------------------------------------------------------------

def _edit_report(connection, current_user, report):
    print_header(f"Edit Report {report['reportno']}")
    print("Press Enter to keep a value. Type /c to cancel.")
    print("The reference, reporting account, submission time and review cannot be edited here.")

    changes = {}
    if report["review"] == PENDING:
        if confirm(f"Change the point (currently {report['locno']})?"):
            locno = _choose_location(connection)
            if locno is not None and locno != report["locno"]:
                changes["locno"] = locno
    else:
        print(f"  The point ({report['locno']}) is locked because this report has been reviewed.")

    obsat = prompt_datetime("Observed at", default=report["obsat"])
    if obsat != report["obsat"]:
        changes["obsat"] = obsat

    spotdesc = prompt_text("Spot description", SPOT_MAX, default=report["spotdesc"])
    if spotdesc != report["spotdesc"]:
        changes["spotdesc"] = spotdesc

    details = prompt_text("Details", DETAILS_MAX, default=report["details"])
    if details != report["details"]:
        changes["details"] = details

    depthcm = _prompt_depth(report["depthcm"], editing=True)
    if depthcm != report["depthcm"]:
        changes["depthcm"] = depthcm

    if not changes:
        print("  No changes made.")
        return

    update_report(connection, current_user, report["reportno"], changes, expected_revno=report["revno"])
    print(f"  Report {report['reportno']} was updated.")


# --------------------------------------------------------------------------
# Review / link
# --------------------------------------------------------------------------

def _review_report(connection, current_user, report):
    print_header(f"Review Report {report['reportno']}")
    print("Type /c at any prompt to cancel. Nothing is saved until the end.")

    review_states = load_review_states(connection)
    decisions = {}
    for label in review_states:
        if label != PENDING:
            decisions[label] = review_states[label]
    decision = prompt_choice("Decision", decisions)

    staff = eligible_staff(connection, exclude_acctno=report["acctno"])
    if not staff:
        print("  No eligible active Staff or Both account can review this report.")
        return
    print("\nEligible reviewers (active, role Staff or Both):")
    reviewer = select_row(staff, ACCOUNT_COLUMNS, "reviewer")
    if reviewer is None:
        return

    incno = None
    if decision == ACCEPTED:
        incidents = compatible_incidents(connection, report["locno"], obsat=report["obsat"])
        if not incidents:
            print(f"  No compatible incident exists at point {report['locno']}.")
            print("  Ask staff to open one in Locations > Incidents first, then review again.")
            return
        print(f"\nCompatible incidents at point {report['locno']} (open first):")
        incident = select_row(incidents, INCIDENT_COLUMNS, "incident")
        if incident is None:
            return
        incno = incident["incno"]

    note_required = decision == REJECTED or report["review"] != PENDING
    if decision == REJECTED:
        note_label = "Reason for rejection"
    elif report["review"] != PENDING:
        note_label = "Reason for this correction"
    else:
        note_label = "Acceptance note"
    note = prompt_text(note_label, NOTE_MAX, required=note_required)

    review_report(connection, current_user, report["reportno"], reviewer["acctno"], decision,
                  note=note, incno=incno, expected_revno=report["revno"])
    if incno is None:
        print(f"  Report {report['reportno']} is now {decision}.")
    else:
        print(f"  Report {report['reportno']} is now {decision} and linked to incident {incno}.")


# --------------------------------------------------------------------------
# Delete
# --------------------------------------------------------------------------

def _delete_report(connection, current_user, report):
    print("  Only an erroneous pending report may be deleted. This cannot be undone.")
    if not confirm(f"Delete report {report['reportno']}?"):
        print("  Nothing was deleted.")
        return False
    try:
        delete_report(connection, current_user, report["reportno"], confirmed=True,
                      expected_revno=report["revno"])
    except RuleViolation as problem:
        print(f"  ! {problem}")
        return False
    print(f"  Report {report['reportno']} was deleted.")
    return True


# --------------------------------------------------------------------------
# Report 3: Citizen Submission Summary
# --------------------------------------------------------------------------

def _prompt_summary_period():
    while True:
        start = prompt_date("Start date (inclusive)", default=DEFAULT_START)
        end = prompt_date("End date (inclusive)", default=DEFAULT_END)
        if start <= end:
            return start, end
        print("  The start date must be no later than the end date.")


def run_submission_summary(connection, current_user):
    print_header(SUMMARY_TITLE)
    print("Type /c at any prompt to cancel. Leave a filter blank to include everything.")

    start, end = _prompt_summary_period()
    locno = prompt_text("Location reference (blank = all locations)", 8, required=False)
    review = prompt_choice("Current review disposition", load_review_states(connection), allow_all=True)
    loctype = prompt_choice("Physical type", load_location_types(connection), allow_all=True)
    minimum = prompt_int("Minimum submission count per group", minimum=0, default=0)

    result = submission_summary(connection, current_user, start, end, locno=locno, review=review,
                                loctype=loctype, min_count=minimum)
    filters = result["filters"]

    print_header(SUMMARY_TITLE)
    print(f"  Period (inclusive)  : {format_value(start)} to {format_value(end)}")
    print("  Date basis          : submission time")
    print(f"  Location            : {filters['locno'] or 'All'}")
    print(f"  Review disposition  : {filters['review'] or 'All'} (current saved review)")
    print(f"  Physical type       : {filters['loctype'] or 'All'}")
    print(f"  Minimum submissions : {filters['min_count']}")
    print()

    if not result["rows"]:
        print(f"  {result['message']}")
        return

    print_table(result["rows"], SUMMARY_COLUMNS)
    print(f"\n  {len(result['rows'])} group(s). Counts are submissions, not unique flood occurrences.")
    print("  Unknown depths are left out of depth figures; a recorded 0 cm is included.")
    print("  A blank average or maximum means no depth was known for that group.")
