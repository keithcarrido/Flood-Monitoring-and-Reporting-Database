from datetime import date, datetime

from database import day_after, fetch_all, fetch_one, like_pattern, transaction
from modules.auth import ACTIVE, STAFF_ROLES, require_staff
from modules.display import format_value, print_fields, print_header, print_table
from modules.enum import (
    IncidentStatus,
    LocType,
    PASSABILITY_DISCLAIMER,
    load_location_types,
    load_trends,
)
from modules.locations.incident import list_eligible_staff
from modules.prompts import (
    CANCEL_WORD,
    InputCancelled,
    choose_menu_option,
    confirm,
    prompt_choice,
    prompt_date,
    prompt_date_range,
    prompt_datetime,
    prompt_int,
    prompt_text,
    run_action,
    select_row,
)
from modules.reports.report import parse_depth
from modules.validate import (
    RuleViolation,
    StaleRecordError,
    validate_int_range,
    validate_required_text,
)

NOTES_MAX = 65535  # text column

REPORT_TITLE = "Report 4: Monitoring Observations by Location"
DEFAULT_START = date(2025, 1, 1)
DEFAULT_END = date(2025, 12, 31)

REPORT_COLUMNS = [
    ("Point ref", "locno"),
    ("Point name", "locname"),
    ("Observations", "observations"),
    ("Incidents", "incidents"),
    ("Staff", "staff"),
    ("Known depths", "known_depths"),
    ("Avg depth cm", "avg_depth"),
    ("Max depth cm", "max_depth"),
]

# shared select, callers add where/order by
MONITOR_QUERY = """
    SELECT m.incno, m.monseq, m.obsat, m.savedat, m.staffno, a.fullname AS staffname,
           m.trend, m.depthcm, m.notes, m.revno,
           i.locno, l.locname, l.loctype, i.status, i.openedat, i.closedat,
           r.passable, r.`restrict` AS restrict_text, r.notes AS road_notes,
           (r.incno IS NOT NULL) AS has_assessment
    FROM monitor m
    JOIN incident i ON i.incno = m.incno
    JOIN location l ON l.locno = i.locno
    JOIN account a ON a.acctno = m.staffno
    LEFT JOIN roadcheck r ON r.incno = m.incno AND r.monseq = m.monseq
"""

# (heading, key); point, staff, road_check are built in add_display_fields
LIST_COLUMNS = [
    ("Incident", "incno"),
    ("Seq", "monseq"),
    ("Point", "point"),
    ("Observed", "obsat"),
    ("Saved", "savedat"),
    ("Staff", "staff"),
    ("Trend", "trend"),
    ("Depth cm", "depthcm"),
    ("Road check", "road_check"),
]


# ==========================================================================
# database: queries
# ==========================================================================

def search_monitors(connection, incno=None, monseq=None, location=None, staffno=None,
                    trend=None, observed_from=None, observed_to=None):
    query = MONITOR_QUERY + """
        WHERE (%(incno)s IS NULL OR m.incno = %(incno)s)
          AND (%(monseq)s IS NULL OR m.monseq = %(monseq)s)
          AND (%(location)s IS NULL OR i.locno = %(location_exact)s
               OR l.locname LIKE %(location)s OR l.landmark LIKE %(location)s)
          AND (%(staffno)s IS NULL OR m.staffno = %(staffno)s)
          AND (%(trend)s IS NULL OR m.trend = %(trend)s)
          AND (%(observed_from)s IS NULL OR m.obsat >= %(observed_from)s)
          AND (%(observed_before)s IS NULL OR m.obsat < %(observed_before)s)
        ORDER BY m.obsat DESC, m.incno, m.monseq
    """
    params = {
        "incno": incno,
        "monseq": monseq,
        "location": like_pattern(location),
        "location_exact": location,
        "staffno": staffno,
        "trend": trend,
        "observed_from": observed_from,
        "observed_before": day_after(observed_to),  # end date is inclusive
    }
    rows = fetch_all(connection, query, params)
    add_display_fields(rows)
    return rows


# build the display text for the table
def add_display_fields(rows):
    for row in rows:
        row["point"] = row["locno"] + " " + row["locname"]
        row["staff"] = row["staffno"] + " " + row["staffname"]
        if row["has_assessment"]:
            row["road_check"] = "Yes"
        else:
            row["road_check"] = "No"


def get_monitor(connection, incno, monseq):
    return fetch_one(connection, MONITOR_QUERY + "WHERE m.incno = %s AND m.monseq = %s", (incno, monseq))


