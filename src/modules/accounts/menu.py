
from modules.accounts.account import (
    choose, search_flow, view_flow, create_flow, update_flow,
    change_password_flow, delete_flow, report_1_flow,
)


def run_account_menu(connection, current_user):
    """Account area. The connection argument is not used: this module opens
    its own short-lived connections so it never closes the app's shared one."""
    is_staff = current_user["role"] in ("Staff", "Both")

    if is_staff:
        options = ["Search accounts", "View account", "Create account",
                   "Edit account", "Change password",
                   "Delete / inactivate account", "Report 1", "Back"]
    else:
        options = ["View my account", "Edit my account", "Change password", "Back"]

    while True:
        choice = choose("\nAccounts:", options)
        if choice == "Search accounts":
            search_flow(current_user)
        elif choice in ("View account", "View my account"):
            view_flow(current_user)
        elif choice == "Create account":
            create_flow(current_user)
        elif choice in ("Edit account", "Edit my account"):
            update_flow(current_user)
        elif choice == "Change password":
            change_password_flow(current_user)
        elif choice == "Delete / inactivate account":
            delete_flow(current_user)
        elif choice == "Report 1":
            report_1_flow()
        else:
            return


def run_registration(connection=None):
    """Self-registration from the login screen: always a Citizen account."""
    create_flow({"acctno": None, "username": None, "role": "Citizen"})
