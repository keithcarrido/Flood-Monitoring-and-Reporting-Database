"""Member 3 - citizen reports: create, search, retrieve, update, review / link, controlled
delete, and the Citizen Submission Summary (Report 3).

Table: report (reportno, acctno, locno, obsat, sentat, spotdesc, details, depthcm, review,
               reviewby, reviewat, reviewnt, incno, revno)

No console input/output here (menu.py does that). account, location and incident are only
read. Every failure that the user can fix is raised as RuleViolation so the shared
run_action() prints it.
"""
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from mysql.connector import Error as DatabaseError

from database import day_after, fetch_all, fetch_one, like_pattern, transaction
from modules.auth import (ACTIVE, CITIZEN_ROLES, STAFF_ROLES, is_citizen, is_staff,
                          require_role, require_staff)
from modules.enums import LOCATION_TYPES, REVIEW_STATES
from modules.validate import (RuleViolation, StaleRecordError, validate_int_range,
                              validate_optional_text, validate_required_text)

PENDING, ACCEPTED, REJECTED = "Pending", "Accepted", "Rejected"

# Column sizes. Set these to match the CREATE TABLE if it differs.
SPOT_MAX = 180
DETAILS_MAX = 2000
NOTE_MAX = 255
MAX_DEPTH = Decimal("99999.99")             # depthcm DECIMAL(7,2)

# Business-rule switches.
ALLOW_CLOSED_INCIDENTS = True    # accepted reports may link to Closed incidents (history)
ALLOW_SELF_REVIEW = False        # staff with role "Both" may not review their own report

ANY_ROLES = tuple(dict.fromkeys(STAFF_ROLES + CITIZEN_ROLES))
DATE_BASES = {"observed": "r.obsat", "submitted": "r.sentat"}
EDITABLE = {"locno", "obsat", "spotdesc", "details", "depthcm"}


# ------------------------------------------------------------------ small helpers
def _now():
    return datetime.now().replace(microsecond=0)


def _ref(value):
    return str(value or "").strip().upper()


def _refresh(connection):
    """End any open read snapshot so we see other users' latest saved data.
    Never call this while a transaction() block is running."""
    if connection.in_transaction:
        connection.commit()


def _as_datetime(value, label):
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    raise RuleViolation(f"{label} is not a valid date/time.")


def require_any(connection, current_user, action_label="use reports"):
    """Any active account (Citizen, Staff or Both); returns the freshly loaded account."""
    return require_role(connection, current_user, ANY_ROLES, action_label)


def parse_depth(value):
    """Blank -> None (unknown). Zero is a real recorded depth."""
    if value is None or str(value).strip() == "":
        return None
    try:
        raw = Decimal(str(value).strip())
        if not raw.is_finite():
            raise InvalidOperation
        depth = raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)   # same as MySQL
    except (InvalidOperation, ValueError):
        raise RuleViolation("Depth must be a number of centimetres.")
    if depth < 0:
        raise RuleViolation("Depth cannot be negative.")
    if depth > MAX_DEPTH:
        raise RuleViolation(f"Depth cannot exceed {MAX_DEPTH} cm.")
    return depth


def _check_revision(rep, expected_revno):
    if expected_revno is not None and int(rep["revno"]) != int(expected_revno):
        raise StaleRecordError(f"Report {rep['reportno']}")


# ------------------------------------------------------------------ read-only lookups
def eligible_accounts(connection):
    """Accounts a report may be filed under: active, role Citizen or Both."""
    _refresh(connection)
    marks = ",".join(["%s"] * len(CITIZEN_ROLES))
    return fetch_all(
        connection,
        f"SELECT acctno, username, fullname, role FROM account "
        f"WHERE active = %s AND role IN ({marks}) ORDER BY fullname, acctno",
        (ACTIVE, *CITIZEN_ROLES))


def eligible_staff(connection, exclude_acctno=None):
    """Staff who may review: active, role Staff or Both."""
    _refresh(connection)
    marks = ",".join(["%s"] * len(STAFF_ROLES))
    rows = fetch_all(
        connection,
        f"SELECT acctno, username, fullname, role FROM account "
        f"WHERE active = %s AND role IN ({marks}) ORDER BY fullname, acctno",
        (ACTIVE, *STAFF_ROLES))
    return [r for r in rows if r["acctno"] != exclude_acctno]


