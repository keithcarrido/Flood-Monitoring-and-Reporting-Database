from database import fetch_all
from modules.validate import RuleViolation

ROLES = {
    "Citizen": "May send citizen flood reports.",
    "Staff": "May review reports, open/close incidents and record monitoring.",
    "Both": "May do everything a Citizen and a Staff account can do.",
}

ACTIVE_STATES = {
    "1": "Active - may perform new actions.",
    "0": "Inactive - blocked from new actions; earlier records are kept.",
}

LOCATION_TYPES = {
    "Road": "A roadway point. Needs a road name and lane count; can receive road-passability assessments.",
    "Residential": "A residential cluster or sitio. Needs a site name and household estimate; never receives road assessments.",
}

INCIDENT_STATES = {
    "Open": "The flooding occurrence is still being managed.",
    "Closed": "The occurrence has ended. It is kept as history and is never reopened.",
}

REVIEW_STATES = {
    "Pending": "Not yet reviewed by staff.",
    "Accepted": "Reviewed and linked to exactly one incident at the same point.",
    "Rejected": "Reviewed and not linked; a reason is recorded.",
}

TRENDS = {
    "Rising": "Water level is increasing.",
    "Steady": "Water level is unchanged.",
    "Receding": "Water level is decreasing.",
    "Unknown": "A direction of change could not be established.",
}

PASSABILITY = {
    "Passable": "No recorded passage restriction at that observation.",
    "Restricted": "Passage subject to a stated limitation (an explanation is required).",
    "Impassable": "Passage was recorded as unavailable at that observation.",
    "Unknown": "The passage condition could not be determined at that observation.",
}

PASSABILITY_DISCLAIMER = (
    "Passability describes recorded conditions at one observation; "
    "it is not a permanent road classification or a guarantee that travel is safe."
)


# Turn lookup rows into an ordered {label: meaning} dict for prompt_choice and screens.
def _rows_to_ordered_labels(rows, key_column, table_name, preferred_order):
    found = {}
    for row in rows:
        found[row[key_column]] = row["meaning"]
    if len(found) == 0:
        raise RuleViolation(f"The {table_name} table has no labels. Load database.sql first.")
    ordered = {}
    for label in preferred_order:
        if label in found:
            ordered[label] = found[label]
    for label in sorted(found):
        if label not in ordered:
            ordered[label] = found[label]
    return ordered


def load_roles(connection):
    rows = fetch_all(connection, "SELECT role, meaning FROM roletype")
    return _rows_to_ordered_labels(rows, "role", "roletype", ("Citizen", "Staff", "Both"))


def load_location_types(connection):
    rows = fetch_all(connection, "SELECT loctype, meaning FROM loctype")
    return _rows_to_ordered_labels(rows, "loctype", "loctype", ("Road", "Residential"))


def load_incident_states(connection):
    rows = fetch_all(connection, "SELECT status, meaning FROM statustype")
    return _rows_to_ordered_labels(rows, "status", "statustype", ("Open", "Closed"))


def load_review_states(connection):
    rows = fetch_all(connection, "SELECT review, meaning FROM reviewtype")
    return _rows_to_ordered_labels(rows, "review", "reviewtype", ("Pending", "Accepted", "Rejected"))


def load_trends(connection):
    rows = fetch_all(connection, "SELECT trend, meaning FROM trendtype")
    return _rows_to_ordered_labels(rows, "trend", "trendtype", ("Rising", "Steady", "Receding", "Unknown"))


def load_passability(connection):
    rows = fetch_all(connection, "SELECT passable, meaning FROM passtype")
    return _rows_to_ordered_labels(rows, "passable", "passtype", ("Passable", "Restricted", "Impassable", "Unknown"))
