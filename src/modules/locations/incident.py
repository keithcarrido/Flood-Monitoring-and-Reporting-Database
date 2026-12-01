import re
from datetime import datetime

from database import day_after, fetch_all, fetch_one, transaction
from modules.auth import ACTIVE, STAFF_ROLES, is_staff, require_staff
from modules.display import print_fields, print_header, print_table
from modules.enum import IncidentStatus, load_incident_states
from modules.prompts import (
    InputCancelled,
    choose_menu_option,
    confirm,
    prompt_choice,
    prompt_date_range,
    prompt_datetime,
    prompt_text,
    run_action,
    select_row,
)
from modules.validate import RuleViolation, StaleRecordError, validate_required_text

INCIDENT_LIST_COLUMNS = [
    ("Incident", "incno"),
    ("Opened", "openedat"),
    ("Opened by", lambda row: f"{row['openedby']} {row['openername']}"),
    ("State", "status"),
    ("Closed", "closedat"),
]


# ==========================================================================
# DATABASE: queries and save rules
# ==========================================================================

# --------------------------------------------------------------------------
# Reading
# --------------------------------------------------------------------------

def search_incidents(connection, locno, incno=None, status=None,
                     opened_from=None, opened_to=None, openedby=None):
    query = """
        SELECT i.incno, i.openedat, i.openedby, a.fullname AS openername, i.status, i.closedat
        FROM incident i
        JOIN account a ON a.acctno = i.openedby
        WHERE i.locno = %(locno)s
          AND (%(incno)s IS NULL OR i.incno = %(incno)s)
          AND (%(status)s IS NULL OR i.status = %(status)s)
          AND (%(opened_from)s IS NULL OR i.openedat >= %(opened_from)s)
          AND (%(opened_before)s IS NULL OR i.openedat < %(opened_before)s)
          AND (%(openedby)s IS NULL OR i.openedby = %(openedby)s)
        ORDER BY i.openedat DESC, i.incno
    """
    return fetch_all(connection, query, {
        "locno": locno,
        "incno": incno,
        "status": status,
        "opened_from": opened_from,
        "opened_before": day_after(opened_to),
        "openedby": openedby,
    })


def get_incident(connection, incno):
    query = """
        SELECT i.*, a.fullname AS openername, l.locname, l.loctype
        FROM incident i
        JOIN account a ON a.acctno = i.openedby
        JOIN location l ON l.locno = i.locno
        WHERE i.incno = %s
    """
    return fetch_one(connection, query, (incno,))


def find_open_incident(connection, locno):
    query = "SELECT incno, openedat FROM incident WHERE locno = %s AND status = 'Open'"
    return fetch_one(connection, query, (locno,))


def list_linked_reports(connection, incno):
    query = """
        SELECT reportno, acctno, obsat, sentat, review, depthcm, spotdesc
        FROM report
        WHERE incno = %s
        ORDER BY sentat, reportno
    """
    return fetch_all(connection, query, (incno,))


def list_observations(connection, incno):
    query = """
        SELECT m.monseq, m.obsat, m.savedat, m.staffno, m.trend, m.depthcm,
               r.passable AS roadcheck
        FROM monitor m
        LEFT JOIN roadcheck r ON r.incno = m.incno AND r.monseq = m.monseq
        WHERE m.incno = %s
        ORDER BY m.monseq
    """
    return fetch_all(connection, query, (incno,))


def list_eligible_staff(connection):
    staff_role, both_role = STAFF_ROLES
    query = """
        SELECT acctno, username, fullname, role, regat
        FROM account
        WHERE active = %(active)s
          AND role IN (%(staff_role)s, %(both_role)s)
          AND regat <= %(now)s
        ORDER BY fullname, acctno
    """
    return fetch_all(connection, query, {
        "active": ACTIVE,
        "staff_role": staff_role,
        "both_role": both_role,
        "now": datetime.now(),
    })


# --------------------------------------------------------------------------
# Rule checks used inside transactions
# --------------------------------------------------------------------------

def _check_incident_status(cursor, status):
    cursor.execute("SELECT status FROM statustype WHERE status = %s", (status,))
    if cursor.fetchone() is None:
        cursor.execute("SELECT status FROM statustype ORDER BY status")
        allowed = ""
        for row in cursor.fetchall():
            if allowed:
                allowed += ", "
            allowed += row["status"]
        raise RuleViolation(f"Incident state must be one of: {allowed}.")