def list_locations(connection):
    _refresh(connection)
    return fetch_all(connection, "SELECT locno, locname, brgyname, loctype FROM location ORDER BY locno")


def _incidents_at(connection, locno):
    sql = ("SELECT incno, status, openedat, closedat, summary FROM incident WHERE locno = %s"
           + ("" if ALLOW_CLOSED_INCIDENTS else " AND status = 'Open'")
           + " ORDER BY (status = 'Open') DESC, openedat DESC, incno")
    return fetch_all(connection, sql, (locno,))


def compatible_incidents(connection, locno):
    """Incidents at the report's point (Open first). Opening incidents is Member 2's job."""
    _refresh(connection)
    return _incidents_at(connection, _ref(locno))


# ------------------------------------------------------------------ validation of the whole state
def _validate_state(connection, st):
    """Revalidate the complete proposed state before every save. Cleans text in place."""
    current = _now()
    st["spotdesc"] = validate_required_text(st["spotdesc"], "Spot description", SPOT_MAX)
    st["details"] = validate_required_text(st["details"], "Details", DETAILS_MAX)
    st["depthcm"] = parse_depth(st["depthcm"])
    st["obsat"] = _as_datetime(st["obsat"], "Observation time")
    st["sentat"] = _as_datetime(st["sentat"], "Submission time")
    if st["obsat"] > current or st["sentat"] > current:
        raise RuleViolation("Observation and submission times cannot be in the future.")
    if st["obsat"] > st["sentat"]:
        raise RuleViolation("Observation time cannot be after submission time.")

    reporter = fetch_one(connection, "SELECT acctno, regat FROM account WHERE acctno = %s", (st["acctno"],))
    if reporter is None:
        raise RuleViolation(f"Account {st['acctno']} does not exist.")
    if st["sentat"] < _as_datetime(reporter["regat"], "Registration time"):
        raise RuleViolation("Submission time cannot be before the account was registered.")
    if fetch_one(connection, "SELECT 1 AS x FROM location WHERE locno = %s", (st["locno"],)) is None:
        raise RuleViolation(f"Point {st['locno']} does not exist.")

    review = st["review"]
    if review not in REVIEW_STATES:
        raise RuleViolation(f"Review must be one of {', '.join(REVIEW_STATES)}.")
    if review == PENDING:
        if any(st[k] is not None for k in ("reviewby", "reviewat", "reviewnt", "incno")):
            raise RuleViolation("A pending report cannot have review details or an incident link.")
        return
    if st["reviewby"] is None or st["reviewat"] is None:
        raise RuleViolation("A reviewed report needs a reviewer and a review time.")
    if fetch_one(connection, "SELECT 1 AS x FROM account WHERE acctno = %s", (st["reviewby"],)) is None:
        raise RuleViolation(f"Reviewer {st['reviewby']} does not exist.")
    if _as_datetime(st["reviewat"], "Review time") < st["sentat"]:
        raise RuleViolation("Review time cannot be before submission time.")
    st["reviewnt"] = validate_optional_text(st["reviewnt"], "Review note", NOTE_MAX)
    if review == ACCEPTED:
        if st["incno"] is None:
            raise RuleViolation("An accepted report must be linked to an incident.")
        inc = fetch_one(connection, "SELECT incno, locno FROM incident WHERE incno = %s", (st["incno"],))
        if inc is None:
            raise RuleViolation(f"Incident {st['incno']} does not exist.")
        if inc["locno"] != st["locno"]:
            raise RuleViolation("The incident must be at the same point as the report.")
    else:
        if st["incno"] is not None:
            raise RuleViolation("A rejected report cannot be linked to an incident.")
        if st["reviewnt"] is None:
            raise RuleViolation("A rejected report needs a reason.")