def list_open_incidents(connection):
    query = """
        SELECT i.incno, i.locno, l.locname, i.openedat, i.status, i.summary
        FROM incident i
        JOIN location l ON l.locno = i.locno
        WHERE i.status = 'Open'
        ORDER BY i.openedat DESC, i.incno
    """
    return fetch_all(connection, query)


# suggestion only, recomputed on save
def propose_sequence(connection, incno):
    query = "SELECT COALESCE(MAX(monseq), 0) + 1 AS next_seq FROM monitor WHERE incno = %s"
    return fetch_one(connection, query, (incno,))["next_seq"]


# ==========================================================================
# database: checks and saving
# ==========================================================================

def check_values(obsat, savedat, depthcm, notes):
    if not isinstance(obsat, datetime) or not isinstance(savedat, datetime):
        raise RuleViolation("Observation time and saving time must be valid timestamps.")
    now = datetime.now()
    if obsat > now or savedat > now:
        raise RuleViolation("Actual times cannot be in the future.")
    if savedat < obsat:
        raise RuleViolation("Saving time cannot be earlier than the observation time.")
    if depthcm is not None:
        if isinstance(depthcm, bool):
            raise RuleViolation("Depth must be a number of centimetres.")
        depthcm = parse_depth(depthcm)
    cleaned_notes = validate_required_text(notes, "Notes", NOTES_MAX)
    if len(cleaned_notes.encode("utf-8")) > NOTES_MAX:
        raise RuleViolation(f"Notes must be at most {NOTES_MAX} bytes.")
    return depthcm, cleaned_notes


def check_trend(cursor, trend):
    cursor.execute("SELECT trend FROM trendtype WHERE trend = %s", (trend,))
    if cursor.fetchone() is None:
        cursor.execute("SELECT trend FROM trendtype ORDER BY trend")
        allowed = ""
        for row in cursor.fetchall():
            if allowed:
                allowed += ", "
            allowed += row["trend"]
        raise RuleViolation(f"Trend must be one of: {allowed}.")


# recheck, account may have changed since the list was shown
def check_staff(cursor, staffno, obsat):
    cursor.execute("SELECT role, active, regat FROM account WHERE acctno = %s FOR SHARE", (staffno,))
    account = cursor.fetchone()
    if account is None:
        raise RuleViolation(f"Account {staffno} does not exist.")
    if account["active"] != ACTIVE:
        raise RuleViolation(f"Account {staffno} is inactive and cannot record observations.")
    if account["role"] not in STAFF_ROLES:
        raise RuleViolation(f"Account {staffno} is a {account['role']} account. Only Staff or Both can record observations.")
    if account["regat"] > obsat:
        raise RuleViolation(f"Account {staffno} was registered after the observation time.")


# obsat must be within the incident's open/close window
def check_in_incident_window(incident, obsat):
    if obsat < incident["openedat"]:
        raise RuleViolation(f"Observation time cannot be before the incident opened ({incident['openedat']:%Y-%m-%d %H:%M}).")
    if incident["closedat"] is not None and obsat > incident["closedat"]:
        raise RuleViolation(f"Observation time cannot be after the incident closed ({incident['closedat']:%Y-%m-%d %H:%M}).")


def create_monitor(connection, incno, staffno, obsat, savedat, trend, depthcm, notes):
    depthcm, notes = check_values(obsat, savedat, depthcm, notes)
    with transaction(connection) as cursor:
        # row lock makes concurrent saves take turns (no duplicate seq)
        cursor.execute("SELECT status, openedat, closedat FROM incident WHERE incno = %s FOR UPDATE", (incno,))
        incident = cursor.fetchone()
        if incident is None:
            raise RuleViolation(f"Incident {incno} no longer exists.")
        if incident["status"] != IncidentStatus.OPEN:
            raise RuleViolation(f"Incident {incno} is closed. A closed incident cannot get new observations.")
        check_in_incident_window(incident, obsat)

        check_staff(cursor, staffno, obsat)
        check_trend(cursor, trend)

        cursor.execute("SELECT COALESCE(MAX(monseq), 0) + 1 AS next_seq FROM monitor WHERE incno = %s", (incno,))
        monseq = cursor.fetchone()["next_seq"]
        if monseq > 65535:  # smallint unsigned max
            raise RuleViolation(f"Incident {incno} has run out of sequence numbers.")

        query = """
            INSERT INTO monitor (incno, monseq, obsat, savedat, staffno, trend, depthcm, notes, revno)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 1)
        """
        cursor.execute(query, (incno, monseq, obsat, savedat, staffno, trend, depthcm, notes))
        return monseq


