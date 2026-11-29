from datetime import date, datetime
from decimal import Decimal

DATE_FORMAT = "%Y-%m-%d"
MAX_CELL_WIDTH = 40


def format_value(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.strftime(DATE_FORMAT)
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    return str(value)


def print_header(title):
    line = "=" * (len(title) + 8)
    print(f"\n{line}")
    print(f"=== {title} ===")
    print(line)


def print_fields(pairs):
    widest_label = 0
    for label, value in pairs:
        if len(label) > widest_label:
            widest_label = len(label)

    for label, value in pairs:
        padded_label = label.ljust(widest_label)
        print(f"  {padded_label} : {format_value(value)}")


def _truncate(text):
    if len(text) <= MAX_CELL_WIDTH:
        return text
    return text[: MAX_CELL_WIDTH - 3] + "..."


def _is_numeric(value):
    return isinstance(value, (int, float, Decimal)) and not isinstance(value, bool)


def print_table(rows, columns, numbered=False):
    # 1. Build headers and track which columns only contain numbers.
    headers = []
    numeric_cols = []
    for header, key in columns:
        headers.append(header)
        numeric_cols.append(True)

    # 2. Extract and format each cell value.
    body = []
    for row in rows:
        cells = []
        for i in range(len(columns)):
            header, key = columns[i]
            if callable(key):
                raw = key(row)
            else:
                raw = row.get(key)

            if raw is not None and not _is_numeric(raw):
                numeric_cols[i] = False

            cells.append(_truncate(format_value(raw)))
        body.append(cells)

    # 3. Prepend row numbers (#) if requested.
    if numbered:
        headers = ["#"] + headers
        numeric_cols = [True] + numeric_cols
        for row_num in range(len(body)):
            body[row_num] = [str(row_num + 1)] + body[row_num]

    # 4. Find the widest text in each column.
    widths = []
    for header in headers:
        widths.append(len(header))

    for cells in body:
        for i in range(len(cells)):
            if len(cells[i]) > widths[i]:
                widths[i] = len(cells[i])

    # 5. Print the header row.
    header_line = "  "
    for i in range(len(headers)):
        if i > 0:
            header_line += "  |  "
        header_line += headers[i].ljust(widths[i])
    print(header_line)

    # 6. Print the divider line.
    divider_line = "  "
    for i in range(len(widths)):
        if i > 0:
            divider_line += "--+--"
        divider_line += "-" * widths[i]
    print(divider_line)

    # 7. Print each data row (right-align numbers, left-align text).
    for cells in body:
        row_line = "  "
        for i in range(len(cells)):
            if i > 0:
                row_line += "  |  "
            if numeric_cols[i]:
                row_line += cells[i].rjust(widths[i])
            else:
                row_line += cells[i].ljust(widths[i])
        print(row_line)