# ------------------------------------------------------------------ load / open
def _load(connection, reportno, lock=False):
    if not lock:
        _refresh(connection)
    sql = "SELECT * FROM report WHERE reportno = %s" + (" FOR UPDATE" if lock else "")
    row = fetch_one(connection, sql, (_ref(reportno),))
    if row is None:
        raise RuleViolation(f"Report {_ref(reportno)} does not exist.")
    return row


def open_report(connection, current_user, reportno):
    """All saved values plus account, location, reviewer and incident context, and what the
    signed-in user may do with it. Only the reporting citizen or active staff may open it."""
    actor = require_any(connection, current_user, "open reports")
    rep = _load(connection, reportno)
    owner = actor["acctno"] == rep["acctno"]
    if not (owner or is_staff(actor)):
        raise RuleViolation("You may only open your own submissions.")
    rep["account"] = fetch_one(connection, "SELECT acctno, username, fullname, role, active FROM account "
                                           "WHERE acctno = %s", (rep["acctno"],))
    rep["location"] = fetch_one(connection, "SELECT * FROM location WHERE locno = %s", (rep["locno"],))
    rep["reviewer"] = (fetch_one(connection, "SELECT acctno, username, fullname, role FROM account "
                                             "WHERE acctno = %s", (rep["reviewby"],))
                       if rep["reviewby"] is not None else None)
    rep["incident"] = (fetch_one(connection, "SELECT * FROM incident WHERE incno = %s", (rep["incno"],))
                       if rep["incno"] is not None else None)
    pending = rep["review"] == PENDING
    rep["may_edit"] = is_staff(actor) or (owner and is_citizen(actor) and pending)
    rep["may_review"] = is_staff(actor) and (ALLOW_SELF_REVIEW or actor["acctno"] != rep["acctno"])
    rep["may_delete"] = pending and (is_staff(actor) or (owner and is_citizen(actor)))
    return rep


# ------------------------------------------------------------------ create
def _next_reportno(connection):
    row = fetch_one(connection,
                    "SELECT MAX(CAST(SUBSTRING(reportno, 3) AS UNSIGNED)) AS n FROM report FOR UPDATE")
    return f"RP{(row['n'] or 0) + 1:04d}"


def create_report(connection, current_user, acctno, locno, obsat, spotdesc, details,
                  depthcm=None, sentat=None):
    """New report: Pending, revision 1, review details and incident link blank.
    Citizens file under their own account; staff may choose any eligible account."""
    actor = require_any(connection, current_user, "submit reports")
    acctno, locno = _ref(acctno), _ref(locno)
    if acctno != actor["acctno"] and not is_staff(actor):
        raise RuleViolation("Only staff can submit a report under another account.")
    sent = sentat or _now()

    for attempt in range(3):                       # retry if two users draw the same number
        try:
            with transaction(connection) as cur:
                owner = fetch_one(connection, "SELECT acctno, role, active FROM account WHERE acctno = %s",
                                  (acctno,))
                if owner is None:
                    raise RuleViolation(f"Account {acctno} does not exist.")
                if owner["active"] != ACTIVE or owner["role"] not in CITIZEN_ROLES:
                    raise RuleViolation("That account is not eligible to submit reports "
                                        "(it must be active with role Citizen or Both).")
                ref = _next_reportno(connection)
                st = {"reportno": ref, "acctno": acctno, "locno": locno, "obsat": obsat, "sentat": sent,
                      "spotdesc": spotdesc, "details": details, "depthcm": depthcm,
                      "review": PENDING, "reviewby": None, "reviewat": None, "reviewnt": None,
                      "incno": None}
                _validate_state(connection, st)
                cur.execute(
                    "INSERT INTO report (reportno, acctno, locno, obsat, sentat, spotdesc, details, "
                    "depthcm, review, revno) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'Pending',1)",
                    (ref, acctno, locno, st["obsat"], st["sentat"], st["spotdesc"], st["details"],
                     st["depthcm"]))
            return open_report(connection, current_user, ref)
        except DatabaseError as exc:
            if getattr(exc, "errno", None) in (1062, 1213) and attempt < 2:   # duplicate key / deadlock
                continue
            raise
    raise RuleViolation("Could not allocate a report reference; please try again.")


