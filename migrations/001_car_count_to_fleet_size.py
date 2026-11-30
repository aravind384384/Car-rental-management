"""One-time migration: turn `cars.car_count` from "units left" into "fleet size".

Before this change, every Pending/Confirmed booking decremented car_count and
only a cancel/reject gave the unit back, so finished rentals were lost forever.
Availability is now computed from overlapping bookings, so car_count must hold
the total number of units. This adds back every unit the old code took away.

Usage (from the car_rental/ folder):
    python migrations/001_car_count_to_fleet_size.py          # dry run, shows changes
    python migrations/001_car_count_to_fleet_size.py --apply  # writes them
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import mysql.connector  # noqa: E402

import config  # noqa: E402

apply = '--apply' in sys.argv
db = mysql.connector.connect(**config.DB_CONFIG)
cur = db.cursor(dictionary=True)
cur.execute("""
    SELECT c.id, c.brand, c.model, c.car_count, c.available,
           (SELECT COUNT(*) FROM bookings b
            WHERE b.car_id = c.id AND b.status IN ('Pending', 'Confirmed')) AS held
    FROM cars c ORDER BY c.id
""")
rows = cur.fetchall()
changes = [r for r in rows if r['held']]
if not changes:
    print("Nothing to migrate.")
for r in changes:
    new_count = r['car_count'] + r['held']
    # The old code auto-hid a car when its count hit 0; un-hide it now that units are back.
    new_available = 1 if r['car_count'] <= 0 and new_count > 0 else r['available']
    print(f"#{r['id']} {r['brand']} {r['model']}: car_count {r['car_count']} -> {new_count}, "
          f"available {r['available']} -> {new_available}")
    if apply:
        cur.execute("UPDATE cars SET car_count=%s, available=%s WHERE id=%s",
                    (new_count, new_available, r['id']))
if apply:
    db.commit()
    print("Migration applied.")
elif changes:
    print("\nDry run only. Re-run with --apply to write these changes.")
