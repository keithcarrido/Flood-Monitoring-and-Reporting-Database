import re

from database import fetch_all, fetch_one, like_pattern, transaction
from modules.auth import is_staff, require_staff
from modules.display import print_fields, print_header, print_table
from modules.enum import load_location_types
from modules.locations.incident import run_incident_workspace, search_incidents
from modules.locations.report import run_incident_openings_report
from modules.locations.roadcheck import ASSESSMENT_LIST_COLUMNS, run_roadcheck_workspace, search_roadchecks
from modules.prompts import (
    InputCancelled,
    choose_menu_option,
    confirm,
    prompt_choice,
    prompt_int,
    prompt_text,
    run_action,
    select_row,
)
from modules.validate import RuleViolation, StaleRecordError, validate_int_range, validate_required_text

# The barangay name lives in barangay; Road and Residential details live in
# roadloc and resloc. LEFT JOIN keeps the inapplicable subtype columns as NULL.
LOCATION_QUERY = """
    SELECT l.locno, l.locname, l.brgycode, b.brgyname, l.landmark, l.loctype,
           rd.roadname, rd.lanes, rs.sitename, rs.hhest, l.revno
    FROM location l
    JOIN barangay b ON b.brgycode = l.brgycode
    LEFT JOIN roadloc rd ON rd.locno = l.locno
    LEFT JOIN resloc rs ON rs.locno = l.locno
"""

LOCATION_LIST_COLUMNS = [
    ("Ref", "locno"),
    ("Point name", "locname"),
    ("Barangay", lambda row: f"{row['brgycode']} {row['brgyname']}"),
    ("Landmark", "landmark"),
    ("Type", "loctype"),
]

MAX_LANES = 65535          # SMALLINT UNSIGNED
MAX_HOUSEHOLDS = 4294967295  # INT UNSIGNED


# ==========================================================================
# DATABASE: queries and save rules
# ==========================================================================

# --------------------------------------------------------------------------
# Reading
# --------------------------------------------------------------------------

def search_locations(connection, locno=None, name=None, barangay=None, landmark=None, loctype=None):
    query = LOCATION_QUERY + """
        WHERE (%(locno)s IS NULL OR l.locno = %(locno)s)
          AND (%(name)s IS NULL OR l.locname LIKE %(name)s)
          AND (%(barangay)s IS NULL OR l.brgycode = %(barangay)s OR b.brgyname LIKE %(barangay_like)s)
          AND (%(landmark)s IS NULL OR l.landmark LIKE %(landmark)s)
          AND (%(loctype)s IS NULL OR l.loctype = %(loctype)s)
        ORDER BY l.locname, l.locno
    """
    return fetch_all(connection, query, {
        "locno": locno,
        "name": like_pattern(name),
        "barangay": barangay,
        "barangay_like": like_pattern(barangay),
        "landmark": like_pattern(landmark),
        "loctype": loctype,
    })


def get_location(connection, locno):
    return fetch_one(connection, LOCATION_QUERY + "WHERE l.locno = %s", (locno,))


def list_barangays(connection):
    query = """
        SELECT b.brgycode, b.brgyname, b.revno, COUNT(l.locno) AS points
        FROM barangay b
        LEFT JOIN location l ON l.brgycode = b.brgycode
        GROUP BY b.brgycode, b.brgyname, b.revno
        ORDER BY b.brgycode
    """
    return fetch_all(connection, query)


def get_barangay(connection, brgycode):
    return fetch_one(connection, "SELECT brgycode, brgyname, revno FROM barangay WHERE brgycode = %s", (brgycode,))


def get_barangay_name(connection, brgycode):
    row = get_barangay(connection, brgycode)
    return row["brgyname"] if row else None


def count_dependents(connection, locno):
    reports = fetch_one(connection, "SELECT COUNT(*) AS total FROM report WHERE locno = %s", (locno,))
    incidents = fetch_one(connection, "SELECT COUNT(*) AS total FROM incident WHERE locno = %s", (locno,))
    return {"reports": reports["total"], "incidents": incidents["total"]}


