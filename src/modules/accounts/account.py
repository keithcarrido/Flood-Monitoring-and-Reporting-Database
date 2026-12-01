from datetime import datetime, timedelta
from getpass import getpass

from database import create_connection
from modules.accounts.security import hash_password


def get_connection():
    conn = create_connection()
    if conn is None:
        raise RuntimeError("Could not connect to the database.")
    return conn

# Helpers -----------------------------------------------------------------------

def choose(prompt, options):
    """Show numbered options and return the actual label, not the number."""
    while True:
        print(prompt)
        for i, opt in enumerate(options, 1):
            print(f"  {i}. {opt}")
        raw = input("Choice: ").strip()
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1]
        print(f"Invalid choice. Enter a number from 1 to {len(options)}.")


def parse_date(text):
    try:
        return datetime.strptime(text.strip(), "%Y-%m-%d")
    except ValueError:
        return None

def ask_new_password(label="Password: "):
    """Any length is allowed, but the password cannot be empty."""
    while True:
        pw = getpass(label)
        if pw.strip():
            return pw
        print("The password cannot be empty. Please try again.")


# Search ----------------------------------------------------------------

def search_accounts(acctno=None, username=None, fullname=None, mobile=None,
                    role=None, active=None):
    sql = """SELECT acctno, username, fullname, mobile, role, active, regat
             FROM account
             WHERE 1=1"""
    params = []

    if acctno:
        sql += " AND acctno = %s"
        params.append(acctno)
    if username:
        sql += " AND username LIKE %s"
        params.append("%" + username + "%")
    if fullname:
        sql += " AND fullname LIKE %s"
        params.append("%" + fullname + "%")
    if mobile:
        sql += " AND mobile LIKE %s"
        params.append("%" + mobile + "%")

#from-changed
    if role:
        sql += " AND role = %s"
        params.append(role)
    if active in (0, 1):
        sql += " AND active = %s"
        params.append(active)
#to-changed
    sql += " ORDER BY username, acctno"

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        return cur.fetchall()
    finally:
        cur.close()
        conn.close()


def show_accounts(rows):
    if not rows:
        print("No accounts matched your search.")
        return
    print(f"{'Ref':<8}{'Username':<22}{'Full name':<24}{'Mobile':<14}{'Role':<9}{'Act':<5}Registered")
    for acctno, username, fullname, mobile, role, active, regat in rows:
        print(f"{acctno:<8}{username:<22}{fullname:<24}{(mobile or '-'):<14}{role:<9}{active:<5}{regat}")


def get_account(acctno):
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(
            """SELECT acctno, username, fullname, mobile, role, active, regat, revno
               FROM account WHERE acctno = %s""",
            (acctno,),
        )
        return cur.fetchone()
    finally:
        cur.close()
        conn.close()


# Retrieve (view one account) and Staff search ----------------------------------
#from-changed

def is_staff(user):
    return user["role"] in ("Staff", "Both")


