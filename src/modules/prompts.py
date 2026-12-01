from datetime import datetime

from mysql.connector import Error as DatabaseError
import pwinput

from modules.display import DATE_FORMAT, format_value, print_table
from modules.validate import RuleViolation, is_meaningful_text

CANCEL_WORD = "/c"
CLEAR_WORD = "-"
DATETIME_FORMATS = ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S")


class InputCancelled(Exception):
    pass


# --------------------------------------------------------------------------
# Menus and selections
# --------------------------------------------------------------------------

def choose_menu_option(options):
    valid_keys = []
    for key, label in options:
        print(f"  {key}. {label}")
        valid_keys.append(key)

    valid_list = ", ".join(valid_keys)
    while True:
        choice = input("Select an option: ").strip()
        if choice in valid_keys:
            return choice
        print(f"  Invalid choice. Please enter one of: {valid_list}.")


def select_row(rows, columns, noun):
    print_table(rows, columns, numbered=True)
    while True:
        raw = input(f"Enter the # of the {noun} to select (Enter to go back): ").strip()
        if raw == "":
            return None
        if raw.lower() == CANCEL_WORD:
            raise InputCancelled
        if raw.isascii() and raw.isdigit() and 1 <= int(raw) <= len(rows):
            return rows[int(raw) - 1]
        print(f"  Please enter a number from 1 to {len(rows)}, or press Enter to go back.")


def confirm(question):
    while True:
        answer = input(f"{question} (y/n): ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no", ""):
            return False
        print("  Please answer y or n.")


def run_action(action, *args):
    try:
        action(*args)
    except InputCancelled:
        print("  Cancelled. Nothing was saved.")
    except RuleViolation as problem:
        print(f"  ! {problem}")
    except DatabaseError as problem:
        print(f"  ! Database error: {problem}")


# --------------------------------------------------------------------------
# Typed prompts
# --------------------------------------------------------------------------

def _ask(prompt):
    raw = input(prompt).strip()
    if raw.lower() == CANCEL_WORD:
        raise InputCancelled
    return raw


def _build_prompt(label, default, required, hint=""):
    prompt = label
    if hint:
        prompt += f" ({hint})"
    if default is not None:
        prompt += f" [Enter = {format_value(default)}]"
    elif not required:
        prompt += " [optional, Enter to leave blank]"
    prompt += ": "
    return prompt


def prompt_text(label, max_length, required=True, default=None, allow_clear=False):
    hint = f"'{CLEAR_WORD}' clears it" if allow_clear else ""
    prompt = _build_prompt(label, default, required, hint)
    while True:
        raw = _ask(prompt)
        if raw == "":
            if default is not None or not required:
                return default
            print("  This value is required.")
            continue
        if raw == CLEAR_WORD and allow_clear:
            return None
        if len(raw) > max_length:
            print(f"  Too long: at most {max_length} characters (you typed {len(raw)}).")
            continue
        if not is_meaningful_text(raw):
            print("  Please enter meaningful text (letters or digits).")
            continue
        return raw


def prompt_int(label, minimum=0, maximum=None, required=True, default=None):
    range_hint = f"whole number >= {minimum}" if maximum is None else f"whole number {minimum}-{maximum}"
    prompt = _build_prompt(label, default, required, range_hint)
    while True:
        raw = _ask(prompt)
        if raw == "":
            if default is not None or not required:
                return default
            print("  This value is required.")
            continue
        if not (raw.isascii() and raw.isdigit()):
            print("  Please enter a whole number without signs or decimals.")
            continue
        number = int(raw)
        if number < minimum or (maximum is not None and number > maximum):
            print(f"  Please enter a {range_hint}.")
            continue
        return number


def prompt_choice(label, options, default=None, allow_all=False):
    labels = list(options)
    print(f"{label}:")
    if allow_all:
        print("  0. All (no restriction)")
    for number, option in enumerate(labels, start=1):
        print(f"  {number}. {option} - {options[option]}")

    lowest = 0 if allow_all else 1
    prompt = _build_prompt("Choose a number", "All" if allow_all else default, required=True)
    while True:
        raw = _ask(prompt)
        if raw == "" and allow_all:
            return None
        if raw == "" and default is not None:
            return default
        if raw.isascii() and raw.isdigit() and lowest <= int(raw) <= len(labels):
            return None if int(raw) == 0 else labels[int(raw) - 1]
        print(f"  Invalid selection. Enter a number from {lowest} to {len(labels)}.")


def parse_datetime(text):
    if text.lower() == "now":
        return datetime.now().replace(microsecond=0)
    for pattern in DATETIME_FORMATS:
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            pass
    return None


def prompt_datetime(label, required=True, default=None, allow_future=False):
    prompt = _build_prompt(label, default, required, "YYYY-MM-DD HH:MM or 'now'")
    while True:
        raw = _ask(prompt)
        if raw == "":
            if default == "now":
                return parse_datetime("now")
            if default is not None or not required:
                return default
            print("  This value is required.")
            continue
        moment = parse_datetime(raw)
        if moment is None:
            print("  Invalid timestamp. Use YYYY-MM-DD HH:MM, e.g. 2025-07-14 08:30.")
            continue
        if not allow_future and moment > datetime.now():
            print("  Actual times cannot be in the future.")
            continue
        return moment


def prompt_date(label, required=True, default=None):
    prompt = _build_prompt(label, default, required, "YYYY-MM-DD")
    while True:
        raw = _ask(prompt)
        if raw == "":
            if default is not None or not required:
                return default
            print("  This value is required.")
            continue
        try:
            return datetime.strptime(raw, DATE_FORMAT).date()
        except ValueError:
            print("  Invalid date. Use YYYY-MM-DD, e.g. 2025-12-31.")


def prompt_date_range(from_label, to_label):
    while True:
        start = prompt_date(from_label, required=False)
        end = prompt_date(to_label, required=False)
        if start and end and start > end:
            print("  The start date must be no later than the end date.")
            continue
        return start, end


def prompt_password(prompt="Password: ", mask="*"):
    return pwinput.pwinput(prompt=prompt, mask=mask)

