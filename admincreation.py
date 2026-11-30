"""Create an admin account.

Usage:
    python admincreation.py "Admin Name" admin@example.com yourpassword
    python admincreation.py            # prompts for the details instead
"""
import getpass
import sys

import mysql.connector

import config
from security import hash_password, password_problem

if len(sys.argv) == 4:
    name, email, pwd = sys.argv[1:4]
elif len(sys.argv) == 1:
    name = input("Admin name: ").strip()
    email = input("Admin email: ").strip()
    pwd = getpass.getpass("Admin password: ")
else:
    print(__doc__)
    sys.exit(1)

email = email.strip().lower()
if password_problem(pwd):
    sys.exit(password_problem(pwd))

db = mysql.connector.connect(**config.DB_CONFIG)
cursor = db.cursor()
cursor.execute(
    "INSERT INTO users (name, email, password, role) VALUES (%s, %s, %s, 'admin')",
    (name, email, hash_password(pwd))
)
db.commit()
print(f"Admin {email} created successfully")