def _check_not_future(moment, label):
    if not isinstance(moment, datetime):
        raise RuleViolation(f"{label} is required.")
    if moment > datetime.now():
        raise RuleViolation(f"{label} cannot be in the future.")


def _check_staff_eligible(cursor, acctno, action_time):
    cursor.execute("SELECT role, active, regat FROM account WHERE acctno = %s FOR SHARE", (acctno,))
    account = cursor.fetchone()
    if account is None:
        raise RuleViolation(f"Account {acctno} does not exist.")
    if account["active"] != ACTIVE:
        raise RuleViolation(f"Account {acctno} is inactive and cannot open incidents.")
    if account["role"] not in STAFF_ROLES:
        raise RuleViolation(
            f"Account {acctno} is a {account['role']} account; only {' or '.join(STAFF_ROLES)} accounts can open incidents."
        )
    if account["regat"] > action_time:
        raise RuleViolation(f"Account {acctno} was registered after {action_time:%Y-%m-%d %H:%M}.")


def _lock_incident(cursor, incno, loaded_revno):
    cursor.execute("SELECT * FROM incident WHERE incno = %s FOR UPDATE", (incno,))
    incident = cursor.fetchone()
    if incident is None:
        raise RuleViolation(f"Incident {incno} no longer exists.")
    if incident["revno"] != loaded_revno:
        raise StaleRecordError(f"Incident {incno}")
    return incident


def _linked_time_bounds(cursor, incno):
    cursor.execute("SELECT MIN(obsat) AS earliest, MAX(obsat) AS latest FROM monitor WHERE incno = %s", (incno,))
    monitoring = cursor.fetchone()
    cursor.execute("SELECT MAX(obsat) AS latest FROM report WHERE incno = %s", (incno,))
    reports = cursor.fetchone()

    latest_candidates = []
    if monitoring["latest"] is not None:
        latest_candidates.append(monitoring["latest"])
    if reports["latest"] is not None:
        latest_candidates.append(reports["latest"])

    latest = max(latest_candidates) if latest_candidates else None
    return monitoring["earliest"], latest


def _check_closure_time(incident, closedat, latest_linked):
    _check_not_future(closedat, "Closure time")
    if closedat < incident["openedat"]:
        raise RuleViolation("Closure time cannot be earlier than the opening time.")
    if latest_linked is not None and closedat < latest_linked:
        raise RuleViolation(
            f"Closure time must be no earlier than the latest linked observation ({latest_linked:%Y-%m-%d %H:%M})."
        )


# Incidents at one point may not overlap in time. A missing closure time means
# "still open", so that incident runs on with no end.
def _check_no_overlap(cursor, locno, openedat, closedat, exclude_incno=None):
    query = """
        SELECT incno, openedat, closedat
        FROM incident
        WHERE locno = %(locno)s
          AND (%(exclude)s IS NULL OR incno <> %(exclude)s)
        ORDER BY openedat
    """
    cursor.execute(query, {"locno": locno, "exclude": exclude_incno})
    for other in cursor.fetchall():
        other_ends_after_start = other["closedat"] is None or other["closedat"] > openedat
        this_ends_after_other_start = closedat is None or closedat > other["openedat"]
        if other_ends_after_start and this_ends_after_other_start:
            if other["closedat"] is None:
                other_end = "still open"
            else:
                other_end = f"{other['closedat']:%Y-%m-%d %H:%M}"
            raise RuleViolation(
                f"Incident {other['incno']} at {locno} already covers this time "
                f"({other['openedat']:%Y-%m-%d %H:%M} to {other_end}). "
                "Incidents at one point cannot overlap."
            )


def _next_incident_number(cursor):
    cursor.execute("SELECT incno FROM incident FOR UPDATE")
    highest = 0
    for row in cursor.fetchall():
        match = re.fullmatch(r"I(\d+)", row["incno"])
        if match:
            highest = max(highest, int(match.group(1)))
    return f"I{highest + 1:04d}"


# --------------------------------------------------------------------------
# Saving
# --------------------------------------------------------------------------

