from datetime import date

from database import day_after, fetch_all, fetch_one
from modules.auth import require_staff
from modules.display import format_value, print_header, print_table
from modules.enum import INCIDENT_STATES, LOCATION_TYPES
from modules.prompts import prompt_choice, prompt_date, prompt_int, prompt_text
from modules.validate import RuleViolation, validate_int_range

REPORT_TITLE = "Report 2: Incident Openings by Location"
RESPONSIBLE_MEMBER = "Member 2"
DEFAULT_START = date(2025, 1, 1)
DEFAULT_END = date(2025, 12, 31)


# ==========================================================================
# DATABASE: queries and save rules
# ==========================================================================

def incident_openings_by_location(connection, start_date, end_date,
                                  locno=None, loctype=None, status=None, minimum=0):
    if not isinstance(start_date, date) or not isinstance(end_date, date):
        raise RuleViolation("Start and end dates are required.")
    if start_date > end_date:
        raise RuleViolation("The start date must be no later than the end date.")
    validate_int_range(minimum, "Minimum opening count", minimum=0)
    if loctype is not None and loctype not in LOCATION_TYPES:
        raise RuleViolation("Physical type must be 'Road' or 'Residential'.")
    if status is not None and status not in INCIDENT_STATES:
        raise RuleViolation("Incident state must be 'Open' or 'Closed'.")

    # Incident filters sit in the LEFT JOIN (not the WHERE), so locations with no
    # qualifying openings stay in the result with zero counts.
    query = """
        SELECT l.locno, l.locname, l.loctype,
               COUNT(i.incno) AS openings,
               COUNT(DISTINCT i.openedby) AS openers,
               MIN(i.openedat) AS earliest,
               MAX(i.openedat) AS latest
        FROM location l
        LEFT JOIN incident i
               ON i.locno = l.locno
              AND i.openedat >= %(start)s
              AND i.openedat < %(end_before)s
              AND (%(status)s IS NULL OR i.status = %(status)s)
        WHERE (%(locno)s IS NULL OR l.locno = %(locno)s)
          AND (%(loctype)s IS NULL OR l.loctype = %(loctype)s)
        GROUP BY l.locno, l.locname, l.loctype
        HAVING COUNT(i.incno) >= %(minimum)s
        ORDER BY openings DESC, l.locno
    """
    return fetch_all(connection, query, {
        "start": start_date,
        "end_before": day_after(end_date),
        "status": status,
        "locno": locno,
        "loctype": loctype,
        "minimum": minimum,
    })


def _find_location_code(connection, locno):
    row = fetch_one(connection, "SELECT locno FROM location WHERE locno = %s", (locno,))
    return row["locno"] if row else None


def _list_location_codes(connection):
    rows = fetch_all(connection, "SELECT locno, locname, loctype FROM location ORDER BY locno")
    return rows


# ==========================================================================
# SCREENS: command-line menus
# ==========================================================================

def _prompt_period():
    while True:
        start = prompt_date("Start date (inclusive)", default=DEFAULT_START)
        end = prompt_date("End date (inclusive)", default=DEFAULT_END)
        if start <= end:
            return start, end
        print("  The start date must be no later than the end date.")


def _prompt_location_filter(connection):
    locations = _list_location_codes(connection)
    if locations:
        codes = ""
        for i in range(len(locations)):
            if i > 0:
                codes += ", "
            codes += locations[i]["locno"]
        print(f"Existing location references: {codes}")
    while True:
        locno = prompt_text("Location reference (blank = all locations)", 8, required=False)
        if locno is None:
            return None
        saved_code = _find_location_code(connection, locno)
        if saved_code is not None:
            return saved_code
        print(f"  No location has reference {locno}. Enter an existing reference or leave it blank.")


def run_incident_openings_report(connection, current_user=None):
    if current_user is not None:
        require_staff(connection, current_user, "run Report 2: Incident Openings by Location")
    print_header(REPORT_TITLE)
    print("Type /c at any prompt to cancel. Leave a filter blank to include everything.")

    start, end = _prompt_period()
    locno = _prompt_location_filter(connection)
    loctype = prompt_choice("Physical type", LOCATION_TYPES, allow_all=True)
    status = prompt_choice("Current incident state", INCIDENT_STATES, allow_all=True)
    minimum = prompt_int("Minimum opening count", minimum=0, default=0)

    rows = incident_openings_by_location(connection, start, end, locno, loctype, status, minimum)

    print_header(REPORT_TITLE)
    print(f"  Responsible member : {RESPONSIBLE_MEMBER}")
    print(f"  Period (inclusive) : {format_value(start)} to {format_value(end)}")
    print("  Date basis         : incident opening time")
    print(f"  Location           : {locno or 'All'}")
    print(f"  Physical type      : {loctype or 'All'}")
    print(f"  Incident state     : {status or 'All'} (current saved state)")
    print(f"  Minimum openings   : {minimum}")
    print()

    if not rows:
        print("  No locations meet these selections.")
        return

    print_table(rows, [
        ("Ref", "locno"),
        ("Point name", "locname"),
        ("Type", "loctype"),
        ("Openings", "openings"),
        ("Distinct openers", "openers"),
        ("Earliest opening", "earliest"),
        ("Latest opening", "latest"),
    ])
    print(f"\n  {len(rows)} location(s). Zero openings means no qualifying incident was opened in the period;")
    print("  it does not prove the point was flood-free or that no incident was opened earlier.")