# ------------------------------------------------------------------ search
def search_reports(connection, current_user, reportno=None, account=None, location=None,
                   review=None, incno=None, date_basis="submitted", date_from=None, date_to=None):
    """Newest submission first, then reference. Citizens only ever see their own reports.
    date_from / date_to are inclusive dates; date_basis is 'observed' or 'submitted'."""
    actor = require_any(connection, current_user, "search reports")
    where, params = [], []
    if not is_staff(actor):
        where.append("r.acctno = %s"); params.append(actor["acctno"])
    if reportno:
        where.append("r.reportno = %s"); params.append(_ref(reportno))
    if account and is_staff(actor):
        pat = like_pattern(account.strip())
        where.append("(r.acctno = %s OR a.username LIKE %s OR a.fullname LIKE %s)")
        params += [_ref(account), pat, pat]
    if location:
        pat = like_pattern(location.strip())
        where.append("(r.locno = %s OR l.locname LIKE %s OR l.brgyname LIKE %s OR l.landmark LIKE %s)")
        params += [_ref(location), pat, pat, pat]
    if review:
        if review not in REVIEW_STATES:
            raise RuleViolation(f"Review must be one of {', '.join(REVIEW_STATES)}.")
        where.append("r.review = %s"); params.append(review)
    if incno:
        where.append("r.incno = %s"); params.append(_ref(incno))
    column = DATE_BASES.get(str(date_basis).lower())
    if column is None:
        raise RuleViolation("Date basis must be 'observed' or 'submitted'.")
    if date_from and date_to and date_from > date_to:
        raise RuleViolation("The start date cannot be after the end date.")
    if date_from:
        where.append(f"{column} >= %s"); params.append(date_from)
    if date_to:
        where.append(f"{column} < %s"); params.append(day_after(date_to))   # whole last day included
    sql = ("SELECT r.reportno, r.acctno, a.fullname AS reporter, r.locno, "
           "CONCAT(r.locno, ' - ', l.locname) AS point, r.obsat, r.sentat, r.review, r.depthcm, "
           "r.incno, r.revno "
           "FROM report r JOIN account a ON a.acctno = r.acctno JOIN location l ON l.locno = r.locno"
           + (" WHERE " + " AND ".join(where) if where else "")
           + " ORDER BY r.sentat DESC, r.reportno ASC")
    _refresh(connection)
    return fetch_all(connection, sql, tuple(params))


# ------------------------------------------------------------------ update
def update_report(connection, current_user, reportno, changes, expected_revno=None):
    """Routine edit of locno / obsat / spotdesc / details / depthcm. Reference, reporting account,
    submission time, review fields and incident link never change here.
      Pending : the reporting citizen (active, eligible) or active staff.
      Reviewed: active staff only (controlled correction); the point is locked so the incident
                link stays at the same point."""
    bad = set(changes) - EDITABLE
    if bad:
        raise RuleViolation("These fields cannot be edited here: " + ", ".join(sorted(bad)) + ".")
    if not changes:
        raise RuleViolation("No changes supplied.")
    actor = require_any(connection, current_user, "edit reports")

    with transaction(connection) as cur:
        rep = _load(connection, reportno, lock=True)
        _check_revision(rep, expected_revno)
        owner = actor["acctno"] == rep["acctno"] and is_citizen(actor)
        if rep["review"] == PENDING:
            if not (owner or is_staff(actor)):
                raise RuleViolation("Only the reporting citizen or active staff may edit a pending report.")
        else:
            if not is_staff(actor):
                raise RuleViolation("Reviewed reports can only be corrected by authorized staff.")
            if "locno" in changes and _ref(changes["locno"]) != rep["locno"]:
                raise RuleViolation("The point of a reviewed report cannot be changed.")
        st = dict(rep)
        if "locno" in changes:
            st["locno"] = _ref(changes["locno"])
        for key in ("obsat", "spotdesc", "details", "depthcm"):
            if key in changes:
                st[key] = changes[key]
        _validate_state(connection, st)
        cur.execute("UPDATE report SET locno=%s, obsat=%s, spotdesc=%s, details=%s, depthcm=%s, "
                    "revno = revno + 1 WHERE reportno = %s",
                    (st["locno"], st["obsat"], st["spotdesc"], st["details"], st["depthcm"],
                     rep["reportno"]))
    return open_report(connection, current_user, reportno)


