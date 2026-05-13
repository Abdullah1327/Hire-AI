"""
migrate_employee_id.py
One-shot migration: adds employee_id column to the users table.
SQLite does not support ADD UNIQUE COLUMN, so we rebuild the table.
Safe to re-run -- it checks if the column already exists first.
"""
import sqlite3

DB_PATH = "hr_system.db"

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
cur = conn.cursor()

# Check if already migrated
cols = [row[1] for row in cur.execute("PRAGMA table_info(users)").fetchall()]
if "employee_id" in cols:
    print("OK: employee_id column already exists -- no migration needed.")
    conn.close()
    exit(0)

print("Starting migration to add employee_id to users table...")

cur.execute("PRAGMA foreign_keys = OFF")

# Create new table with employee_id
cur.execute("""
CREATE TABLE users_new (
    id          INTEGER PRIMARY KEY,
    employee_id VARCHAR(20) UNIQUE,
    name        VARCHAR(100) NOT NULL,
    email       VARCHAR(150) UNIQUE NOT NULL,
    password    VARCHAR(255) NOT NULL,
    role        VARCHAR(20)  NOT NULL DEFAULT 'employee',
    department  VARCHAR(100),
    created_at  DATETIME,
    is_active   BOOLEAN DEFAULT 1
)
""")

# Copy existing rows, generating EMP-XXXXX from id
cur.execute("SELECT * FROM users")
rows = cur.fetchall()

for row in rows:
    emp_id = "EMP-" + str(row["id"]).zfill(5)
    cur.execute(
        """INSERT INTO users_new
           (id, employee_id, name, email, password, role, department, created_at, is_active)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            row["id"], emp_id, row["name"], row["email"], row["password"],
            row["role"], row["department"], row["created_at"], row["is_active"],
        ),
    )

# Swap tables
cur.execute("DROP TABLE users")
cur.execute("ALTER TABLE users_new RENAME TO users")

cur.execute("PRAGMA foreign_keys = ON")
conn.commit()
conn.close()

print("Migration complete! " + str(len(rows)) + " user(s) back-filled with employee_id.")
print("Sample IDs:")
for row in rows[:5]:
    print("  -> " + row["name"] + " (" + row["email"] + ") -> EMP-" + str(row["id"]).zfill(5))
