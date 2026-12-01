from database import fetch_one
from modules.accounts.security import verify_password
from modules.enum import Role
from modules.prompts import prompt_password
from modules.validate import RuleViolation

ACTIVE = 1
MAX_ATTEMPTS = 3
STAFF_ROLES = (Role.STAFF, Role.BOTH)
CITIZEN_ROLES = (Role.CITIZEN, Role.BOTH)


def login(connection):
    for attempt in range(MAX_ATTEMPTS):
        try:
            username = input("Username (blank to cancel): ").strip()
            if not username:
                return None
            password = prompt_password("Password: ", mask="*")
        except (EOFError, KeyboardInterrupt):
            print()
            return None

        if not password:
            if attempt < MAX_ATTEMPTS - 1:
                print("Password is required. Please try again.")
            else:
                print("Password is required.")
            continue

        user = fetch_one(
            connection,
            """
            SELECT acctno, username, passhash, fullname, role, active, regat
            FROM account
            WHERE username = %s
            """,
            (username,),
        )
        if user is None or not verify_password(password, user["passhash"]):
            if attempt < MAX_ATTEMPTS - 1:
                print("Invalid username or password. Please try again.")
            else:
                print("Invalid username or password.")
            continue
        if user["active"] != ACTIVE:
            print("This account is inactive and cannot sign in.")
            return None

        del user["passhash"]  # never keep the saved hash in the signed-in session
        print(f"Welcome, {user['fullname']}!")
        return user

    print("Too many failed attempts. Returning to the main menu.")
    return None


def get_session_account(connection, acctno):
    query = """
        SELECT acctno, username, fullname, role, active, regat
        FROM account
        WHERE acctno = %s
    """
    return fetch_one(connection, query, (acctno,))


def is_staff(user):
    return bool(user and user.get("active") == ACTIVE and user.get("role") in STAFF_ROLES)


def is_citizen(user):
    return bool(user and user.get("active") == ACTIVE and user.get("role") in CITIZEN_ROLES)

def require_role(connection, current_user, allowed_roles, action_label="perform this action"):
    if not current_user or not current_user.get("acctno"):
        raise RuleViolation(f"Sign in is required to {action_label}.")
    fresh = get_session_account(connection, current_user["acctno"])
    if fresh is None:
        raise RuleViolation("Your account no longer exists. Please sign in again.")
    if fresh["active"] != ACTIVE:
        raise RuleViolation(f"Account {fresh['acctno']} is inactive and cannot {action_label}.")
    if fresh["role"] not in allowed_roles:
        allowed = " or ".join(allowed_roles)
        raise RuleViolation(
            f"Account {fresh['acctno']} has role '{fresh['role']}'; only {allowed} accounts can {action_label}."
        )
    return fresh


def require_staff(connection, current_user, action_label="perform this action"):
    return require_role(connection, current_user, STAFF_ROLES, action_label)


def require_citizen(connection, current_user, action_label="perform this action"):
    return require_role(connection, current_user, CITIZEN_ROLES, action_label)
