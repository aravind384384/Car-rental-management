"""Create an admin account. Usage: python admincreation.py"""
import getpass

import mysql.connector

import config

name = input("Admin name: ").strip()
email = input("Admin email: ").strip()
pwd = getpass.getpass("Admin password: ")

db = mysql.connector.connect(**config.DB_CONFIG)
cursor = db.cursor()
cursor.execute(
    "INSERT INTO users (name, email, password, role) VALUES (%s, %s, %s, 'admin')",
    (name, email, pwd)
)
db.commit()
print("Admin created successfully")