# ------------------------------------------------------------------ review / link
def review_report(connection, current_user, reportno, reviewer_acctno, decision, note=None,
                  incno=None, expected_revno=None):
    """Accept or reject a pending report, or correct the outcome / incident link of a reviewed one.
    The whole proposed state is revalidated and committed in one transaction.
      Accepted: needs an incident at the report's point (opened beforehand via Member 2).
      Rejected: needs a reason and clears the incident link."""
    if decision not in (ACCEPTED, REJECTED):
        raise RuleViolation("Decision must be 'Accepted' or 'Rejected'.")
    actor = require_staff(connection, current_user, "review reports")
    reviewer_acctno = _ref(reviewer_acctno or actor["acctno"])
    note = validate_optional_text(note, "Review note", NOTE_MAX)

    with transaction(connection) as cur:
        rep = _load(connection, reportno, lock=True)
        _check_revision(rep, expected_revno)
        reviewer = fetch_one(connection, "SELECT acctno, role, active FROM account WHERE acctno = %s",
                             (reviewer_acctno,))
        if reviewer is None or reviewer["active"] != ACTIVE or reviewer["role"] not in STAFF_ROLES:
            raise RuleViolation("The reviewer must be an active staff account.")
        if not ALLOW_SELF_REVIEW and rep["acctno"] in (reviewer["acctno"], actor["acctno"]):
            raise RuleViolation("Staff cannot review a report submitted from their own account.")
        if rep["review"] != PENDING and note is None:
            raise RuleViolation("A correction to a reviewed report requires a review note.")

        st = dict(rep)
        st.update(review=decision, reviewby=reviewer["acctno"], reviewat=_now(), reviewnt=note, incno=None)
        if decision == ACCEPTED:
            if not incno:
                raise RuleViolation("Accepting a report requires choosing an incident.")
            inc = fetch_one(connection, "SELECT incno, locno, status FROM incident WHERE incno = %s FOR UPDATE",
                            (_ref(incno),))
            usable = (inc is not None and inc["locno"] == rep["locno"]
                      and (ALLOW_CLOSED_INCIDENTS or inc["status"] == "Open"))
            if not usable:
                if not _incidents_at(connection, rep["locno"]):
                    raise RuleViolation("No suitable incident exists at this point. Ask for one to be "
                                        "opened through Member 2's incident workflow, then review again.")
                raise RuleViolation("The chosen incident is not available for this report's point.")
            st["incno"] = inc["incno"]
        elif incno:
            raise RuleViolation("A rejected report cannot be linked to an incident.")
        _validate_state(connection, st)
        cur.execute("UPDATE report SET review=%s, reviewby=%s, reviewat=%s, reviewnt=%s, incno=%s, "
                    "revno = revno + 1 WHERE reportno = %s",
                    (decision, st["reviewby"], st["reviewat"], st["reviewnt"], st["incno"],
                     rep["reportno"]))
    return open_report(connection, current_user, reportno)


# ------------------------------------------------------------------ delete
def delete_report(connection, current_user, reportno, confirmed=False, expected_revno=None):
    """Confirmed deletion of an erroneous PENDING report only."""
    if not confirmed:
        raise RuleViolation("Deletion must be explicitly confirmed.")
    actor = require_any(connection, current_user, "delete reports")
    with transaction(connection) as cur:
        rep = _load(connection, reportno, lock=True)
        _check_revision(rep, expected_revno)
        owner = actor["acctno"] == rep["acctno"] and is_citizen(actor)
        if not (is_staff(actor) or owner):
            raise RuleViolation("Only the reporting citizen or active staff may delete this report.")
        if rep["review"] != PENDING:
            raise RuleViolation("Accepted and rejected reports stay on record for interpretation and "
                                "cannot be deleted; use a staff correction instead.")
        cur.execute("DELETE FROM report WHERE reportno = %s", (rep["reportno"],))