def count_by_role(acctno):
    """How many saved records point at this account, split by reason."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """SELECT
                 (SELECT COUNT(*) FROM report   WHERE acctno   = %s),
                 (SELECT COUNT(*) FROM report   WHERE reviewby = %s),
                 (SELECT COUNT(*) FROM incident WHERE openedby = %s),
                 (SELECT COUNT(*) FROM monitor  WHERE staffno  = %s)""",
            (acctno, acctno, acctno, acctno),
        )
        return cur.fetchone()
    finally:
        cur.close()
        conn.close()


def show_account_details(acctno):
    """Load one account: saved values plus operational references.
    Never shows the password or the saved hash."""
    a = get_account(acctno)
    if not a:
        print("No account with that reference.")
        return
    reported, reviewed, opened, monitored = count_by_role(acctno)
    print(f"\n--- Account {a['acctno']} ---")
    print(f"Username:    {a['username']}")
    print(f"Full name:   {a['fullname']}")
    print(f"Mobile:      {a['mobile'] or '-'}")
    print(f"Role:        {a['role']}")
    print(f"Status:      {'Active' if a['active'] == 1 else 'Inactive'}")
    print(f"Registered:  {a['regat']}")
    print(f"Revision:    {a['revno']}")
    print("References to this account:")
    print(f"  Reports submitted:      {reported}")
    print(f"  Reports reviewed:       {reviewed}")
    print(f"  Incidents opened:       {opened}")
    print(f"  Observations recorded:  {monitored}")


def search_flow(current_user):
    """Account listing: Staff only, with role/activation filters,
    and the option to open one result."""
    if not is_staff(current_user):
        print("Only Staff can search the account listing.")
        return

    print("\n--- Search accounts ---")
    print("Leave a field blank to skip it.")
    acctno = input("Reference: ").strip() or None
    username = input("Username contains: ").strip() or None
    fullname = input("Full name contains: ").strip() or None
    mobile = input("Mobile contains: ").strip() or None

    role_choice = choose("Role filter:", ["All", "Citizen", "Staff", "Both"])
    status_choice = choose("Activation filter:", ["All", "Active", "Inactive"])
    role = None if role_choice == "All" else role_choice
    active = {"All": None, "Active": 1, "Inactive": 0}[status_choice]

    rows = search_accounts(acctno, username, fullname, mobile, role, active)
    show_accounts(rows)

    if rows:
        ref = input("Type a reference from the list to open it (blank to skip): ").strip()
        if ref:
            show_account_details(ref)


def view_flow(current_user):
    print("\n--- View account ---")
    acctno = input("Account reference: ").strip()
    if not is_staff(current_user) and acctno != current_user["acctno"]:
        print("You can only view your own account.")
        return
    show_account_details(acctno)

#to-changed

# Create account -------------------------------------------------

def next_acctno(cur):
    cur.execute("SELECT MAX(acctno) FROM account")
    last = cur.fetchone()[0]          # for example 'AC034'
    number = int(last[2:]) + 1 if last else 1
    return f"AC{number:03d}"


def create_account(username, fullname, password, mobile=None, role="Citizen"):
    if not username.strip() or not fullname.strip():
        return "Username and full name are required."
    if len(username) > 40 or len(fullname) > 100:
        return "A value is too long (username 40, full name 100)."
    if mobile and len(mobile) > 24:
        return "Mobile is too long (24 characters at most)."
    if not password.strip():
        return "The password cannot be empty."

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT 1 FROM account WHERE username = %s", (username,))
        if cur.fetchone():
            return "That username is already taken."

        acctno = next_acctno(cur)
        cur.execute(
            """INSERT INTO account
               (acctno, username, passhash, fullname, mobile, regat, role)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (acctno, username, hash_password(password), fullname,
             mobile or None, datetime.now(), role),
        )
        conn.commit()
        return f"Account created with reference {acctno}."
    except Exception as e:
        conn.rollback()
        return f"Could not save: {e}"
    finally:
        cur.close()
        conn.close()

#from-changed
def create_flow(current_user):
    print("\n--- Create account ---")
    staff = is_staff(current_user)

    # Step 1: search before creating (reference, username, full name or mobile)
    print("Step 1: check whether this person already has an account.")
    print("Search by any of these (leave all blank to skip):")
    s_acct = input("  Reference: ").strip() or None
    s_user = input("  Username contains: ").strip() or None
    s_name = input("  Full name contains: ").strip() or None
    s_mobile = input("  Mobile contains: ").strip() or None

    confirmed = False
    if s_acct or s_user or s_name or s_mobile:
        found = search_accounts(s_acct, s_user, s_name, s_mobile)
        if found:
            if staff:
                print("Existing accounts that match:")
                show_accounts(found)
            else:
                print(f"{len(found)} matching account(s) already exist.")
            if input("Create a new account anyway? (y/n): ").strip().lower() != "y":
                print("Cancelled.")
                return
            confirmed = True
        else:
            print("No existing account matches. Continuing.")

    # Step 2: the new account's details
    print("\nStep 2: enter the new account's details.")
    fullname = input("Full name: ").strip()

    # similar names prompt inspection, never an automatic merge
    already_checked = confirmed and s_name and s_name.lower() == fullname.lower()
    if fullname and not already_checked:
        similar = search_accounts(fullname=fullname)
        if similar:
            if staff:
                print("Similar accounts already exist:")
                show_accounts(similar)
            else:
                print("An account with a similar name already exists.")
            again = input("Create a new account anyway? (y/n): ").strip().lower()
            if again != "y":
                print("Cancelled.")
                return

    username = input("Username: ").strip()
    mobile = input("Mobile (optional, press Enter to skip): ").strip() or None
    password = ask_new_password()