def suggest_next_locno(connection):
    highest = 0
    for row in fetch_all(connection, "SELECT locno FROM location"):
        match = re.fullmatch(r"L(\d+)", row["locno"])
        if match:
            highest = max(highest, int(match.group(1)))
    return f"L{highest + 1:03d}"


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------

def validate_type_details(details):
    loctype = details.get("loctype")
    if loctype == "Road":
        validate_required_text(details.get("roadname"), "Road name", 100)
        lanes = details.get("lanes")
        if lanes is None or isinstance(lanes, bool) or not isinstance(lanes, int) or lanes < 1:
            raise RuleViolation("A Road point requires a positive whole-number lane count.")
        validate_int_range(lanes, "Lane count", minimum=1, maximum=MAX_LANES)
        if details.get("sitename") is not None or details.get("hhest") is not None:
            raise RuleViolation("Residential-only details must be blank for a Road point.")
    elif loctype == "Residential":
        validate_required_text(details.get("sitename"), "Cluster or sitio name", 100)
        hhest = details.get("hhest")
        if hhest is None or isinstance(hhest, bool) or not isinstance(hhest, int) or hhest < 0:
            raise RuleViolation("A Residential point requires a nonnegative household estimate.")
        validate_int_range(hhest, "Household estimate", minimum=0, maximum=MAX_HOUSEHOLDS)
        if details.get("roadname") is not None or details.get("lanes") is not None:
            raise RuleViolation("Road-only details must be blank for a Residential point.")
    else:
        raise RuleViolation("Physical type must be 'Road' or 'Residential'.")


def _validate_location_details(details, require_locno=False):
    cleaned = dict(details)
    if require_locno:
        cleaned["locno"] = validate_required_text(details.get("locno"), "Location reference", 8)
    cleaned["locname"] = validate_required_text(details.get("locname"), "Point name", 100)
    cleaned["brgycode"] = validate_required_text(details.get("brgycode"), "Barangay code", 8)
    # The name is only used when the code is new and a barangay row must be added.
    if details.get("brgyname") is not None:
        cleaned["brgyname"] = validate_required_text(details.get("brgyname"), "Barangay name", 80)
    else:
        cleaned["brgyname"] = None
    cleaned["landmark"] = validate_required_text(details.get("landmark"), "Landmark description", 180)
    validate_type_details(cleaned)
    if cleaned["loctype"] == "Road":
        cleaned["roadname"] = cleaned["roadname"].strip()
    else:
        cleaned["sitename"] = cleaned["sitename"].strip()
    return cleaned


# A registered code keeps its saved name; a new code is added with the typed name.
def _ensure_barangay(cursor, brgycode, brgyname):
    cursor.execute("SELECT brgyname FROM barangay WHERE brgycode = %s FOR UPDATE", (brgycode,))
    if cursor.fetchone():
        return
    if brgyname is None:
        raise RuleViolation(f"Barangay {brgycode} is not registered. Enter its name to add it.")
    cursor.execute("INSERT INTO barangay (brgycode, brgyname, revno) VALUES (%s, %s, 1)", (brgycode, brgyname))


def _check_location_type(cursor, loctype):
    cursor.execute("SELECT loctype FROM loctype WHERE loctype = %s", (loctype,))
    if cursor.fetchone() is None:
        raise RuleViolation(f"Physical type '{loctype}' is not a registered location type.")


# Clear both subtype rows, then add the one that matches the physical type.
def _save_type_details(cursor, locno, cleaned):
    cursor.execute("DELETE FROM roadloc WHERE locno = %s", (locno,))
    cursor.execute("DELETE FROM resloc WHERE locno = %s", (locno,))
    if cleaned["loctype"] == "Road":
        query = "INSERT INTO roadloc (locno, roadname, lanes) VALUES (%s, %s, %s)"
        cursor.execute(query, (locno, cleaned["roadname"], cleaned["lanes"]))
    else:
        query = "INSERT INTO resloc (locno, sitename, hhest) VALUES (%s, %s, %s)"
        cursor.execute(query, (locno, cleaned["sitename"], cleaned["hhest"]))


