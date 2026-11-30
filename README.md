# Car Rental Web App (Flask + MySQL)

A full stack car rental platform built with **Python Flask** and **MySQL**. Customers can sign up with email OTP verification, browse and filter cars, book a car for a date range and track their bookings. Admins get a separate panel to manage the fleet, users and bookings.

![Car listing](screenshots/cars.png)

## Features

**Customers**
- Sign up with **email OTP verification** (Gmail SMTP, signed tokens that expire after 60 seconds)
- Session based login and logout, blocked accounts cannot sign in
- Browse available cars and **filter by type, fuel, seating and max price per day**
- Book a car for a pickup and drop date, total price is calculated automatically
- Payment page with booking summary and a scan to pay QR (demo)
- **My Bookings** page with status tracking and cancellation of pending bookings
- Profile page to update username and change password (AJAX, no page reload)

**Admins**
- Dashboard with total users, cars and bookings
- **Manage cars**: add cars with image upload, edit price and stock, delete cars
- **Manage users**: block or unblock customer accounts
- **Manage bookings**: approve or reject bookings
- Inventory stays in sync: booking a car reduces its stock, cancelling or rejecting restores it, and a car is hidden automatically when stock reaches zero

## Tech stack

| Layer | Tools |
|---|---|
| Backend | Python 3, Flask, Jinja2, itsdangerous |
| Database | MySQL (mysql-connector-python, parameterised queries) |
| Frontend | HTML, Tailwind CSS, Bootstrap 5, JavaScript (Fetch API) |
| Email | Gmail SMTP (smtplib) |

## Screenshots

| Booking and payment | My bookings |
|---|---|
| ![Payment](screenshots/payment.png) | ![My bookings](screenshots/my_bookings.png) |

| Admin dashboard | Admin booking management |
|---|---|
| ![Admin dashboard](screenshots/admin_dashboard.png) | ![Admin bookings](screenshots/admin_bookings.png) |

## Project structure

```
.
├── app.py              # Flask app: routes for auth, cars, bookings, payments, admin
├── cmail.py            # Sends OTP emails over Gmail SMTP
├── otp.py              # Generates 9 character alphanumeric OTPs
├── stoken.py           # Signs and verifies time limited registration tokens
├── admincreation.py    # Script to create an admin account
├── schema.sql          # Database tables and sample cars
├── static/             # CSS and car images
└── templates/          # Jinja2 templates (customer pages + admin/)
```

## Run it locally

1. **Clone and install**
   ```bash
   git clone https://github.com/aravind384384/car-rental-management.git
   cd car-rental-management
   python -m venv venv
   venv\Scripts\activate        # Windows  (macOS/Linux: source venv/bin/activate)
   pip install -r requirements.txt
   ```
2. **Create the database** (MySQL 8+)
   ```bash
   mysql -u root -p < schema.sql
   ```
3. **Configure environment variables**: copy `.env.example` to `.env` and fill in your MySQL password and secrets. Leave the mail settings blank to print OTPs to the console instead of emailing them.
4. **Create an admin account**
   ```bash
   python admincreation.py "Admin" admin@example.com yourpassword
   ```
5. **Start the server**
   ```bash
   python app.py
   ```
   Open http://127.0.0.1:5000

## Roadmap

- Hash passwords with `werkzeug.security`
- Integrate a real payment gateway (Razorpay or PhonePe sandbox)
- Prevent double booking of the same car for overlapping dates
- Deploy to Render or PythonAnywhere
