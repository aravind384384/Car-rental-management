# Car Rental Web App (Flask + MySQL)

A full stack car rental platform built with **Python Flask** and **MySQL**. Customers sign up with
email OTP verification, search for cars that are free on their dates, book, and pay by UPI.
Admins get a dashboard to manage the fleet, bookings and customers.

![Home page](screenshots/home.png)

## Features

**Customers**
- Sign up with **email OTP verification** (6-digit code, 10-minute expiry, 5 attempts, resend)
- Browse cars with search, **filters (type, fuel, seats, max price)** and sorting
- **Search by trip dates** to see only cars that are free for those days
- Car page with a **live price estimate**; book, then pay by scanning a UPI QR (demo)
- **My bookings**: upcoming and past trips, pay for or cancel unpaid bookings
- Profile: update name and change password (Fetch API, no page reload)

**Admins**
- **Overview**: confirmed revenue, bookings awaiting payment, cars out today,
  recent bookings and top cars by revenue
- **Fleet**: add/edit cars with photo upload, see units free today, hide cars
- **Bookings**: filter by status, approve or reject bookings
- **Customers**: search, see bookings and spend, block or unblock accounts

## How availability works

`cars.car_count` is the number of units of that model in the fleet. Bookings never change it.
A car is free for a date range when fewer than `car_count` Pending/Confirmed bookings overlap
that range. A booking covers `[pickup_date, drop_date)`, so a car returned on the 10th can be
picked up by someone else on the 10th. Booking locks the car row (`SELECT ... FOR UPDATE`), so
two people can't take the last unit at the same moment.

Unpaid bookings whose pickup date has passed are cancelled automatically, and completed trips
can't be rejected.

## Security

- Passwords hashed with **bcrypt** (old plaintext passwords are re-hashed on the next login)
- **CSRF tokens** on every form and JSON request
- Failed logins **throttled** (5 attempts per email + IP per 5 minutes)
- The OTP never leaves the server; only a keyed hash is kept in the session
- Secrets come from `.env`, which is git-ignored; debug mode is off by default

## Tech stack

| Layer | Tools |
|---|---|
| Backend | Python 3, Flask, Jinja2, bcrypt |
| Database | MySQL 8 (mysql-connector-python with a connection pool, parameterised queries) |
| Frontend | HTML, Tailwind CSS, vanilla JavaScript (Fetch API) |
| Email | Gmail SMTP (smtplib) |
| Tests | unittest |

## Screenshots

| Browse cars | Car details |
|---|---|
| ![Browse cars](screenshots/cars.png) | ![Car details](screenshots/car_details.png) |

| My bookings | Mobile |
|---|---|
| ![My bookings](screenshots/my_bookings.png) | ![Mobile](screenshots/mobile.png) |

| Admin overview | Admin bookings |
|---|---|
| ![Admin dashboard](screenshots/admin_dashboard.png) | ![Admin bookings](screenshots/admin_bookings.png) |

![Admin fleet](screenshots/admin_cars.png)

## Run it locally

1. **Clone and install**
   ```bash
   git clone https://github.com/aravind384384/car-rental-management.git
   cd car-rental-management
   python -m venv venv
   venv\Scripts\activate        # Windows  (macOS/Linux: source venv/bin/activate)
   pip install -r requirements.txt
   ```
2. **Create the database** (MySQL 8+), optionally with the sample fleet
   ```bash
   mysql -u root -p < schema.sql
   mysql -u root -p car_rental < seed.sql
   ```
3. **Configure environment variables**: copy `.env.example` to `.env` and fill in your MySQL
   password and a random `SECRET_KEY`. Leave the mail settings blank to print OTPs to the
   console instead of emailing them (or use a
   [Gmail App Password](https://support.google.com/accounts/answer/185833)).
4. **Create an admin account**
   ```bash
   python admincreation.py "Admin" admin@example.com yourpassword
   ```
5. **Start the server**
   ```bash
   python app.py
   ```
   Open http://127.0.0.1:5000

### Upgrading an existing database

Older versions decremented `car_count` on every booking. Run this once to convert those values
to fleet sizes:

```bash
python migrations/001_car_count_to_fleet_size.py          # preview
python migrations/001_car_count_to_fleet_size.py --apply  # apply
```

## Tests

```bash
python -m unittest discover -s tests -v
```

The unit tests cover date validation, booking status rules, password hashing, login throttling,
OTPs and CSRF. They don't need a database.

## Project structure

```
.
├── app.py              # Flask routes: auth, cars, bookings, payments, admin
├── bookings.py         # Availability and booking status rules
├── security.py         # bcrypt hashing and login throttling
├── otp.py              # 6-digit OTPs and keyed hashing
├── csrf.py             # CSRF protection
├── db.py               # MySQL connection pool, one connection per request
├── config.py           # Settings loaded from .env
├── cmail.py            # Sends OTP emails over Gmail SMTP (console fallback)
├── admincreation.py    # Script to create an admin account
├── schema.sql          # Database tables
├── seed.sql            # Sample fleet
├── migrations/         # One-off data migrations
├── static/             # CSS, favicon, car images
├── templates/          # Jinja2 templates (customer pages + admin/)
└── tests/              # Unit tests
```

## Roadmap

- [x] Hash passwords
- [x] Prevent double booking of the same car for overlapping dates
- [ ] Integrate a real payment gateway (Razorpay or PhonePe sandbox)
- [ ] Deploy to Render or PythonAnywhere