def open_incident(connection, locno, openedby, openedat, summary):
    _check_not_future(openedat, "Opening time")
    summary = validate_required_text(summary, "Occurrence summary", 255)
    with transaction(connection) as cursor:
        cursor.execute("SELECT locno FROM location WHERE locno = %s FOR UPDATE", (locno,))
        if cursor.fetchone() is None:
            raise RuleViolation(f"Location {locno} no longer exists.")

        cursor.execute("SELECT incno FROM incident WHERE locno = %s AND status = 'Open'", (locno,))
        already_open = cursor.fetchone()
        if already_open:
            raise RuleViolation(f"{locno} already has an open incident ({already_open['incno']}).")

        _check_staff_eligible(cursor, openedby, openedat)
        _check_incident_status(cursor, IncidentStatus.OPEN)
        # The new incident is open, so it must start after every earlier one closed.
        _check_no_overlap(cursor, locno, openedat, None)

        incno = _next_incident_number(cursor)
        query = """
            INSERT INTO incident (incno, locno, openedat, openedby, summary, status, closedat, revno)
            VALUES (%s, %s, %s, %s, %s, 'Open', NULL, 1)
        """
        cursor.execute(query, (incno, locno, openedat, openedby, summary))
        return incno


def correct_incident(connection, incno, loaded_revno, summary, openedat, closedat):
    _check_not_future(openedat, "Opening time")
    summary = validate_required_text(summary, "Occurrence summary", 255)
    with transaction(connection) as cursor:
        # Lock the location first (same order as open_incident) so corrections and
        # openings at one point are saved one at a time. An incident's location never changes.
        cursor.execute("SELECT locno FROM incident WHERE incno = %s", (incno,))
        located = cursor.fetchone()
        if located is None:
            raise RuleViolation(f"Incident {incno} no longer exists.")
        cursor.execute("SELECT locno FROM location WHERE locno = %s FOR UPDATE", (located["locno"],))
        cursor.fetchone()

        incident = _lock_incident(cursor, incno, loaded_revno)
        earliest_monitoring, latest_linked = _linked_time_bounds(cursor, incno)

        cursor.execute("SELECT regat FROM account WHERE acctno = %s", (incident["openedby"],))
        if cursor.fetchone()["regat"] > openedat:
            raise RuleViolation("Opening time cannot be earlier than the opener's registration.")
        if earliest_monitoring is not None and openedat > earliest_monitoring:
            raise RuleViolation(
                f"Opening time must be no later than the first monitoring observation ({earliest_monitoring:%Y-%m-%d %H:%M})."
            )

        if incident["status"] == IncidentStatus.CLOSED:
            updated_incident = dict(incident)
            updated_incident["openedat"] = openedat
            _check_closure_time(updated_incident, closedat, latest_linked)
        else:
            closedat = None

        _check_no_overlap(cursor, incident["locno"], openedat, closedat, exclude_incno=incno)

        query = """
            UPDATE incident
            SET summary = %s, openedat = %s, closedat = %s, revno = revno + 1
            WHERE incno = %s AND revno = %s
        """
        cursor.execute(query, (summary, openedat, closedat, incno, loaded_revno))


def close_incident(connection, incno, loaded_revno, closedat):
    with transaction(connection) as cursor:
        incident = _lock_incident(cursor, incno, loaded_revno)
        if incident["status"] != IncidentStatus.OPEN:
            raise RuleViolation(f"Incident {incno} is already closed. Closed incidents are never reopened.")

        _, latest_linked = _linked_time_bounds(cursor, incno)
        _check_closure_time(incident, closedat, latest_linked)
        _check_incident_status(cursor, IncidentStatus.CLOSED)

        query = """
            UPDATE incident
            SET status = 'Closed', closedat = %s, revno = revno + 1
            WHERE incno = %s AND revno = %s
        """
        cursor.execute(query, (closedat, incno, loaded_revno))


