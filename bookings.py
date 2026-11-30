"""Booking rules: date validation and date-based availability.

Inventory model
---------------
`cars.car_count` is the number of physical units of a model in the fleet. It is
never changed by bookings. A unit is "taken" for a date range when a Pending or
Confirmed booking overlaps it, so cars automatically become free again once a
rental ends -- no stock bookkeeping that can drift out of sync.

A booking covers the half-open range [pickup_date, drop_date): a car returned
on the 10th can be picked up by someone else on the 10th.
"""
from datetime import date, datetime

ACTIVE_STATUSES = ('Pending', 'Confirmed')
MAX_RENTAL_DAYS = 30

# Admin-allowed status changes: (from, to)
ADMIN_TRANSITIONS = {
    ('Pending', 'Confirmed'),
    ('Pending', 'Rejected'),
    ('Confirmed', 'Rejected'),
    ('Rejected', 'Confirmed'),
}

OVERLAP_SQL = """
    SELECT COUNT(*) AS n FROM bookings
    WHERE car_id=%s AND status IN ('Pending', 'Confirmed')
      AND pickup_date < %s AND drop_date > %s
"""


def parse_date(value):
    try:
        return datetime.strptime(value or '', "%Y-%m-%d").date()
    except ValueError:
        return None


def validate_range(pickup_str, drop_str, today=None):
    """Return (pickup, drop, error). `error` is None when the range is bookable."""
    today = today or date.today()
    pickup, drop = parse_date(pickup_str), parse_date(drop_str)
    if not pickup or not drop:
        return None, None, "Please choose valid pickup and drop dates"
    if pickup < today:
        return pickup, drop, "Pickup date can't be in the past"
    if drop <= pickup:
        return pickup, drop, "Drop date must be after the pickup date"
    if (drop - pickup).days > MAX_RENTAL_DAYS:
        return pickup, drop, f"Bookings are limited to {MAX_RENTAL_DAYS} days"
    return pickup, drop, None


def booked_units(cur, car_id, pickup, drop, exclude_booking_id=None):
    sql, params = OVERLAP_SQL, [car_id, drop, pickup]
    if exclude_booking_id is not None:
        sql += " AND id <> %s"
        params.append(exclude_booking_id)
    cur.execute(sql, tuple(params))
    return cur.fetchone()['n']


def free_units(cur, car, pickup, drop, exclude_booking_id=None):
    return max(0, car['car_count'] - booked_units(cur, car['id'], pickup, drop, exclude_booking_id))


def lock_car(cur, car_id):
    """Fetch a car row with a write lock so concurrent bookings serialise on it."""
    cur.execute("SELECT * FROM cars WHERE id=%s FOR UPDATE", (car_id,))
    return cur.fetchone()


def admin_transition_error(booking, new_status, today=None):
    """Return why an admin can't move `booking` to `new_status`, or None if allowed."""
    today = today or date.today()
    old = booking['status']
    if (old, new_status) not in ADMIN_TRANSITIONS:
        return f"Can't change a {old} booking to {new_status}"
    if old == 'Confirmed' and new_status == 'Rejected' and booking['drop_date'] <= today:
        return "This trip has already been completed and can't be rejected"
    if new_status == 'Confirmed' and booking['pickup_date'] < today:
        return "The pickup date has passed, so this booking can't be confirmed"
    return None


EXPIRE_STALE_SQL = """
    UPDATE bookings SET status = 'Cancelled'
    WHERE status = 'Pending' AND pickup_date < CURDATE()
"""


def expire_stale_pending(cur):
    """Auto-cancel unpaid bookings whose pickup day has passed so they stop holding cars."""
    cur.execute(EXPIRE_STALE_SQL)
    return cur.rowcount
