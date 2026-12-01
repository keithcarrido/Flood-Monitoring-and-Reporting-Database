from database import day_after, fetch_all, fetch_one, like_pattern
from modules.display import format_value, print_fields, print_header
from modules.enum import load_trends
from modules.prompts import (
    choose_menu_option,
    prompt_choice,
    prompt_date,
    prompt_int,
    prompt_text,
    run_action,
    select_row,
)
from modules.validate import RuleViolation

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


# ==========================================================================
# screens
# ==========================================================================

def run_monitor_menu(connection, current_user):
    while True:
        print_header("Monitoring Observations")
        choice = choose_menu_option([("1", "Search and view observations"), ("0", "Back")])
        if choice == "1":
            run_action(_search_and_view, connection)
        else:
            return


def _search_and_view(connection):
    print_header("Find Observations")
    print("Search filters - press Enter to skip any of them. Type /c to cancel.")
    incno = prompt_text("Incident reference (exact)", 8, required=False)
    monseq = prompt_int("Sequence", minimum=1, required=False)
    location = prompt_text("Location reference, point name or landmark", 180, required=False)
    staffno = prompt_text("Staff account reference (exact)", 8, required=False)
    trend = prompt_choice("Trend", load_trends(connection), allow_all=True)
    observed_from = prompt_date("Observed on or after", required=False)
    observed_to = prompt_date("Observed on or before", required=False)
    if observed_from and observed_to and observed_from > observed_to:
        raise RuleViolation("The start date must be no later than the end date.")

    rows = search_monitors(connection, incno, monseq, location, staffno, trend, observed_from, observed_to)
    if not rows:
        print("  No observations match these filters. This does not mean the point was flood-free.")
        return
    print(f"\n{len(rows)} observation(s), newest first (blank depth = unknown, 0.00 = recorded zero):")
    chosen = select_row(rows, LIST_COLUMNS, "observation")
    if chosen:
        _show(connection, get_monitor(connection, chosen["incno"], chosen["monseq"]))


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
    elif obs["loctype"] == "Road":
        fields.append(("Road assessment", "(none attached)"))
    else:
        fields.append(("Road assessment", "(not applicable - Residential point)"))
    print_fields(fields)