def delete_incident(connection, incno, loaded_revno):
    with transaction(connection) as cursor:
        incident = _lock_incident(cursor, incno, loaded_revno)
        if incident["status"] != IncidentStatus.OPEN:
            raise RuleViolation("Closed incidents are valid history and cannot be deleted.")

        cursor.execute("SELECT COUNT(*) AS total FROM report WHERE incno = %s", (incno,))
        reports = cursor.fetchone()["total"]
        cursor.execute("SELECT COUNT(*) AS total FROM monitor WHERE incno = %s", (incno,))
        observations = cursor.fetchone()["total"]
        if reports or observations:
            raise RuleViolation(
                f"{incno} cannot be deleted: {reports} linked report(s) and {observations} observation(s) depend on it."
            )

        cursor.execute("DELETE FROM incident WHERE incno = %s", (incno,))


# ==========================================================================
# SCREENS: command-line menus
# ==========================================================================

# Management needs a signed-in Staff or Both account; no user means view only.
def _can_manage(current_user):
    return is_staff(current_user)


# Always rechecks the saved account; a missing user is refused, not let through.
def _check_staff_access(connection, current_user, action_label):
    require_staff(connection, current_user, action_label)


def run_incident_workspace(connection, location, current_user=None):
    while True:
        print_header(f"Incidents at {location['locno']} - {location['locname']}")
        current_open = find_open_incident(connection, location["locno"])
        if current_open:
            print(f"  Currently open: {current_open['incno']} (opened {current_open['openedat']:%Y-%m-%d %H:%M})")
        else:
            print("  No incident is open at this location.")

        options = [("1", "Search and view incidents")]
        if _can_manage(current_user):
            options.append(("2", "Open a new incident"))
        options.append(("0", "Back"))

        choice = choose_menu_option(options)
        if choice == "1":
            run_action(_search_and_view, connection, location, current_user)
        elif choice == "2":
            run_action(_open_incident, connection, location, current_user)
        else:
            return


# --------------------------------------------------------------------------
# Search and detail view
# --------------------------------------------------------------------------

def _search_and_view(connection, location, current_user=None):
    print("Search filters - press Enter to skip any of them.")
    incno = prompt_text("Incident reference (exact)", 8, required=False)
    status = prompt_choice("Incident state", load_incident_states(connection), allow_all=True)
    opened_from, opened_to = prompt_date_range("Opened on or after", "Opened on or before")
    openedby = prompt_text("Opening staff account reference", 8, required=False)
    filters = {
        "incno": incno,
        "status": status,
        "opened_from": opened_from,
        "opened_to": opened_to,
        "openedby": openedby,
    }
    incidents = search_incidents(connection, location["locno"], **filters)
    if not incidents:
        print("  No incidents at this location match these filters.")
        return

    print(f"\n{len(incidents)} incident(s), newest opening first:")
    chosen = select_row(incidents, INCIDENT_LIST_COLUMNS, "incident")
    if chosen:
        _run_incident_detail(connection, chosen["incno"], current_user)


def _run_incident_detail(connection, incno, current_user=None):
    while True:
        incident = get_incident(connection, incno)
        if incident is None:
            print(f"  Incident {incno} no longer exists.")
            return
        _show_incident(connection, incident)

        is_open = incident["status"] == IncidentStatus.OPEN
        options = []
        if _can_manage(current_user):
            options.append(("1", "Correct incident details"))
            if is_open:
                options.append(("2", "Close this incident"))
                options.append(("3", "Delete this incident"))
        options.append(("0", "Back"))

        choice = choose_menu_option(options)
        if choice == "1":
            run_action(_correct_incident, connection, incident, current_user)
        elif choice == "2":
            run_action(_close_incident, connection, incident, current_user)
        elif choice == "3":
            run_action(_delete_incident, connection, incident, current_user)
            if get_incident(connection, incno) is None:
                return
        else:
            return