def _lock_location(cursor, locno):
    cursor.execute("SELECT locno, loctype, revno FROM location WHERE locno = %s FOR UPDATE", (locno,))
    location = cursor.fetchone()
    if location is None:
        raise RuleViolation(f"Location {locno} no longer exists.")
    return location


def _count_dependents_locked(cursor, locno):
    cursor.execute("SELECT COUNT(*) AS total FROM report WHERE locno = %s", (locno,))
    reports = cursor.fetchone()["total"]
    cursor.execute("SELECT COUNT(*) AS total FROM incident WHERE locno = %s", (locno,))
    incidents = cursor.fetchone()["total"]
    return reports, incidents


# --------------------------------------------------------------------------
# Saving
# --------------------------------------------------------------------------

def create_location(connection, details):
    cleaned = _validate_location_details(details, require_locno=True)
    with transaction(connection) as cursor:
        cursor.execute("SELECT locno FROM location WHERE locno = %s FOR UPDATE", (cleaned["locno"],))
        if cursor.fetchone():
            raise RuleViolation(f"Location reference {cleaned['locno']} already exists.")

        _ensure_barangay(cursor, cleaned["brgycode"], cleaned["brgyname"])
        _check_location_type(cursor, cleaned["loctype"])

        query = """
            INSERT INTO location (locno, locname, brgycode, landmark, loctype, revno)
            VALUES (%(locno)s, %(locname)s, %(brgycode)s, %(landmark)s, %(loctype)s, 1)
        """
        cursor.execute(query, cleaned)
        _save_type_details(cursor, cleaned["locno"], cleaned)


def update_location(connection, locno, loaded_revno, details):
    cleaned = _validate_location_details(details, require_locno=False)
    with transaction(connection) as cursor:
        current = _lock_location(cursor, locno)
        if current["revno"] != loaded_revno:
            raise StaleRecordError(f"Location {locno}")

        if cleaned["loctype"] != current["loctype"]:
            reports, incidents = _count_dependents_locked(cursor, locno)
            if reports or incidents:
                raise RuleViolation(
                    f"The physical type cannot change: {reports} report(s) and "
                    f"{incidents} incident(s) depend on {locno}."
                )

        _ensure_barangay(cursor, cleaned["brgycode"], cleaned["brgyname"])
        _check_location_type(cursor, cleaned["loctype"])

        query = """
            UPDATE location
            SET locname = %(locname)s, brgycode = %(brgycode)s,
                landmark = %(landmark)s, loctype = %(loctype)s,
                revno = revno + 1
            WHERE locno = %(locno)s AND revno = %(revno)s
        """
        params = dict(cleaned)
        params["locno"] = locno
        params["revno"] = loaded_revno
        cursor.execute(query, params)
        _save_type_details(cursor, locno, cleaned)


# One row holds the name, so a rename is a single update seen by every location.
def correct_barangay_name(connection, brgycode, expected_name, new_name, loaded_revno=None):
    brgycode = validate_required_text(brgycode, "Barangay code", 8)
    new_name = validate_required_text(new_name, "New barangay name", 80)
    if new_name == expected_name:
        raise RuleViolation("The new barangay name is the same as the current name.")
    with transaction(connection) as cursor:
        cursor.execute("SELECT brgyname, revno FROM barangay WHERE brgycode = %s FOR UPDATE", (brgycode,))
        barangay = cursor.fetchone()
        if barangay is None:
            raise RuleViolation(f"Barangay {brgycode} is not registered.")
        if loaded_revno is not None and barangay["revno"] != loaded_revno:
            raise StaleRecordError(f"Barangay {brgycode}")
        if barangay["brgyname"] != expected_name:
            raise StaleRecordError(f"Barangay {brgycode}")

        cursor.execute(
            "UPDATE barangay SET brgyname = %s, revno = revno + 1 WHERE brgycode = %s AND revno = %s",
            (new_name, brgycode, barangay["revno"]),
        )
        cursor.execute("SELECT COUNT(*) AS total FROM location WHERE brgycode = %s", (brgycode,))
        return cursor.fetchone()["total"]


