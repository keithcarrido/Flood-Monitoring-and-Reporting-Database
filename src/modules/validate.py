class RuleViolation(Exception):
    pass


class StaleRecordError(RuleViolation):
    def __init__(self, record_label):
        super().__init__(
            f"{record_label} was changed by another user after you loaded it. "
            "Nothing was saved. Reload the record and try again."
        )


def is_meaningful_text(text):
    if not isinstance(text, str):
        return False
    for ch in text:
        if ch.isalnum():
            return True
    return False


def validate_required_text(value, label, max_length):
    if not isinstance(value, str):
        raise RuleViolation(f"{label} is required.")
    cleaned = value.strip()
    if not cleaned or not is_meaningful_text(cleaned):
        raise RuleViolation(f"{label} must contain meaningful text (letters or digits).")
    if len(cleaned) > max_length:
        raise RuleViolation(f"{label} must be at most {max_length} characters.")
    return cleaned


def validate_optional_text(value, label, max_length):
    if value is None:
        return None
    if not isinstance(value, str):
        raise RuleViolation(f"{label} must be text.")
    cleaned = value.strip()
    if not cleaned:
        return None
    if not is_meaningful_text(cleaned):
        raise RuleViolation(f"{label} must contain meaningful text (letters or digits) when supplied.")
    if len(cleaned) > max_length:
        raise RuleViolation(f"{label} must be at most {max_length} characters.")
    return cleaned


def validate_int_range(value, label, minimum=0, maximum=None):
    if isinstance(value, bool) or not isinstance(value, int):
        raise RuleViolation(f"{label} must be a whole number.")
    if value < minimum or (maximum is not None and value > maximum):
        bound = f">= {minimum}" if maximum is None else f"between {minimum} and {maximum}"
        raise RuleViolation(f"{label} must be a whole number {bound}.")
    return value

