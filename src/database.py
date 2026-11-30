from contextlib import contextmanager
from datetime import timedelta
import os

import mysql.connector
from mysql.connector import Error

try:
    from dotenv import load_dotenv

    _ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(_ENV_PATH):
        load_dotenv(_ENV_PATH, override=True)
    else:
        load_dotenv(override=True)
except ImportError:
    pass


def create_connection():
    try:
        return mysql.connector.connect(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", "3306")),
            user=os.getenv("DB_USER", "root"),
            password=os.getenv("DB_PASSWORD", ""),
            database=os.getenv("DB_NAME", "G05_floodmon"),
            # Each plain read sees the latest saved data from other users.
            # Saves still group their statements with transaction() below.
            autocommit=True,
        )
    except Error as e:
        print(f"The error '{e}' occurred")
        return None


def fetch_all(connection, query, params=()):
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        cursor.close()


def fetch_one(connection, query, params=()):
    rows = fetch_all(connection, query, params)
    return rows[0] if rows else None


@contextmanager
def transaction(connection):
    if connection.in_transaction:
        # Safety net: end anything left open so we start from the latest saved data.
        connection.commit()
    connection.start_transaction()
    cursor = connection.cursor(dictionary=True)
    try:
        yield cursor
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        cursor.close()


# Wrap text as '%text%' for SQL LIKE contains searches, escaping literal % and _.
def like_pattern(text):
    if not text:
        return None
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


# Exclusive next-day upper bound so an inclusive end date covers the full final day.
def day_after(day):
    return day + timedelta(days=1) if day else None
