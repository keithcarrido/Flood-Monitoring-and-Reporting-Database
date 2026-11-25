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
    connection = None
    try:
        connection = mysql.connector.connect(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", "3306")),
            user=os.getenv("DB_USER", "root"),
            password=os.getenv("DB_PASSWORD", ""),
            database=os.getenv("DB_NAME", "G05_floodmon"),
        )
    except Error as e:
        print(f"The error '{e}' occurred")
    return connection


def execute_query(connection, query, values=None):
    cursor = connection.cursor()
    try:
        if values is not None:
            cursor.execute(query, values)
        else:
            cursor.execute(query)
        connection.commit()
        return cursor.rowcount
    except Error as e:
        print(f"The error '{e}' occurred")
        try:
            connection.rollback()
        except Error:
            pass
        return None
    finally:
        cursor.close()


def fetch_query(connection, query, values=None):
    cursor = connection.cursor(dictionary=True)
    try:
        if values is not None:
            cursor.execute(query, values)
        else:
            cursor.execute(query)
        return cursor.fetchall()
    except Error as e:
        print(f"The error '{e}' occurred")
        return []
    finally:
        cursor.close()


def fetch_one(connection, query, values=None):
    cursor = connection.cursor(dictionary=True)
    try:
        if values is not None:
            cursor.execute(query, values)
        else:
            cursor.execute(query)
        return cursor.fetchone()
    except Error as e:
        print(f"The error '{e}' occurred")
        return None
    finally:
        cursor.close()