#to-changed

    # only Staff or Both users may assign an elevated role
    role = "Citizen"
    if current_user["role"] in ("Staff", "Both"):
        role = choose("Role for the new account:", ["Citizen", "Staff", "Both"])

    print(create_account(username, fullname, password, mobile, role))


# Update and change password -----------------------------------------------------------------


def update_account(acctno, revno, username, fullname, mobile, role, active):
    if not username.strip() or not fullname.strip():
        return "Username and full name are required."
    if len(username) > 40 or len(fullname) > 100:
        return "A value is too long (username 40, full name 100)."
    if mobile and len(mobile) > 24:
        return "Mobile is too long (24 characters at most)."

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT 1 FROM account WHERE username = %s AND acctno <> %s",
            (username, acctno),
        )
        if cur.fetchone():
            return "That username is already used by another account."

        cur.execute(
            """UPDATE account
               SET username = %s, fullname = %s, mobile = %s,
                   role = %s, active = %s, revno = revno + 1
               WHERE acctno = %s AND revno = %s""",
            (username, fullname, mobile, role, active, acctno, revno),
        )
        if cur.rowcount == 0:
            conn.rollback()
            return "Someone else saved this account first. Please reload it and try again."
        conn.commit()
        return "Account updated."
    except Exception as e:
        conn.rollback()
        return f"Could not save: {e}"
    finally:
        cur.close()
        conn.close()


def update_flow(current_user):
    print("\n--- Edit account ---")
    acctno = input("Account reference to edit: ").strip()
    acct = get_account(acctno)
    if not acct:
        print("No account with that reference.")
        return

    is_staff = current_user["role"] in ("Staff", "Both")
    if not is_staff and acctno != current_user["acctno"]:
        print("You can only edit your own account.")
        return

    print(f"Editing {acct['acctno']}. Press Enter to keep the current value.")
    username = input(f"Username [{acct['username']}]: ").strip() or acct["username"]
    fullname = input(f"Full name [{acct['fullname']}]: ").strip() or acct["fullname"]
    m = input(f"Mobile [{acct['mobile'] or '-'}] (type - to clear): ").strip()
    mobile = acct["mobile"] if m == "" else (None if m == "-" else m)

    role, active = acct["role"], acct["active"]
    if is_staff:
        if input("Change role or activation? (y/n): ").strip().lower() == "y":
            role = choose("Role:", ["Citizen", "Staff", "Both"])
            status = choose("Status:", ["Active", "Inactive"])
            active = 1 if status == "Active" else 0

    print(update_account(acctno, acct["revno"], username, fullname, mobile, role, active))


def change_password_flow(current_user):
    print("\n--- Change password ---")
    acctno = input("Account reference: ").strip()
    acct = get_account(acctno)
    if not acct:
        print("No account with that reference.")
        return

    is_staff = current_user["role"] in ("Staff", "Both")
    if not is_staff and acctno != current_user["acctno"]:
        print("You can only change your own password.")
        return

    password = ask_new_password("New password: ")

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """UPDATE account SET passhash = %s, revno = revno + 1
               WHERE acctno = %s AND revno = %s""",
            (hash_password(password), acctno, acct["revno"]),
        )
        if cur.rowcount == 0:
            conn.rollback()
            print("The account changed meanwhile. Please reload and try again.")
        else:
            conn.commit()
            print("Password changed.")
    except Exception as e:
        conn.rollback()
        print(f"Could not save: {e}")
    finally:
        cur.close()
        conn.close()

# Delete or inactivate----------------------------------------------------------------

def count_references(acctno):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """SELECT
                 (SELECT COUNT(*) FROM report   WHERE acctno   = %s) +
                 (SELECT COUNT(*) FROM report   WHERE reviewby = %s) +
                 (SELECT COUNT(*) FROM incident WHERE openedby = %s) +
                 (SELECT COUNT(*) FROM monitor  WHERE staffno  = %s)""",
            (acctno, acctno, acctno, acctno),
        )
        return cur.fetchone()[0]
    finally:
        cur.close()
        conn.close()


