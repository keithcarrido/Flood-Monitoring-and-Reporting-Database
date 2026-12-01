from database import fetch_all
from modules.validate import RuleViolation

# Category label constants matching the seeded lookup tables in database.sql.
class Role:
    CITIZEN = "Citizen"
    STAFF = "Staff"
    BOTH = "Both"


class LocType:
    ROAD = "Road"
    RESIDENTIAL = "Residential"


class IncidentStatus:
    OPEN = "Open"
    CLOSED = "Closed"


class ReviewStatus:
    PENDING = "Pending"
    ACCEPTED = "Accepted"
    REJECTED = "Rejected"


class Trend:
    RISING = "Rising"
    STEADY = "Steady"
    RECEDING = "Receding"
    UNKNOWN = "Unknown"


class Passability:
    PASSABLE = "Passable"
    RESTRICTED = "Restricted"
    IMPASSABLE = "Impassable"
    UNKNOWN = "Unknown"

ACTIVE_STATES = {
    "1": "Active - may perform new actions.",
    "0": "Inactive - blocked from new actions; earlier records are kept.",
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
    return _rows_to_ordered_labels(rows, "role", "roletype", (Role.CITIZEN, Role.STAFF, Role.BOTH))


def load_location_types(connection):
    rows = fetch_all(connection, "SELECT loctype, meaning FROM loctype")
    return _rows_to_ordered_labels(rows, "loctype", "loctype", (LocType.ROAD, LocType.RESIDENTIAL))


def load_incident_states(connection):
    rows = fetch_all(connection, "SELECT status, meaning FROM statustype")
    return _rows_to_ordered_labels(rows, "status", "statustype", (IncidentStatus.OPEN, IncidentStatus.CLOSED))


def load_review_states(connection):
    rows = fetch_all(connection, "SELECT review, meaning FROM reviewtype")
    return _rows_to_ordered_labels(
        rows, "review", "reviewtype", (ReviewStatus.PENDING, ReviewStatus.ACCEPTED, ReviewStatus.REJECTED)
    )


def load_trends(connection):
    rows = fetch_all(connection, "SELECT trend, meaning FROM trendtype")
    return _rows_to_ordered_labels(
        rows, "trend", "trendtype", (Trend.RISING, Trend.STEADY, Trend.RECEDING, Trend.UNKNOWN)
    )


def load_passability(connection):
    rows = fetch_all(connection, "SELECT passable, meaning FROM passtype")
    return _rows_to_ordered_labels(
        rows,
        "passable",
        "passtype",
        (Passability.PASSABLE, Passability.RESTRICTED, Passability.IMPASSABLE, Passability.UNKNOWN),
    )
