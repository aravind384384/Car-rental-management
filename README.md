# Car Rental

A Flask + MySQL web app for renting cars. Customers browse the fleet, check
availability for their dates, book, and pay by UPI. Admins manage the fleet,
bookings and customers from a dashboard.

## Features

**Customers**
- Sign up with email verification (6-digit code, 10-minute expiry)
- Browse cars with search, filters (type, fuel, seats, price) and sorting
- Search by trip dates to see only cars that are free for those days
- Live price estimate, then book and pay by scanning a PhonePe/UPI QR code
- My bookings: upcoming and past trips, pay for or cancel unpaid bookings
- Profile: update name and change password

**Admins**
- Overview: confirmed revenue, bookings awaiting payment, cars out today,
  recent bookings and top cars by revenue
- Fleet: add/edit cars with photo upload, see units free today, hide cars
- Bookings: filter by status, approve or reject bookings
- Customers: search, see bookings and spend, block or unblock accounts

## How availability works

`cars.car_count` is the number of units of that model in the fleet. Bookings
never change it. A car is free for a date range when fewer than `car_count`
Pending/Confirmed bookings overlap that range. A booking covers
`[pickup_date, drop_date)`, so a car returned on the 10th can be picked up by
someone else on the 10th. Booking locks the car row (`SELECT ... FOR UPDATE`),
so two people can't take the last unit at the same moment.

Unpaid bookings whose pickup date has passed are cancelled automatically.

## Security

- Passwords hashed with bcrypt (old plaintext passwords are re-hashed on the
  next successful login)
- CSRF tokens on every form and JSON request
- Failed logins throttled (5 attempts per email + IP per 5 minutes)
- The OTP never leaves the server; only a keyed hash is kept in the session
- Secrets come from `.env`, which is git-ignored

## Setup

Requires Python 3.11+ and MySQL 8.

```bash
# 1. Install dependencies
python -m venv venv
venv\Scripts\activate          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt

# 2. Create the database (and optionally load the sample fleet)
cd car_rental
mysql -u root -p < schema.sql
mysql -u root -p car_rental < seed.sql

# 3. Configure secrets
copy .env.example .env         # macOS/Linux: cp .env.example .env
# then edit .env: DB password, Gmail address + app password, a random SECRET_KEY

# 4. Create an admin account
python admincreation.py

# 5. Run
python app.py                  # http://127.0.0.1:5000
```

Email verification sends through Gmail SMTP, which needs a
[Gmail App Password](https://support.google.com/accounts/answer/185833).

### Upgrading an existing database

Older versions of the app decremented `car_count` on every booking. Run this
once to convert those values to fleet sizes:

```bash
cd car_rental
python migrations/001_car_count_to_fleet_size.py          # preview
python migrations/001_car_count_to_fleet_size.py --apply  # apply
```

## Tests

```bash
cd car_rental
python -m unittest discover -s tests -v
```

The unit tests cover date validation, booking status rules, password hashing,
login throttling, OTPs and CSRF. They don't need a database.

## Project layout

```
car_rental/
  app.py            routes
  bookings.py       availability and booking rules
  security.py       password hashing and login throttling
  otp.py            email verification codes
  csrf.py           CSRF protection
  db.py             MySQL connection pool
  config.py         settings loaded from .env
  cmail.py          email sending
  schema.sql        database schema
  seed.sql          sample fleet
  migrations/       one-off data migrations
  templates/        Jinja templates (Tailwind CSS)
  static/           CSS, favicon, car photos
  tests/            unit tests
```
