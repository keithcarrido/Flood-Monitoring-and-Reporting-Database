from database import day_after, fetch_all, fetch_one, transaction
from modules.auth import is_staff, require_staff
from modules.display import print_fields, print_header
from modules.enum import LocType, PASSABILITY_DISCLAIMER, Passability, load_passability
from modules.prompts import (
    InputCancelled,
    choose_menu_option,
    confirm,
    prompt_choice,
    prompt_date_range,
    prompt_int,
    prompt_text,
    run_action,
    select_row,
)
from modules.validate import RuleViolation, StaleRecordError, validate_optional_text, validate_required_text

# Shared SELECT for assessments; callers add their own WHERE and ORDER BY.
ASSESSMENT_QUERY = """
    SELECT r.incno, r.monseq, m.obsat, m.staffno, a.fullname AS staffname,
           r.passable, r.`restrict`, r.notes, r.revno
    FROM roadcheck r
    JOIN monitor m ON m.incno = r.incno AND m.monseq = r.monseq
    JOIN incident i ON i.incno = r.incno
    JOIN account a ON a.acctno = m.staffno
"""

ASSESSMENT_LIST_COLUMNS = [
    ("Incident", "incno"),
    ("Seq", "monseq"),
    ("Observed", "obsat"),
    ("Staff", lambda row: f"{row['staffno']} {row['staffname']}"),
    ("Passability", "passable"),
    ("Restriction", "restrict"),
]


# ==========================================================================
# DATABASE: queries and save rules
# ==========================================================================

# --------------------------------------------------------------------------
# Reading
# --------------------------------------------------------------------------

def search_roadchecks(connection, locno, incno=None, monseq=None,
                      observed_from=None, observed_to=None, passable=None):
    query = ASSESSMENT_QUERY + """
        WHERE i.locno = %(locno)s
          AND (%(incno)s IS NULL OR r.incno = %(incno)s)
          AND (%(monseq)s IS NULL OR r.monseq = %(monseq)s)
          AND (%(observed_from)s IS NULL OR m.obsat >= %(observed_from)s)
          AND (%(observed_before)s IS NULL OR m.obsat < %(observed_before)s)
          AND (%(passable)s IS NULL OR r.passable = %(passable)s)
        ORDER BY m.obsat DESC, r.incno, r.monseq
    """
    return fetch_all(connection, query, {
        "locno": locno,
        "incno": incno,
        "monseq": monseq,
        "observed_from": observed_from,
        "observed_before": day_after(observed_to),
        "passable": passable,
    })


def get_roadcheck(connection, incno, monseq):
    query = ASSESSMENT_QUERY + "WHERE r.incno = %s AND r.monseq = %s"
    return fetch_one(connection, query, (incno, monseq))


def list_assessable_observations(connection, locno):
    query = """
        SELECT m.incno, m.monseq, m.obsat, m.staffno, a.fullname AS staffname,
               m.trend, m.depthcm, i.status
        FROM monitor m
        JOIN incident i ON i.incno = m.incno
        JOIN location l ON l.locno = i.locno
        JOIN account a ON a.acctno = m.staffno
        LEFT JOIN roadcheck r ON r.incno = m.incno AND r.monseq = m.monseq
        WHERE i.locno = %s
          AND l.loctype = 'Road'
          AND r.incno IS NULL
        ORDER BY m.obsat DESC, m.incno, m.monseq
    """
    return fetch_all(connection, query, (locno,))


# --------------------------------------------------------------------------
# Rule checks
# --------------------------------------------------------------------------

# The permitted passability labels are checked against passtype at save time.
def validate_assessment(passable, restrict, notes=None):
    if passable == Passability.RESTRICTED:
        cleaned_restrict = validate_required_text(restrict, "Restriction explanation", 255)
    else:
        cleaned_restrict = validate_optional_text(restrict, "Restriction explanation", 255)
    cleaned_notes = validate_optional_text(notes, "Notes", 255)
    return cleaned_restrict, cleaned_notes


def _check_passability(cursor, passable):
    cursor.execute("SELECT passable FROM passtype WHERE passable = %s", (passable,))
    if cursor.fetchone() is None:
        cursor.execute("SELECT passable FROM passtype ORDER BY passable")
        allowed = ""
        for row in cursor.fetchall():
            if allowed:
                allowed += ", "
            allowed += row["passable"]
        raise RuleViolation(f"Passability must be one of: {allowed}.")


def _check_road_observation(cursor, incno, monseq):
    query = """
        SELECT l.locno, l.loctype
        FROM monitor m
        JOIN incident i ON i.incno = m.incno
        JOIN location l ON l.locno = i.locno
        WHERE m.incno = %s AND m.monseq = %s
        FOR SHARE
    """
    cursor.execute(query, (incno, monseq))
    parent = cursor.fetchone()
    if parent is None:
        raise RuleViolation(f"Observation {incno}/{monseq} does not exist.")
    if parent["loctype"] != LocType.ROAD:
        raise RuleViolation(
            f"Observation {incno}/{monseq} is at {parent['locno']}, a {parent['loctype']} point. "
            "Only Road points can have passability assessments."
        )


