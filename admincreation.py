"""Create an admin account.

Usage:
    python admincreation.py "Admin Name" admin@example.com yourpassword
"""
import os
import sys

import mysql.connector
from dotenv import load_dotenv

load_dotenv()

if len(sys.argv) != 4:
    print(__doc__)
    sys.exit(1)

name, email, pwd = sys.argv[1:4]

db = mysql.connector.connect(
    host=os.environ.get("DB_HOST", "localhost"),
    user=os.environ.get("DB_USER", "root"),
    password=os.environ.get("DB_PASSWORD", ""),
    database=os.environ.get("DB_NAME", "car_rental"),
)

cursor = db.cursor()
cursor.execute(
    "INSERT INTO users (name, email, password, role) VALUES (%s, %s, %s, 'admin')",
    (name, email, pwd)
)
db.commit()

print("Admin created successfully")
