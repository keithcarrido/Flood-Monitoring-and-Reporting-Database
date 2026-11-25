from database import create_connection


def login(connection):
    print("! Login not implemented yet.")
    return True


def main():
    connection = create_connection()
    if connection is None:
        print("Unable to connect to the database. Check your .env settings and MySQL server.")
        return

    current_user = None

    try:
        while True:
            if current_user is None:
                print("\n=== Flood Reporting and Monitoring System ===")
                print("1. Login")
                print("0. Exit")

                try:
                    choice = input("Select an option: ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("\nExiting...")
                    break

                if choice == "1":
                    current_user = login(connection)
                elif choice == "0":
                    print("Goodbye!")
                    break
                else:
                    print("Invalid choice. Please enter 0 or 1.")
            else:
                print("\n=== Flood Reporting and Monitoring System ===")
                print("1. Accounts")
                print("2. Locations")
                print("3. Incidents")
                print("4. Reports")
                print("5. Monitors")
                print("6. Road Checks")
                print("0. Exit")

                try:
                    choice = input("Select an option: ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("\nExiting...")
                    break

                match choice:
                    case "1":
                        print("Not implemented yet.")
                    case "2":
                        print("Not implemented yet.")
                    case "3":
                        print("Not implemented yet.")
                    case "4":
                        print("Not implemented yet.")
                    case "5":
                        print("Not implemented yet.")
                    case "6":
                        print("Not implemented yet.")
                    case "0":
                        print("Goodbye!")
                        break
                    case _:
                        print("Invalid choice. Please enter a number from 0 to 6.")
    finally:
        if connection.is_connected():
            connection.close()


if __name__ == "__main__":
    main()