# --------------------------------------------------------------------------
# Saving
# --------------------------------------------------------------------------

def create_roadcheck(connection, incno, monseq, passable, restrict, notes):
    restrict, notes = validate_assessment(passable, restrict, notes)
    with transaction(connection) as cursor:
        _check_passability(cursor, passable)
        _check_road_observation(cursor, incno, monseq)

        cursor.execute("SELECT incno FROM roadcheck WHERE incno = %s AND monseq = %s FOR UPDATE", (incno, monseq))
        if cursor.fetchone():
            raise RuleViolation(f"Observation {incno}/{monseq} already has an assessment.")

        query = """
            INSERT INTO roadcheck (incno, monseq, passable, `restrict`, notes, revno)
            VALUES (%s, %s, %s, %s, %s, 1)
        """
        cursor.execute(query, (incno, monseq, passable, restrict, notes))


def _lock_roadcheck(cursor, incno, monseq, loaded_revno):
    cursor.execute("SELECT revno FROM roadcheck WHERE incno = %s AND monseq = %s FOR UPDATE", (incno, monseq))
    current = cursor.fetchone()
    if current is None:
        raise RuleViolation(f"Assessment {incno}/{monseq} no longer exists.")
    if current["revno"] != loaded_revno:
        raise StaleRecordError(f"Assessment {incno}/{monseq}")


def update_roadcheck(connection, incno, monseq, loaded_revno, passable, restrict, notes):
    restrict, notes = validate_assessment(passable, restrict, notes)
    with transaction(connection) as cursor:
        _lock_roadcheck(cursor, incno, monseq, loaded_revno)
        _check_passability(cursor, passable)
        _check_road_observation(cursor, incno, monseq)
        query = """
            UPDATE roadcheck
            SET passable = %s, `restrict` = %s, notes = %s, revno = revno + 1
            WHERE incno = %s AND monseq = %s AND revno = %s
        """
        cursor.execute(query, (passable, restrict, notes, incno, monseq, loaded_revno))


def delete_roadcheck(connection, incno, monseq, loaded_revno):
    with transaction(connection) as cursor:
        _lock_roadcheck(cursor, incno, monseq, loaded_revno)
        cursor.execute("DELETE FROM roadcheck WHERE incno = %s AND monseq = %s", (incno, monseq))


# ==========================================================================
# SCREENS: command-line menus
# ==========================================================================

# Management needs a signed-in Staff or Both account; no user means view only.
def _can_manage(current_user):
    return is_staff(current_user)


# Always rechecks the saved account; a missing user is refused, not let through.
def _check_staff_access(connection, current_user, action_label):
    require_staff(connection, current_user, action_label)


def run_roadcheck_workspace(connection, location, current_user=None):
    if location["loctype"] != LocType.ROAD:
        print(f"  {location['locno']} is a {location['loctype']} point. "
              "Road-passability assessments apply only to Road points.")
        return

    while True:
        print_header(f"Road Assessments at {location['locno']} - {location['locname']}")
        print(f"  {PASSABILITY_DISCLAIMER}")
        options = [("1", "Search and view road assessments")]
        if _can_manage(current_user):
            options.append(("2", "Add an assessment to an observation"))
        options.append(("0", "Back"))

        choice = choose_menu_option(options)
        if choice == "1":
            run_action(_search_and_view, connection, location, current_user)
        elif choice == "2":
            run_action(_create_assessment, connection, location, current_user)
        else:
            return


# --------------------------------------------------------------------------
# Search and detail view
# --------------------------------------------------------------------------

def _search_and_view(connection, location, current_user=None):
    print("Search filters - press Enter to skip any of them.")
    incno = prompt_text("Incident reference (exact)", 8, required=False)
    monseq = prompt_int("Observation sequence", minimum=1, required=False)
    observed_from, observed_to = prompt_date_range("Observed on or after", "Observed on or before")
    passable = prompt_choice("Passability", load_passability(connection), allow_all=True)
    filters = {
        "incno": incno,
        "monseq": monseq,
        "observed_from": observed_from,
        "observed_to": observed_to,
        "passable": passable,
    }
    assessments = search_roadchecks(connection, location["locno"], **filters)
    if not assessments:
        print("  No road assessments at this location match these filters.")
        return

    print(f"\n{len(assessments)} assessment(s), newest observation first:")
    chosen = select_row(assessments, ASSESSMENT_LIST_COLUMNS, "assessment")
    if chosen:
        _run_assessment_detail(connection, chosen["incno"], chosen["monseq"], current_user)


