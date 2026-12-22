"""Deliberately unsafe scanner fixtures, never imported by the application."""
import subprocess


def process_arguments(command, flag):
    # ruleid: ubuncast-python-shell
    subprocess.run(command, shell=True)
    # ruleid: ubuncast-python-shell
    subprocess.Popen(command, shell=flag)
    # ok: ubuncast-python-shell
    subprocess.run(["ffmpeg", "-version"], shell=False)


def database_values(connection):
    value = input()
    # ruleid: ubuncast-python-sql-interpolation
    connection.execute(f"SELECT * FROM events WHERE title = '{value}'")
    # ruleid: ubuncast-python-sql-interpolation
    connection.execute("SELECT * FROM events WHERE title = '%s'" % value)
    # ok: ubuncast-python-sql-interpolation
    connection.execute("SELECT * FROM events WHERE title = ?", (value,))


def database_identifiers(connection):
    table = "events"
    # ok: ubuncast-python-sql-interpolation
    connection.execute(f"SELECT COUNT(*) FROM {table}")


def dynamic_code(text):
    # ruleid: ubuncast-python-dynamic-code
    eval(text)
    # ruleid: ubuncast-python-dynamic-code
    exec(text)
