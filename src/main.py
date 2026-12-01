from database import create_connection
from modules.accounts.menu import run_account_menu, run_registration
from modules.auth import ACTIVE, get_session_account, is_staff, login
from modules.locations.location import run_location_menu
from modules.monitoring.monitor import run_monitor_menu
from modules.reports.menu import run_report_menu


def _build_main_menu(current_user):
    if is_staff(current_user):
        return [
            ("1", "Accounts"),
            ("2", "Locations (includes Incidents, Road Assessments & Report 2)"),
            ("3", "Citizen Reports"),
            ("4", "Monitoring Observations"),
            ("5", "Sign Out"),
            ("0", "Exit"),
        ]
    # Citizen-only menu: citizen report workflows + read-only location browsing
    return [
        ("1", "Citizen Reports"),
        ("2", "Locations (browse only)"),
        ("3", "My Account"),
        ("4", "Sign Out"),
        ("0", "Exit"),
    ]


def main():
    connection = create_connection()
    if connection is None:
        print("We're unable to connect right now. Please try again later.")
        return

    current_user = None

    try:
        while True:
            if current_user is None:
                print("\n=== Flood Reporting and Monitoring System ===")
                print("1. Login")
                print("2. Register as a new Citizen")
                print("0. Exit")

                try:
                    choice = input("Select an option: ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("\nGoodbye!")
                    break

                try:
                    if choice == "1":
                        current_user = login(connection)
                    elif choice == "2":
                        run_registration(connection)
                    elif choice == "0":
                        print("Goodbye!")
                        break
                    else:
                        print("Invalid choice. Please enter 0, 1 or 2.")
                except (EOFError, KeyboardInterrupt):
                    print("\nGoodbye!")
                    break
            else:
                # Reload session account so mid-session role/activation changes apply immediately.
                refreshed = get_session_account(connection, current_user["acctno"])
                if refreshed is None or refreshed["active"] != ACTIVE:
                    print("\nYour account is no longer active, so you have been signed out. Please contact your administrator for help.")
                    current_user = None
                    continue
                current_user = refreshed

                print("\n=== Flood Reporting and Monitoring System ===")
                print(f"Signed in as {current_user['fullname']} ({current_user['role']})")
                options = _build_main_menu(current_user)
                for key, label in options:
                    print(f"{key}. {label}")

                try:
                    choice = input("Select an option: ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("\nGoodbye!")
                    break

                try:
                    if is_staff(current_user):
                        match choice:
                            case "1":
                                run_account_menu(connection, current_user)
                            case "2":
                                run_location_menu(connection, current_user)
                            case "3":
                                run_report_menu(connection, current_user)
                            case "4":
                                run_monitor_menu(connection, current_user)
                            case "5":
                                print("You have been signed out.")
                                current_user = None
                            case "0":
                                print("Goodbye!")
                                break
                            case _:
                                print("Invalid choice. Please enter a number from 0 to 5.")
                    else:
                        match choice:
                            case "1":
                                run_report_menu(connection, current_user)
                            case "2":
                                run_location_menu(connection, current_user)
                            case "3":
                                run_account_menu(connection, current_user)
                            case "4":
                                print("You have been signed out.")
                                current_user = None
                            case "0":
                                print("Goodbye!")
                                break
                            case _:
                                print("Invalid choice. Please enter a number from 0 to 4.")
                except (EOFError, KeyboardInterrupt):
                    print("\nGoodbye!")
                    break
    finally:
        if connection.is_connected():
            connection.close()


if __name__ == "__main__":
    main()