def delete_location(connection, locno, loaded_revno):
    with transaction(connection) as cursor:
        current = _lock_location(cursor, locno)
        if current["revno"] != loaded_revno:
            raise StaleRecordError(f"Location {locno}")

        reports, incidents = _count_dependents_locked(cursor, locno)
        if reports or incidents:
            raise RuleViolation(
                f"{locno} cannot be deleted: {reports} report(s) and {incidents} incident(s) refer to it."
            )

        cursor.execute("DELETE FROM roadloc WHERE locno = %s", (locno,))
        cursor.execute("DELETE FROM resloc WHERE locno = %s", (locno,))
        cursor.execute("DELETE FROM location WHERE locno = %s", (locno,))


# ==========================================================================
# SCREENS: command-line menus
# ==========================================================================

# --------------------------------------------------------------------------
# Search and pick a location (also used by the main-menu shortcuts)
# --------------------------------------------------------------------------


def prompt_location_filters(connection):
    location_types = load_location_types(connection)
    print("Search filters - press Enter to skip any of them.")
    return {
        "locno": prompt_text("Location reference (exact)", 8, required=False),
        "name": prompt_text("Point name contains", 100, required=False),
        "barangay": prompt_text("Barangay code or name", 80, required=False),
        "landmark": prompt_text("Landmark contains", 180, required=False),
        "loctype": prompt_choice("Physical type", location_types, allow_all=True),
    }


def search_and_select_location(connection):
    print_header("Find a Location")
    filters = prompt_location_filters(connection)
    locations = search_locations(connection, **filters)
    if not locations:
        print("  No locations match these filters. Try fewer or different filters.")
        return None

    print(f"\n{len(locations)} location(s) found, ordered by point name then reference:")
    return select_row(locations, LOCATION_LIST_COLUMNS, "location")


# Management needs a signed-in Staff or Both account; no user means view only.
def _can_manage(current_user):
    return is_staff(current_user)


# Always rechecks the saved account; a missing user is refused, not let through.
def _check_staff_access(connection, current_user, action_label):
    require_staff(connection, current_user, action_label)


def run_location_menu(connection, current_user=None):
    while True:
        print_header("Location Management")
        if _can_manage(current_user):
            options = [
                ("1", "Search and view locations"),
                ("2", "Register a new location"),
                ("3", "Rename a barangay (applies to all its locations)"),
                ("4", "Incident openings by location (report)"),
                ("0", "Back"),
            ]
        else:
            options = [
                ("1", "Search and view locations"),
                ("0", "Back"),
            ]
        choice = choose_menu_option(options)
        if choice == "1":
            run_action(_search_and_open, connection, current_user)
        elif choice == "2":
            run_action(_register_location, connection, current_user)
        elif choice == "3":
            run_action(_correct_barangay_name, connection, current_user)
        elif choice == "4":
            run_action(run_incident_openings_report, connection, current_user)
        else:
            return


def _search_and_open(connection, current_user=None):
    location = search_and_select_location(connection)
    if location:
        run_location_workspace(connection, location["locno"], current_user)


# --------------------------------------------------------------------------
# Location workspace
# --------------------------------------------------------------------------

def run_location_workspace(connection, locno, current_user=None):
    while True:
        location = get_location(connection, locno)
        if location is None:
            print(f"  Location {locno} no longer exists.")
            return

        _show_location(connection, location)

        is_road = location["loctype"] == "Road"
        if _can_manage(current_user):
            options = [
                ("1", "Edit location details"),
                ("2", "Incidents at this location"),
                ("3", "Road assessments at this location" if is_road
                      else "Road assessments (not available: Residential point)"),
                ("4", "Delete this location"),
                ("0", "Back"),
            ]
        else:
            options = [
                ("2", "View incidents at this location"),
                ("3", "View road assessments at this location" if is_road
                      else "Road assessments (not available: Residential point)"),
                ("0", "Back"),
            ]
        choice = choose_menu_option(options)
        if choice == "1":
            run_action(_edit_location, connection, location, current_user)
        elif choice == "2":
            run_action(run_incident_workspace, connection, location, current_user)
        elif choice == "3":
            run_action(run_roadcheck_workspace, connection, location, current_user)
        elif choice == "4":
            run_action(_delete_location, connection, location, current_user)
            if get_location(connection, locno) is None:
                return
        else:
            return