def _show_incident(connection, incident):
    print_header(f"Incident {incident['incno']}")
    states = load_incident_states(connection)
    print_fields([
        ("Reference", incident["incno"]),
        ("Location", f"{incident['locno']} - {incident['locname']} ({incident['loctype']})"),
        ("State", f"{incident['status']} - {states[incident['status']]}"),
        ("Opened at", incident["openedat"]),
        ("Opened by", f"{incident['openedby']} - {incident['openername']}"),
        ("Closed at", incident["closedat"] if incident["closedat"] else "(still open)"),
        ("Summary", incident["summary"]),
        ("Revision", incident["revno"]),
    ])

    reports = list_linked_reports(connection, incident["incno"])
    print("\nLinked citizen reports (blank depth = unknown):")
    if reports:
        print_table(reports, [
            ("Report", "reportno"),
            ("Account", "acctno"),
            ("Observed", "obsat"),
            ("Sent", "sentat"),
            ("Depth cm", "depthcm"),
            ("Spot", "spotdesc"),
        ])
    else:
        print("  No citizen reports are linked to this incident.")

    observations = list_observations(connection, incident["incno"])
    print("\nMonitoring observations (blank depth = unknown):")
    if observations:
        print_table(observations, [
            ("Seq", "monseq"),
            ("Observed", "obsat"),
            ("Saved", "savedat"),
            ("Staff", "staffno"),
            ("Trend", "trend"),
            ("Depth cm", "depthcm"),
            ("Road check", lambda row: row["roadcheck"] or "none"),
        ])
    else:
        print("  No monitoring observations are recorded for this incident.")
    print()


# --------------------------------------------------------------------------
# Actions
# --------------------------------------------------------------------------

def _open_incident(connection, location, current_user=None):
    _check_staff_access(connection, current_user, "open incidents")
    locno = location["locno"]
    print_header(f"Open a New Incident at {locno}")

    already_open = find_open_incident(connection, locno)
    if already_open:
        print(f"  ! {locno} already has an open incident ({already_open['incno']}). "
              "Close it before opening a new one.")
        return

    staff = list_eligible_staff(connection)
    if not staff:
        print("  ! There are no active Staff or Both accounts, so no incident can be opened.")
        return

    print("Type /c at any prompt to cancel.\nWho is opening this incident?")
    opener = select_row(staff, [
        ("Account", "acctno"),
        ("Username", "username"),
        ("Full name", "fullname"),
        ("Role", "role"),
        ("Registered", "regat"),
    ], "staff account")
    if opener is None:
        raise InputCancelled

    openedat = prompt_datetime("Opening time", default="now")
    summary = prompt_text("Occurrence summary", 255)

    if not confirm(f"Open a new incident at {locno}, opened by {opener['acctno']}?"):
        raise InputCancelled

    _check_staff_access(connection, current_user, "open incidents")
    incno = open_incident(connection, locno, opener["acctno"], openedat, summary)
    print(f"  Incident {incno} opened at {locno}.")


def _correct_incident(connection, incident, current_user=None):
    _check_staff_access(connection, current_user, "correct incidents")
    print_header(f"Correct Incident {incident['incno']}")
    print("Press Enter to keep a current value. Type /c to cancel.")
    print("Only the summary and times can be changed.")

    summary = prompt_text("Occurrence summary", 255, default=incident["summary"])
    openedat = prompt_datetime("Opening time", default=incident["openedat"])
    closedat = None
    if incident["status"] == IncidentStatus.CLOSED:
        closedat = prompt_datetime("Closure time", default=incident["closedat"])

    if not confirm(f"Save corrections to {incident['incno']}?"):
        raise InputCancelled

    _check_staff_access(connection, current_user, "correct incidents")
    correct_incident(connection, incident["incno"], incident["revno"], summary, openedat, closedat)
    print(f"  Incident {incident['incno']} updated.")


def _close_incident(connection, incident, current_user=None):
    _check_staff_access(connection, current_user, "close incidents")
    print_header(f"Close Incident {incident['incno']}")
    print("A closed incident cannot be reopened; new flooding here will need a new incident.")
    print("Type /c to cancel.")

    closedat = prompt_datetime("Closure time", default="now")
    if not confirm(f"Close {incident['incno']} at {closedat:%Y-%m-%d %H:%M}?"):
        raise InputCancelled

    _check_staff_access(connection, current_user, "close incidents")
    close_incident(connection, incident["incno"], incident["revno"], closedat)
    print(f"  Incident {incident['incno']} closed.")


def _delete_incident(connection, incident, current_user=None):
    _check_staff_access(connection, current_user, "delete incidents")
    print("  Only delete an incident that was opened by mistake.")
    if not confirm(f"Permanently delete incident {incident['incno']}?"):
        raise InputCancelled

    _check_staff_access(connection, current_user, "delete incidents")
    delete_incident(connection, incident["incno"], incident["revno"])
    print(f"  Incident {incident['incno']} deleted.")