# lock incident then monitor (same order as create), reject stale revno
def lock_monitor(cursor, incno, monseq, loaded_revno):
    cursor.execute("SELECT status, openedat, closedat FROM incident WHERE incno = %s FOR UPDATE", (incno,))
    incident = cursor.fetchone()
    cursor.execute("SELECT staffno, revno FROM monitor WHERE incno = %s AND monseq = %s FOR UPDATE", (incno, monseq))
    current = cursor.fetchone()
    if incident is None or current is None:
        raise RuleViolation(f"Observation {incno}/{monseq} no longer exists.")
    if current["revno"] != loaded_revno:
        raise StaleRecordError(f"Observation {incno}/{monseq}")
    return incident, current


# incident, seq and staff are not editable here
def update_monitor(connection, incno, monseq, loaded_revno, obsat, savedat, trend, depthcm, notes):
    depthcm, notes = check_values(obsat, savedat, depthcm, notes)
    with transaction(connection) as cursor:
        incident, current = lock_monitor(cursor, incno, monseq, loaded_revno)
        check_in_incident_window(incident, obsat)
        check_trend(cursor, trend)

        cursor.execute("SELECT regat FROM account WHERE acctno = %s FOR SHARE", (current["staffno"],))
        if cursor.fetchone()["regat"] > obsat:
            raise RuleViolation("Observation time cannot be before the responsible staff member registered.")

        query = """
            UPDATE monitor
            SET obsat = %s, savedat = %s, trend = %s, depthcm = %s, notes = %s, revno = revno + 1
            WHERE incno = %s AND monseq = %s AND revno = %s
        """
        cursor.execute(query, (obsat, savedat, trend, depthcm, notes, incno, monseq, loaded_revno))


# road assessments belong to the Locations module and must be resolved there first
def delete_monitor(connection, incno, monseq, loaded_revno):
    with transaction(connection) as cursor:
        lock_monitor(cursor, incno, monseq, loaded_revno)
        cursor.execute("SELECT incno FROM roadcheck WHERE incno = %s AND monseq = %s FOR UPDATE", (incno, monseq))
        if cursor.fetchone():
            raise RuleViolation(f"Observation {incno}/{monseq} has a road assessment. Resolve it first in Locations > Road Assessments.")
        cursor.execute("DELETE FROM monitor WHERE incno = %s AND monseq = %s", (incno, monseq))


# one row per location, grouped by actual observation time (not saved time)
# only locations with at least one qualifying observation can appear
def observation_summary(connection, start, end, locno=None, staffno=None, loctype=None, min_count=0):
    if start is None or end is None or start > end:
        raise RuleViolation("Start and end dates are required, and the start must be no later than the end.")
    min_count = validate_int_range(min_count, "Minimum observation count", minimum=0)

    query = """
        SELECT l.locno, l.locname,
               COUNT(*) AS observations,
               COUNT(DISTINCT m.incno) AS incidents,
               COUNT(DISTINCT m.staffno) AS staff,
               COUNT(m.depthcm) AS known_depths,
               AVG(m.depthcm) AS avg_depth,
               MAX(m.depthcm) AS max_depth
        FROM monitor m
        JOIN incident i ON i.incno = m.incno
        JOIN location l ON l.locno = i.locno
        WHERE m.obsat >= %(start)s AND m.obsat < %(end_before)s
          AND (%(locno)s IS NULL OR l.locno = %(locno)s)
          AND (%(staffno)s IS NULL OR m.staffno = %(staffno)s)
          AND (%(loctype)s IS NULL OR l.loctype = %(loctype)s)
        GROUP BY l.locno, l.locname
        HAVING COUNT(*) >= %(min_count)s
        ORDER BY observations DESC, l.locno
    """
    params = {
        "start": start,
        "end_before": day_after(end),
        "locno": locno,
        "staffno": staffno,
        "loctype": loctype,
        "min_count": min_count,
    }
    return fetch_all(connection, query, params)


# ==========================================================================
# screens
# ==========================================================================

def run_monitor_menu(connection, current_user):
    while True:
        print_header("Monitoring Observations")
        choice = choose_menu_option([
            ("1", "Search and view observations"),
            ("2", "Record a new observation"),
            ("3", "Monitoring Observations by Location (Report 4)"),
            ("0", "Back"),
        ])
        if choice == "1":
            run_action(_search_and_view, connection, current_user)
        elif choice == "2":
            run_action(_create, connection, current_user)
        elif choice == "3":
            run_action(run_observation_report, connection, current_user)
        else:
            return