def delete_flow(current_user):
    print("\n--- Delete or inactivate account ---")
    if current_user["role"] not in ("Staff", "Both"):
        print("Only Staff can delete or inactivate accounts.")
        return

    acctno = input("Account reference: ").strip()
    acct = get_account(acctno)
    if not acct:
        print("No account with that reference.")
        return
    if acctno == current_user["acctno"]:
        print("You cannot delete or inactivate the account you are logged in with.")
        return

    refs = count_references(acctno)

    if refs == 0:
        confirm = input(f"Delete erroneous account {acctno}? Type the reference to confirm: ").strip()
        if confirm != acctno:
            print("Cancelled.")
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("DELETE FROM account WHERE acctno = %s AND revno = %s",
                        (acctno, acct["revno"]))
            if cur.rowcount == 0:
                conn.rollback()
                print("The account changed meanwhile. Please reload and try again.")
            else:
                conn.commit()
                print("Account deleted.")
        except Exception as e:
            conn.rollback()
            print(f"Could not delete: {e}")
        finally:
            cur.close()
            conn.close()
        return

    print(f"Cannot delete: {refs} saved record(s) refer to this account.")
    if acct["active"] == 1:
        if input("Inactivate it instead? (y/n): ").strip().lower() == "y":
            conn = get_connection()
            cur = conn.cursor()
            try:
                cur.execute(
                    """UPDATE account SET active = 0, revno = revno + 1
                       WHERE acctno = %s AND revno = %s""",
                    (acctno, acct["revno"]),
                )
                conn.commit()
                print("Account inactivated." if cur.rowcount else "Reload and try again.")
            finally:
                cur.close()
                conn.close()
    else:
        print("This account is already inactive.")


# Report 1: Citizen Submission Participation ---------------------------------------------------------------------


def report_1(start, end, acctno=None, name=None, active=None, review=None, minimum=0):
    next_day = end + timedelta(days=1)  # includes the whole final day

    params = [start, next_day]
    review_clause = ""
    if review:
        review_clause = " AND r.review = %s"  # goes in the JOIN, not the WHERE
        params.append(review)

    params.append(next_day)  # for the registration date check

    where = ""
    if acctno:
        where += " AND a.acctno = %s"
        params.append(acctno)
    if name:
        where += " AND a.fullname LIKE %s"
        params.append("%" + name + "%")
    if active in (0, 1):
        where += " AND a.active = %s"
        params.append(active)

    params.append(minimum)

    sql = f"""
        SELECT a.acctno, a.fullname, a.role, a.active,
               COUNT(r.reportno) AS submissions,
               COUNT(DISTINCT r.locno) AS locations
        FROM account a
        LEFT JOIN report r
               ON r.acctno = a.acctno
              AND r.sentat >= %s AND r.sentat < %s{review_clause}
        WHERE a.role IN ('Citizen', 'Both')
          AND a.regat < %s{where}
        GROUP BY a.acctno, a.fullname, a.role, a.active
        HAVING COUNT(r.reportno) >= %s
        ORDER BY submissions DESC, a.acctno
    """

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        return cur.fetchall()
    finally:
        cur.close()
        conn.close()


def report_1_flow():
    print("\n=== Report 1: Citizen Submission Participation (Member 1) ===")

    while True:
        start = parse_date(input("Start date (YYYY-MM-DD): "))
        end = parse_date(input("End date (YYYY-MM-DD): "))
        if not start or not end:
            print("Invalid date. Use the format YYYY-MM-DD.")
            continue
        if start > end:
            print("The start date must not be after the end date.")
            continue
        break

    acctno = input("Account reference (blank = all): ").strip() or None
    name = input("Name contains (blank = all): ").strip() or None

    act = choose("Activation:", ["All", "Active", "Inactive"])
    active = {"All": None, "Active": 1, "Inactive": 0}[act]

    rev = choose("Review status of counted reports:", ["All", "Pending", "Accepted", "Rejected"])
    review = None if rev == "All" else rev

    while True:
        raw = input("Minimum submission count (0 or more): ").strip()
        if raw.isdigit():
            minimum = int(raw)
            break
        print("Enter a whole number, 0 or more.")

    rows = report_1(start, end, acctno, name, active, review, minimum)

    print("\nReport: Citizen Submission Participation | Member 1")
    print(f"Dates: {start.date()} to {end.date()} (inclusive) | Date basis: submission time")
    print(f"Filters: account={acctno or 'All'}, name={name or 'All'}, "
          f"activation={act}, review={rev} | Minimum: {minimum}")

    if not rows:
        print("No results for these selections.")
        return

    print(f"\n{'Ref':<8}{'Full name':<26}{'Role':<9}{'Act':<5}{'Submissions':<13}Locations")
    for a, f, r, ac, s, l in rows:
        print(f"{a:<8}{f:<26}{r:<9}{ac:<5}{s:<13}{l}")