# ------------------------------------------------------------------ Report 3: Citizen Submission Summary
# One row per location + CURRENT review disposition, for reports SUBMITTED within inclusive dates.
#  * Several submissions by one citizen count separately; that citizen counts once per group.
#  * Unknown depth (NULL) is ignored for count / average / maximum; a recorded 0 counts.
#    No known depth -> count 0, blank average and maximum. Depths are never summed.
#  * The minimum applies to the whole group (HAVING), not to single submissions.
#  * Order: submission count (desc), location reference, disposition (declared enum order).
SUMMARY_COLUMNS = [
    ("Point reference", "point_ref"), ("Point name", "point_name"), ("Disposition", "disposition"),
    ("Submission count", "submission_count"), ("Distinct reporting accounts", "account_count"),
    ("Known-depth count", "known_depth_count"), ("Average known depth (cm)", "avg_depth_cm"),
    ("Maximum known depth (cm)", "max_depth_cm"),
]


def _cm(value):
    return None if value is None else Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def submission_summary(connection, current_user, date_from, date_to, locno=None, review=None,
                       loctype=None, min_count=None):
    """date_from / date_to (dates) are required and inclusive; the rest are optional (None = all)."""
    require_any(connection, current_user, "view the submission summary")
    if date_from is None or date_to is None:
        raise RuleViolation("Both a start date and an end date are required.")
    if date_from > date_to:
        raise RuleViolation("The start date cannot be after the end date.")
    minimum = 0 if min_count is None else validate_int_range(min_count, "Minimum submission count", 0)

    where = ["r.sentat >= %s", "r.sentat < %s"]
    params = [date_from, day_after(date_to)]
    filters = {"locno": None, "review": None, "loctype": None, "min_count": minimum}
    if locno:
        locno = _ref(locno)
        _refresh(connection)
        if fetch_one(connection, "SELECT 1 AS x FROM location WHERE locno = %s", (locno,)) is None:
            raise RuleViolation(f"Location {locno} does not exist.")
        where.append("r.locno = %s"); params.append(locno); filters["locno"] = locno
    if review:
        if review not in REVIEW_STATES:
            raise RuleViolation(f"Review disposition must be one of {', '.join(REVIEW_STATES)}.")
        where.append("r.review = %s"); params.append(review); filters["review"] = review
    if loctype:
        if loctype not in LOCATION_TYPES:
            raise RuleViolation(f"Physical type must be one of {', '.join(LOCATION_TYPES)}.")
        where.append("l.loctype = %s"); params.append(loctype); filters["loctype"] = loctype

    order_disposition = "CASE r.review " + " ".join(
        f"WHEN '{v}' THEN {i}" for i, v in enumerate(REVIEW_STATES, 1)) + " ELSE 99 END"
    sql = ("SELECT r.locno AS point_ref, l.locname AS point_name, r.review AS disposition, "
           "COUNT(*) AS submission_count, COUNT(DISTINCT r.acctno) AS account_count, "
           "COUNT(r.depthcm) AS known_depth_count, "          # COUNT(col) skips NULL, counts a real 0
           "AVG(r.depthcm) AS avg_depth_cm, MAX(r.depthcm) AS max_depth_cm "
           "FROM report r JOIN location l ON l.locno = r.locno "
           "WHERE " + " AND ".join(where) + " "
           "GROUP BY r.locno, l.locname, r.review "
           "HAVING COUNT(*) >= %s "
           "ORDER BY submission_count DESC, r.locno ASC, " + order_disposition)
    params.append(minimum)
    _refresh(connection)
    rows = [{"point_ref": r["point_ref"], "point_name": r["point_name"], "disposition": r["disposition"],
             "submission_count": int(r["submission_count"]), "account_count": int(r["account_count"]),
             "known_depth_count": int(r["known_depth_count"]),
             "avg_depth_cm": _cm(r["avg_depth_cm"]), "max_depth_cm": _cm(r["max_depth_cm"])}
            for r in fetch_all(connection, sql, tuple(params))]
    message = None if rows else ("No citizen submissions in the selected period match the chosen "
                                 "filters and minimum submission count.")
    return {"date_from": date_from, "date_to": date_to, "filters": filters, "rows": rows,
            "message": message}