# editing: enter keeps, '-' sets unknown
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


def _create(connection, current_user):
    require_staff(connection, current_user, "record monitoring observations")
    print_header("Record a Monitoring Observation")

    incidents = list_open_incidents(connection)
    if not incidents:
        print("  No open incidents exist. Ask staff to open one in Locations > Incidents first.")
        return
    print("Type /c at any prompt to cancel. Nothing is saved until the end.")
    print("Open incidents:")
    incident_columns = [
        ("Incident", "incno"),
        ("Point", "locno"),
        ("Point name", "locname"),
        ("Opened", "openedat"),
        ("Status", "status"),
        ("Summary", "summary"),
    ]
    incident = select_row(incidents, incident_columns, "incident")
    if incident is None:
        return

    staff_list = list_eligible_staff(connection)
    if not staff_list:
        print("  No eligible active Staff or Both account exists.")
        return
    print("\nEligible staff:")
    staff_columns = [("Account", "acctno"), ("Username", "username"), ("Full name", "fullname"), ("Role", "role")]
    staff = select_row(staff_list, staff_columns, "staff member")
    if staff is None:
        return

    print(f"\nThe next sequence number will be {propose_sequence(connection, incident['incno'])}.")
    print("It is worked out again when you save, in case someone else saves first.")
    obsat = prompt_datetime("Observed at", default="now")
    savedat = prompt_datetime("Saved at", default="now")
    trend = prompt_choice("Trend", load_trends(connection))
    depthcm = _prompt_depth()
    notes = prompt_text("Notes (conditions observed)", NOTES_MAX)

    if not confirm(f"Save this observation for incident {incident['incno']}?"):
        raise InputCancelled

    # recheck access right before saving
    require_staff(connection, current_user, "record monitoring observations")
    monseq = create_monitor(connection, incident["incno"], staff["acctno"], obsat, savedat, trend, depthcm, notes)
    print(f"  Observation {incident['incno']}/{monseq} saved.")


def _search_and_view(connection, current_user):
    require_staff(connection, current_user, "view monitoring observations")
    print_header("Find Observations")
    print("Search filters - press Enter to skip any of them. Type /c to cancel.")
    incno = prompt_text("Incident reference (exact)", 8, required=False)
    monseq = prompt_int("Sequence", minimum=1, required=False)
    location = prompt_text("Location reference, point name or landmark", 180, required=False)
    staffno = prompt_text("Staff account reference (exact)", 8, required=False)
    trend = prompt_choice("Trend", load_trends(connection), allow_all=True)
    observed_from, observed_to = prompt_date_range("Observed on or after", "Observed on or before")

    rows = search_monitors(connection, incno, monseq, location, staffno, trend, observed_from, observed_to)
    if not rows:
        print("  No observations match these filters. This does not mean the point was flood-free.")
        return
    print(f"\n{len(rows)} observation(s), newest first (blank depth = unknown, 0.00 = recorded zero):")
    chosen = select_row(rows, LIST_COLUMNS, "observation")
    if chosen:
        _run_detail(connection, current_user, chosen["incno"], chosen["monseq"])


# reload each loop so the new values show after a correction
def _run_detail(connection, current_user, incno, monseq):
    while True:
        require_staff(connection, current_user, "view monitoring observations")
        obs = get_monitor(connection, incno, monseq)
        if obs is None:
            print(f"  Observation {incno}/{monseq} no longer exists.")
            return
        _show(connection, obs)

        choice = choose_menu_option([
            ("1", "Correct this observation"),
            ("2", "Delete this observation (entered by mistake only)"),
            ("0", "Back"),
        ])
        if choice == "1":
            run_action(_correct, connection, current_user, obs)
        elif choice == "2":
            run_action(_delete, connection, current_user, obs)
            # if it is gone, there is nothing left to show
            if get_monitor(connection, incno, monseq) is None:
                return
        else:
            return


def _delete(connection, current_user, obs):
    require_staff(connection, current_user, "delete monitoring observations")
    pair = f"{obs['incno']}/{obs['monseq']}"
    if obs["has_assessment"]:
        print(f"  Observation {pair} has a road assessment. Resolve it first in Locations > Road Assessments.")
        return

    print("  Only delete an observation that was entered by mistake. This cannot be undone.")
    if not confirm(f"Permanently delete observation {pair}?"):
        raise InputCancelled

    require_staff(connection, current_user, "delete monitoring observations")
    delete_monitor(connection, obs["incno"], obs["monseq"], obs["revno"])
    print(f"  Observation {pair} deleted.")