def _show_location(connection, location):
    print_header(f"Location {location['locno']} - {location['locname']}")
    is_road = location["loctype"] == "Road"
    not_applicable = f"(not applicable to {location['loctype']} points)"
    location_types = load_location_types(connection)
    print_fields([
        ("Reference", location["locno"]),
        ("Point name", location["locname"]),
        ("Barangay", f"{location['brgycode']} - {location['brgyname']}"),
        ("Landmark", location["landmark"]),
        ("Physical type", f"{location['loctype']} - {location_types[location['loctype']]}"),
        ("Road name", location["roadname"] if is_road else not_applicable),
        ("Lanes", location["lanes"] if is_road else not_applicable),
        ("Site name", not_applicable if is_road else location["sitename"]),
        ("Household estimate", not_applicable if is_road else location["hhest"]),
        ("Revision", location["revno"]),
    ])

    incidents = search_incidents(connection, location["locno"])
    print("\nIncident history (newest opening first):")
    if incidents:
        print_table(incidents, [
            ("Incident", "incno"),
            ("Opened", "openedat"),
            ("Opened by", lambda row: f"{row['openedby']} {row['openername']}"),
            ("State", "status"),
            ("Closed", "closedat"),
        ])
    else:
        print("  No incidents have been opened at this location.")

    if is_road:
        assessments = search_roadchecks(connection, location["locno"])
        print("\nRoad assessments (newest observation first):")
        if assessments:
            print_table(assessments, ASSESSMENT_LIST_COLUMNS)
        else:
            print("  No road assessments are recorded for this location.")
    print()


# --------------------------------------------------------------------------
# Prompts for location details
# --------------------------------------------------------------------------

def _prompt_barangay(connection, current_code=None):
    barangays = list_barangays(connection)
    if barangays:
        print("Registered barangays:")
        print_table(barangays, [("Code", "brgycode"), ("Name", "brgyname"), ("Points", "points")])

    code = prompt_text("Barangay code", 8, default=current_code).upper()
    registered_name = get_barangay_name(connection, code)
    if registered_name:
        print(f"  Using the registered name for {code}: {registered_name}")
        # The name stays in the barangay table; only a new code needs one.
        return code, None

    print(f"  {code} is a new barangay code; it will be added to the barangay register.")
    return code, prompt_text("Barangay name", 80)


def _prompt_type_details(loctype, current=None):
    current = current if current and current["loctype"] == loctype else {}
    if loctype == "Road":
        return {
            "roadname": prompt_text("Road name", 100, default=current.get("roadname")),
            "lanes": prompt_int("Number of lanes", minimum=1, maximum=MAX_LANES, default=current.get("lanes")),
            "sitename": None,
            "hhest": None,
        }
    return {
        "roadname": None,
        "lanes": None,
        "sitename": prompt_text("Cluster or sitio name", 100, default=current.get("sitename")),
        "hhest": prompt_int("Household estimate (0 is a real estimate)", minimum=0,
                            maximum=MAX_HOUSEHOLDS, default=current.get("hhest")),
    }


# --------------------------------------------------------------------------
# Actions
# --------------------------------------------------------------------------

def _register_location(connection, current_user=None):
    _check_staff_access(connection, current_user, "register locations")
    print_header("Register a New Location")
    print("Type /c at any prompt to cancel.")

    suggested = suggest_next_locno(connection)
    locno = prompt_text("Location reference", 8, default=suggested).upper()
    if get_location(connection, locno):
        print(f"  ! {locno} already exists. Choose another reference.")
        return

    details = {"locno": locno, "locname": prompt_text("Point name", 100)}
    details["brgycode"], details["brgyname"] = _prompt_barangay(connection)
    details["landmark"] = prompt_text("Landmark description", 180)
    details["loctype"] = prompt_choice("Physical type", load_location_types(connection))
    details.update(_prompt_type_details(details["loctype"]))

    if not confirm(f"Save new location {locno}?"):
        raise InputCancelled

    _check_staff_access(connection, current_user, "register locations")
    create_location(connection, details)
    print(f"  Location {locno} saved.")