def _run_assessment_detail(connection, incno, monseq, current_user=None):
    while True:
        assessment = get_roadcheck(connection, incno, monseq)
        if assessment is None:
            print(f"  Assessment {incno}/{monseq} no longer exists.")
            return

        print_header(f"Road Assessment {incno} / sequence {monseq}")
        passability = load_passability(connection)
        print_fields([
            ("Incident", assessment["incno"]),
            ("Sequence", assessment["monseq"]),
            ("Observed at", assessment["obsat"]),
            ("Observation staff", f"{assessment['staffno']} - {assessment['staffname']}"),
            ("Passability", f"{assessment['passable']} - {passability[assessment['passable']]}"),
            ("Restriction", assessment["restrict"]),
            ("Notes", assessment["notes"]),
            ("Revision", assessment["revno"]),
        ])

        options = []
        if _can_manage(current_user):
            options.append(("1", "Correct this assessment"))
            options.append(("2", "Delete this assessment"))
        options.append(("0", "Back"))

        choice = choose_menu_option(options)
        if choice == "1":
            run_action(_correct_assessment, connection, assessment, current_user)
        elif choice == "2":
            run_action(_delete_assessment, connection, assessment, current_user)
            if get_roadcheck(connection, incno, monseq) is None:
                return
        else:
            return


# --------------------------------------------------------------------------
# Actions
# --------------------------------------------------------------------------

def _prompt_assessment_values(connection, current=None):
    current = current or {}
    passable = prompt_choice("Passability", load_passability(connection), default=current.get("passable"))

    restrict_default = current.get("restrict")
    if current.get("passable") == Passability.RESTRICTED and passable != Passability.RESTRICTED:
        # The old explanation describes a restriction that no longer applies.
        print("  The previous restriction explanation is cleared; enter new text only if it fits.")
        restrict_default = None

    if passable == Passability.RESTRICTED:
        restrict = prompt_text("Restriction explanation", 255, default=restrict_default)
    else:
        restrict = prompt_text("Restriction explanation", 255, required=False,
                               default=restrict_default, allow_clear=restrict_default is not None)

    notes_default = current.get("notes")
    notes = prompt_text("Notes", 255, required=False, default=notes_default,
                        allow_clear=notes_default is not None)
    return passable, restrict, notes


def _create_assessment(connection, location, current_user=None):
    _check_staff_access(connection, current_user, "add road assessments")
    print_header(f"Add a Road Assessment at {location['locno']}")
    observations = list_assessable_observations(connection, location["locno"])
    if not observations:
        print("  Every monitoring observation at this location already has an assessment,")
        print("  or no observation has been recorded yet.")
        return

    print("Type /c at any prompt to cancel.\nObservations without an assessment (blank depth = unknown):")
    observation = select_row(observations, [
        ("Incident", "incno"),
        ("Seq", "monseq"),
        ("Observed", "obsat"),
        ("Staff", lambda row: f"{row['staffno']} {row['staffname']}"),
        ("Trend", "trend"),
        ("Depth cm", "depthcm"),
        ("Incident state", "status"),
    ], "observation")
    if observation is None:
        raise InputCancelled

    passable, restrict, notes = _prompt_assessment_values(connection)
    pair = f"{observation['incno']}/{observation['monseq']}"
    if not confirm(f"Save assessment '{passable}' for observation {pair}?"):
        raise InputCancelled

    _check_staff_access(connection, current_user, "add road assessments")
    create_roadcheck(
        connection, observation["incno"], observation["monseq"], passable, restrict, notes
    )
    print(f"  Assessment for {pair} saved.")


def _correct_assessment(connection, assessment, current_user=None):
    _check_staff_access(connection, current_user, "correct road assessments")
    pair = f"{assessment['incno']}/{assessment['monseq']}"
    print_header(f"Correct Assessment {pair}")
    print("Press Enter to keep a current value. Type /c to cancel.")

    passable, restrict, notes = _prompt_assessment_values(connection, assessment)
    if not confirm(f"Save corrections to {pair}?"):
        raise InputCancelled

    _check_staff_access(connection, current_user, "correct road assessments")
    update_roadcheck(
        connection, assessment["incno"], assessment["monseq"], assessment["revno"], passable, restrict, notes
    )
    print(f"  Assessment {pair} updated.")


def _delete_assessment(connection, assessment, current_user=None):
    _check_staff_access(connection, current_user, "delete road assessments")
    pair = f"{assessment['incno']}/{assessment['monseq']}"
    print("  Only delete an assessment that was entered by mistake.")
    if not confirm(f"Permanently delete assessment {pair}?"):
        raise InputCancelled

    _check_staff_access(connection, current_user, "delete road assessments")
    delete_roadcheck(connection, assessment["incno"], assessment["monseq"], assessment["revno"])
    print(f"  Assessment {pair} deleted.")