def _correct(connection, current_user, obs):
    require_staff(connection, current_user, "correct monitoring observations")
    print_header(f"Correct Observation {obs['incno']}/{obs['monseq']}")
    print("Press Enter to keep a value. Type /c to cancel.")
    print("The incident, sequence and responsible staff cannot be changed here.")

    obsat = prompt_datetime("Observed at", default=obs["obsat"])
    savedat = prompt_datetime("Saved at", default=obs["savedat"])
    trend = prompt_choice("Trend", load_trends(connection), default=obs["trend"])
    depthcm = _prompt_depth(obs["depthcm"], editing=True)
    notes = prompt_text("Notes", NOTES_MAX, default=obs["notes"])

    if not confirm("Save these corrections?"):
        raise InputCancelled

    require_staff(connection, current_user, "correct monitoring observations")
    update_monitor(connection, obs["incno"], obs["monseq"], obs["revno"], obsat, savedat, trend, depthcm, notes)
    print("  Observation updated.")


def _show(connection, obs):
    if obs is None:
        print("  That observation no longer exists.")
        return
    trends = load_trends(connection)
    # blank = unknown, not 0
    if obs["depthcm"] is None:
        depth = "(unknown - not supplied)"
    else:
        depth = format_value(obs["depthcm"]) + " cm"
    print_header(f"Observation {obs['incno']} / sequence {obs['monseq']}")
    fields = [
        ("Incident", f"{obs['incno']} - {obs['status']}, opened {format_value(obs['openedat'])}"),
        ("Incident closed", obs["closedat"]),
        ("Point", f"{obs['locno']} - {obs['locname']} ({obs['loctype']})"),
        ("Observed at", obs["obsat"]),
        ("Saved at", obs["savedat"]),
        ("Responsible staff", f"{obs['staffno']} - {obs['staffname']}"),
        ("Trend", f"{obs['trend']} - {trends[obs['trend']]}"),
        ("Depth", depth),
        ("Notes", obs["notes"]),
        ("Revision", obs["revno"]),
    ]
    if obs["has_assessment"]:
        fields.append(("Road assessment", f"{obs['passable']} (read-only here)"))
        fields.append(("  Restriction", obs["restrict_text"]))
        fields.append(("  Assessment notes", obs["road_notes"]))
    elif obs["loctype"] == LocType.ROAD:
        fields.append(("Road assessment", "(none attached)"))
    else:
        fields.append(("Road assessment", "(not applicable - Residential point)"))
    print_fields(fields)
    if obs["has_assessment"]:
        print(f"  Note: {PASSABILITY_DISCLAIMER}")


def run_observation_report(connection, current_user):
    require_staff(connection, current_user, "view Report 4")
    print_header(REPORT_TITLE)
    print("Type /c at any prompt to cancel. Leave a filter blank to include everything.")
    while True:
        start = prompt_date("Start date (inclusive)", default=DEFAULT_START)
        end = prompt_date("End date (inclusive)", default=DEFAULT_END)
        if start <= end:
            break
        print("  The start date must be no later than the end date.")
    locno = prompt_text("Location reference (blank = all)", 8, required=False)
    staffno = prompt_text("Staff reference (blank = all)", 8, required=False)
    loctype = prompt_choice("Physical type", load_location_types(connection), allow_all=True)
    minimum = prompt_int("Minimum observation count per location", minimum=0, default=0)

    require_staff(connection, current_user, "view Report 4")
    rows = observation_summary(connection, start, end, locno, staffno, loctype, minimum)

    if staffno:
        staff_label = f"{staffno} (only that person's observations)"
    else:
        staff_label = "All"

    print_header(REPORT_TITLE)
    print(f"  Period (inclusive)   : {format_value(start)} to {format_value(end)}")
    print("  Date basis           : actual observation time")
    print(f"  Location             : {locno or 'All'}")
    print(f"  Staff                : {staff_label}")
    print(f"  Physical type        : {loctype or 'All'}")
    print(f"  Minimum observations : {minimum}")
    print()

    if not rows:
        print("  No saved observations match. This is not proof that flooding never occurred.")
        return

    print_table(rows, REPORT_COLUMNS)
    print(f"\n  {len(rows)} location(s). Unknown depths are left out of the depth figures; a recorded 0 cm is included.")
    print("  A blank average or maximum means no depth was known for that location.")
