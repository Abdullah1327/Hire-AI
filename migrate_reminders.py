"""
migrate_reminders.py
Adds the new 'deadline' and 'snooze_until' columns to the existing
'reminders' table in the SQLite database.

Run once from the project root:
    python migrate_reminders.py
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "hr_system.db")


def column_exists(cursor, table: str, column: str) -> bool:
    cursor.execute(f"PRAGMA table_info({table})")
    return any(row[1] == column for row in cursor.fetchall())


def run_migration():
    print(f"[Migration] Connecting to: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    cur  = conn.cursor()

    changes = 0

    # 1. Add 'deadline' column (nullable DateTime → stored as TEXT in SQLite)
    if not column_exists(cur, "reminders", "deadline"):
        print("[Migration] Adding column: reminders.deadline")
        cur.execute("ALTER TABLE reminders ADD COLUMN deadline DATETIME")
        changes += 1
    else:
        print("[Migration] Column 'deadline' already exists — skipping.")

    # 2. Add 'snooze_until' column
    if not column_exists(cur, "reminders", "snooze_until"):
        print("[Migration] Adding column: reminders.snooze_until")
        cur.execute("ALTER TABLE reminders ADD COLUMN snooze_until DATETIME")
        changes += 1
    else:
        print("[Migration] Column 'snooze_until' already exists — skipping.")

    # 3. Back-fill 'deadline' for existing rows that only have 'remind_at'
    #    We set deadline = remind_at + 1h for backwards compatibility
    if changes > 0:
        print("[Migration] Back-filling 'deadline' for existing reminders ...")
        cur.execute("""
            UPDATE reminders
               SET deadline = datetime(remind_at, '+1 hour')
             WHERE deadline IS NULL
        """)
        updated = cur.rowcount
        print(f"[Migration] Updated {updated} existing reminder row(s).")

    conn.commit()
    conn.close()

    print(f"[Migration] Done. {changes} column(s) added successfully.")


if __name__ == "__main__":
    run_migration()