def _edit_location(connection, location, current_user=None):
    _check_staff_access(connection, current_user, "edit locations")
    locno = location["locno"]
    print_header(f"Edit Location {locno}")
    print("Press Enter to keep a current value. Type /c to cancel. The reference cannot change.")
    print("Changing the landmark does not change earlier citizen reports.")

    details = {"locname": prompt_text("Point name", 100, default=location["locname"])}
    details["brgycode"], details["brgyname"] = _prompt_barangay(connection, location["brgycode"])
    details["landmark"] = prompt_text("Landmark description", 180, default=location["landmark"])

    dependents = count_dependents(connection, locno)
    if dependents["reports"] or dependents["incidents"]:
        print(f"  Physical type stays {location['loctype']}: "
              f"{dependents['reports']} report(s) and {dependents['incidents']} incident(s) depend on this point.")
        details["loctype"] = location["loctype"]
    else:
        details["loctype"] = prompt_choice("Physical type", load_location_types(connection),
                                           default=location["loctype"])

    details.update(_prompt_type_details(details["loctype"], current=location))

    if not confirm(f"Save changes to {locno}?"):
        raise InputCancelled

    _check_staff_access(connection, current_user, "edit locations")
    update_location(connection, locno, location["revno"], details)
    print(f"  Location {locno} updated.")


def _correct_barangay_name(connection, current_user=None):
    _check_staff_access(connection, current_user, "correct barangay names")
    print_header("Correct a Barangay Name")
    print("The name is saved once in the barangay register, so every location in it shows the new name.")
    barangays = list_barangays(connection)
    if not barangays:
        print("  No barangays are registered yet.")
        return

    print_table(barangays, [("Code", "brgycode"), ("Name", "brgyname"), ("Points", "points")])
    code = prompt_text("Barangay code to correct", 8).upper()
    barangay = get_barangay(connection, code)
    if barangay is None:
        print(f"  Barangay {code} is not registered.")
        return

    current_name = barangay["brgyname"]
    new_name = prompt_text(f"New name for {code}", 80, default=current_name)
    if new_name == current_name:
        print("  The name is unchanged. Nothing was saved.")
        return
    if not confirm(f"Rename {code} from '{current_name}' to '{new_name}'?"):
        raise InputCancelled

    _check_staff_access(connection, current_user, "correct barangay names")
    points = correct_barangay_name(
        connection, code, current_name, new_name, loaded_revno=barangay["revno"]
    )
    print(f"  Barangay {code} renamed. {points} location(s) now show '{new_name}'.")


def _delete_location(connection, location, current_user=None):
    _check_staff_access(connection, current_user, "delete locations")
    locno = location["locno"]
    dependents = count_dependents(connection, locno)
    if dependents["reports"] or dependents["incidents"]:
        print(f"  {locno} cannot be deleted: {dependents['reports']} report(s) and "
              f"{dependents['incidents']} incident(s) refer to it.")
        return

    print("  Only delete a location that was registered by mistake.")
    if not confirm(f"Permanently delete location {locno} - {location['locname']}?"):
        raise InputCancelled

    _check_staff_access(connection, current_user, "delete locations")
    delete_location(connection, locno, location["revno"])
    print(f"  Location {locno} deleted.")


# --------------------------------------------------------------------------
# Main-menu shortcuts: pick a location first, then open its workspace
# --------------------------------------------------------------------------

def run_incident_menu(connection, current_user=None):
    print("Choose a location to see its incidents.")
    run_action(_pick_location_then, connection, run_incident_workspace, current_user)


def run_roadcheck_menu(connection, current_user=None):
    print("Choose a Road location to see its road assessments.")
    run_action(_pick_location_then, connection, run_roadcheck_workspace, current_user)


def _pick_location_then(connection, open_workspace, current_user=None):
    location = search_and_select_location(connection)
    if location:
        open_workspace(connection, location, current_user)
