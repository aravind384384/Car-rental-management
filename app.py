import os
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.utils import secure_filename
from datetime import date, datetime, timedelta
import time
from otp import genotp, hash_otp, check_otp, OTP_TTL_SECONDS, OTP_MAX_ATTEMPTS
from cmail import send_mail
import config
from bookings import (validate_range, free_units, lock_car, admin_transition_error,
                      expire_stale_pending)
from security import hash_password, verify_password, is_hashed, password_problem, LoginThrottle
from db import get_db, get_cursor, init_app as init_db
import csrf
app = Flask(__name__)
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'images')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # 5 MB uploads
app.secret_key = config.SECRET_KEY
init_db(app)
login_throttle = LoginThrottle(max_failures=5, window=300)
csrf.init_app(app)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
)
def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
def login_required(view):
    """Redirect anonymous users to the login page (remembering where they were going)."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if 'user_id' not in session:
            if request.is_json:
                return {"success": False, "message": "Unauthorized"}, 401
            flash("Please log in to continue", "info")
            next_url = request.full_path if request.query_string else request.path
            return redirect(url_for('login', next=next_url))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if session.get('role') != 'admin':
            flash("Admin access required", "error")
            return redirect(url_for('login'))
        return view(*args, **kwargs)
    return wrapped


def is_safe_next(target):
    """Only allow redirects to local paths (prevents open redirects)."""
    return bool(target) and target.startswith('/') and not target.startswith('//')


_last_expiry_run = {'day': None}


@app.before_request
def expire_unpaid_bookings():
    """Once per day (per process), cancel unpaid bookings whose pickup date has passed."""
    if request.endpoint in (None, 'static') or _last_expiry_run['day'] == date.today():
        return
    cur = get_cursor()
    expire_stale_pending(cur)
    get_db().commit()
    _last_expiry_run['day'] = date.today()


@app.before_request
def enforce_active_account():
    """Log out users who were blocked by an admin while signed in."""
    user_id = session.get('user_id')
    if not user_id or request.endpoint in ('static', 'logout'):
        return
    cur = get_cursor()
    cur.execute("SELECT is_blocked FROM users WHERE id=%s", (user_id,))
    row = cur.fetchone()
    if not row or row['is_blocked']:
        session.clear()
        flash("Your account has been blocked by the administrator", "error")
        return redirect(url_for('login'))
@app.route('/')
def index():
    cur = get_cursor()
    cur.execute("""SELECT id, brand, model, car_type, fuel_type, price_per_day, image
                   FROM cars WHERE available = 1 AND car_count > 0
                   ORDER BY price_per_day LIMIT 3""")
    return render_template('index.html', featured=cur.fetchall(), today=date.today())


@app.template_filter('zip_self')
def zip_self(values):
    """['SUV', 'MPV'] -> [('SUV', 'SUV'), ('MPV', 'MPV')] for <select> options."""
    return [(v, v) for v in values]


@app.context_processor
def inject_globals():
    ctx = {'now_year': date.today().year}
    if session.get('role') == 'admin' and request.endpoint and request.endpoint != 'static':
        cur = get_cursor()
        cur.execute("SELECT COUNT(*) AS n FROM bookings WHERE status = 'Pending'")
        ctx['pending_count'] = cur.fetchone()['n']
    return ctx


@app.route('/favicon.ico')
def favicon():
    return redirect(url_for('static', filename='favicon.svg'), code=301)


@app.errorhandler(404)
def not_found(e):
    return render_template('error.html', code=404, title="Page not found",
                           message="The page you're looking for doesn't exist or has moved."), 404


@app.errorhandler(500)
def server_error(e):
    return render_template('error.html', code=500, title="Something went wrong",
                           message="An unexpected error occurred. Please try again in a moment."), 500


def send_otp_email(email, name, otp):
    body = (f"Hi {name},\n\nYour Car-Rental verification code is: {otp}\n\n"
            f"It expires in {OTP_TTL_SECONDS // 60} minutes. "
            "If you didn't request this, you can ignore this email.")
    return send_mail(to=email, subject='Your Car-Rental verification code', body=body)


def start_pending_registration(name, email, password_hash):
    otp = genotp()
    if not send_otp_email(email, name, otp):
        return False
    session['pending_reg'] = {
        'name': name,
        'email': email,
        'password': password_hash,
        'otp_hash': hash_otp(otp, email),
        'expires': time.time() + OTP_TTL_SECONDS,
        'attempts': 0,
    }
    return True


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('fullname', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        form = {'fullname': name, 'email': email}
        if len(name) < 3:
            flash("Please enter your full name (at least 3 characters)", "error")
            return render_template('register.html', form=form)
        if '@' not in email or len(email) > 50:
            flash("Please enter a valid email address", "error")
            return render_template('register.html', form=form)
        problem = password_problem(password)
        if problem:
            flash(problem, "error")
            return render_template('register.html', form=form)
        cur = get_cursor()
        cur.execute('SELECT 1 FROM users WHERE email=%s', (email,))
        if cur.fetchone():
            flash(f'{email} is already registered. Please log in.', "info")
            return redirect(url_for('login'))
        if not start_pending_registration(name, email, hash_password(password)):
            flash("We couldn't send the verification email. Please try again.", "error")
            return render_template('register.html', form=form)
        flash(f'A 6-digit code has been sent to {email}', "success")
        return redirect(url_for('verify_otp'))
    return render_template('register.html', form={})


@app.route('/verify-otp', methods=['GET', 'POST'])
def verify_otp():
    pending = session.get('pending_reg')
    if not pending:
        flash("Your registration session has expired. Please register again.", "error")
        return redirect(url_for('register'))
    if request.method == 'POST':
        if time.time() > pending['expires']:
            session.pop('pending_reg', None)
            flash("That code has expired. Please register again.", "error")
            return redirect(url_for('register'))
        if pending['attempts'] >= OTP_MAX_ATTEMPTS:
            session.pop('pending_reg', None)
            flash("Too many incorrect attempts. Please register again.", "error")
            return redirect(url_for('register'))
        if not check_otp(request.form.get('otp', ''), pending['email'], pending['otp_hash']):
            pending['attempts'] += 1
            session['pending_reg'] = pending
            left = OTP_MAX_ATTEMPTS - pending['attempts']
            flash(f"Incorrect code. {left} attempt(s) left.", "error")
            return render_template('otp.html', email=pending['email'])
        cur = get_cursor()
        cur.execute('SELECT 1 FROM users WHERE email=%s', (pending['email'],))
        if cur.fetchone():
            session.pop('pending_reg', None)
            flash("This email is already registered. Please log in.", "info")
            return redirect(url_for('login'))
        cur.execute('INSERT INTO users(name, email, password) VALUES (%s, %s, %s)',
                    (pending['name'], pending['email'], pending['password']))
        get_db().commit()
        session.pop('pending_reg', None)
        flash('Account created! You can now log in.', "success")
        return redirect(url_for('login'))
    return render_template('otp.html', email=pending['email'])


@app.route('/resend-otp', methods=['POST'])
def resend_otp():
    pending = session.get('pending_reg')
    if not pending:
        return redirect(url_for('register'))
    if start_pending_registration(pending['name'], pending['email'], pending['password']):
        flash(f"A new code has been sent to {pending['email']}", "success")
    else:
        flash("We couldn't send the email. Please try again shortly.", "error")
    return redirect(url_for('verify_otp'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        if not email or not password:
            flash("Email and password required")
            return render_template('login.html')
        email = email.strip().lower()
        throttle_key = (email, request.remote_addr)
        wait = login_throttle.retry_after(throttle_key)
        if wait:
            flash(f"Too many failed attempts. Try again in {(wait + 59) // 60} minute(s).", "error")
            return render_template('login.html', email=email), 429
        cur = get_cursor()
        cur.execute(
            "SELECT id, name, password, role, is_blocked FROM users WHERE email=%s",
            (email,)
        )
        user = cur.fetchone()
        if not user or not verify_password(password, user['password']):
            login_throttle.fail(throttle_key)
            flash("Invalid email or password", "error")
            return render_template('login.html', email=email)
        if user['is_blocked']:
            flash("Your account has been blocked by the administrator", "error")
            return render_template('login.html', email=email)
        if not is_hashed(user['password']):
            # One-time upgrade of a legacy plaintext password to bcrypt.
            cur.execute("UPDATE users SET password=%s WHERE id=%s",
                        (hash_password(password), user['id']))
            get_db().commit()
        login_throttle.reset(throttle_key)
        session.clear()
        session['user_id'] = user['id']
        session['role'] = user['role']
        session['name'] = user['name']
        if user['role'] == 'admin':
            return redirect(url_for('admin_dashboard'))
        next_url = request.args.get('next')
        if is_safe_next(next_url):
            return redirect(next_url)
        return redirect(url_for('dashboard'))
    return render_template('login.html')
@app.route('/logout')
def logout():
    session.clear()
    flash("You have been logged out", "success")
    return redirect(url_for('login'))
CAR_SORTS = {
    'price_asc': 'price_per_day ASC',
    'price_desc': 'price_per_day DESC',
    'name': 'brand ASC, model ASC',
}


@app.route('/dashboard')
def dashboard():
    f = {k: request.args.get(k, '').strip() for k in
         ('q', 'type', 'fuel', 'seats', 'price', 'pickup', 'drop', 'sort')}

    # Availability window: the dates the user searched for, or "today" by default.
    pickup, drop = None, None
    if f['pickup'] or f['drop']:
        pickup, drop, date_error = validate_range(f['pickup'], f['drop'])
        if date_error:
            flash(date_error, "error")
            pickup = drop = None
    dated_search = pickup is not None
    if not dated_search:
        pickup = date.today()
        drop = pickup + timedelta(days=1)

    query = """
        SELECT * FROM (
            SELECT c.*, c.car_count - (
                SELECT COUNT(*) FROM bookings b
                WHERE b.car_id = c.id AND b.status IN ('Pending', 'Confirmed')
                  AND b.pickup_date < %s AND b.drop_date > %s
            ) AS free_units
            FROM cars c WHERE c.available = 1 AND c.car_count > 0
        ) t WHERE 1=1
    """
    values = [drop, pickup]
    if f['q']:
        query += " AND CONCAT(brand, ' ', model) LIKE %s"
        values.append(f"%{f['q']}%")
    if f['type']:
        query += " AND car_type=%s"
        values.append(f['type'])
    if f['fuel']:
        query += " AND fuel_type=%s"
        values.append(f['fuel'])
    if f['seats'].isdigit():
        query += " AND seats=%s"
        values.append(int(f['seats']))
    if f['price'].isdigit():
        query += " AND price_per_day <= %s"
        values.append(int(f['price']))
    if dated_search:
        query += " AND free_units > 0"
    query += " ORDER BY " + CAR_SORTS.get(f['sort'], CAR_SORTS['price_asc'])

    cur = get_cursor()
    cur.execute(query, tuple(values))
    cars = cur.fetchall()

    # Filter dropdowns are built from the actual fleet rather than hardcoded.
    cur.execute("SELECT DISTINCT car_type, fuel_type, seats FROM cars WHERE available = 1")
    rows = cur.fetchall()
    options = {
        'types': sorted({r['car_type'] for r in rows if r['car_type']}),
        'fuels': sorted({r['fuel_type'] for r in rows if r['fuel_type']}),
        'seats': sorted({r['seats'] for r in rows if r['seats']}),
    }
    return render_template('cars.html', cars=cars, filters=f, options=options,
                           dated_search=dated_search, pickup=pickup, drop=drop)


@app.route('/car/<int:car_id>', methods=['GET', 'POST'])
def car_details(car_id):
    cur = get_cursor()
    cur.execute("SELECT * FROM cars WHERE id=%s", (car_id,))
    car = cur.fetchone()
    if not car or not car['available'] or car['car_count'] <= 0:
        flash("This car is currently unavailable", "error")
        return redirect(url_for('dashboard'))

    form = {'pickup': request.values.get('pickup', ''), 'drop': request.values.get('drop', '')}

    def render():
        return render_template('car_details.html', car=car, form=form, today=date.today())

    if request.method == 'POST':
        if 'user_id' not in session:
            flash("Please log in to book this car", "info")
            return redirect(url_for('login', next=url_for('car_details', car_id=car_id)))

        pickup, drop, error = validate_range(form['pickup'], form['drop'])
        if error:
            flash(error, "error")
            return render()

        # Lock the car row so two people can't grab the last unit at the same time.
        car = lock_car(cur, car_id)
        if free_units(cur, car, pickup, drop) <= 0:
            get_db().rollback()
            flash("Sorry, this car is fully booked for those dates. Try different dates.", "error")
            return render()

        total = (drop - pickup).days * car['price_per_day']
        cur.execute("""
            INSERT INTO bookings (user_id, car_id, pickup_date, drop_date, total_price, status)
            VALUES (%s, %s, %s, %s, %s, 'Pending')
        """, (session['user_id'], car_id, pickup, drop, total))
        booking_id = cur.lastrowid
        get_db().commit()
        return redirect(url_for('payment_page', booking_id=booking_id))

    return render()


@app.route('/payment/<int:booking_id>')
@login_required
def payment_page(booking_id):
    cur = get_cursor()
    cur.execute("""
        SELECT b.*, c.brand, c.model, c.image, c.price_per_day, u.name, u.email
        FROM bookings b
        JOIN cars c ON b.car_id = c.id
        JOIN users u ON b.user_id = u.id
        WHERE b.id=%s AND b.user_id=%s
    """, (booking_id, session['user_id']))
    booking = cur.fetchone()
    if not booking:
        flash("Invalid payment request", "error")
        return redirect(url_for('dashboard'))
    if booking['status'] != 'Pending':
        flash(f"This booking is already {booking['status'].lower()}", "info")
        return redirect(url_for('my_bookings'))
    booking['days'] = (booking['drop_date'] - booking['pickup_date']).days
    return render_template('payment.html', booking=booking)


@app.route('/confirm_payment/<int:booking_id>', methods=['POST'])
@login_required
def confirm_payment(booking_id):
    cur = get_cursor()
    cur.execute("""
        SELECT id, total_price, pickup_date FROM bookings
        WHERE id=%s AND user_id=%s AND status='Pending'
        FOR UPDATE
    """, (booking_id, session['user_id']))
    booking = cur.fetchone()
    if not booking:
        flash("Invalid or already completed booking", "error")
        return redirect(url_for('my_bookings'))
    if booking['pickup_date'] < date.today():
        get_db().rollback()
        flash("This booking's pickup date has passed. Please make a new booking.", "error")
        return redirect(url_for('my_bookings'))

    cur.execute("""
        INSERT INTO payments (booking_id, user_id, amount, payment_method, payment_status)
        VALUES (%s, %s, %s, 'PhonePe', 'Paid')
    """, (booking_id, session['user_id'], booking['total_price']))
    cur.execute("UPDATE bookings SET status='Confirmed' WHERE id=%s", (booking_id,))
    get_db().commit()
    flash("Payment received. Your booking is confirmed!", "success")
    return redirect(url_for('my_bookings'))


@app.route('/my_bookings')
@login_required
def my_bookings():
    cur = get_cursor()
    cur.execute("""
        SELECT b.*, c.brand, c.model, c.image
        FROM bookings b
        JOIN cars c ON b.car_id = c.id
        WHERE b.user_id = %s
        ORDER BY b.pickup_date DESC, b.id DESC
    """, (session['user_id'],))
    bookings = cur.fetchall()
    today = date.today()
    for b in bookings:
        b['days'] = (b['drop_date'] - b['pickup_date']).days
        b['is_past'] = b['drop_date'] <= today
    return render_template('my_bookings.html', bookings=bookings, today=today)


@app.route('/cancel_booking/<int:booking_id>', methods=['POST'])
@login_required
def cancel_booking(booking_id):
    cur = get_cursor()
    cur.execute("SELECT status FROM bookings WHERE id=%s AND user_id=%s FOR UPDATE",
                (booking_id, session['user_id']))
    booking = cur.fetchone()
    if not booking:
        flash("Booking not found", "error")
        return redirect(url_for('my_bookings'))
    if booking['status'] != 'Pending':
        flash("Only unpaid (pending) bookings can be cancelled", "error")
        return redirect(url_for('my_bookings'))

    # No stock bookkeeping needed: a cancelled booking simply stops counting as taken.
    cur.execute("UPDATE bookings SET status='Cancelled' WHERE id=%s", (booking_id,))
    get_db().commit()
    flash("Booking cancelled", "success")
    return redirect(url_for('my_bookings'))


@app.route('/profile')
@login_required
def profile():
    cur = get_cursor()
    cur.execute(
        "SELECT name, email FROM users WHERE id=%s",
        (session['user_id'],)
    )
    user = cur.fetchone()
    cur.execute("""
        SELECT COUNT(*) AS trips,
               COALESCE(SUM(status = 'Confirmed' AND drop_date > CURDATE()), 0) AS upcoming,
               COALESCE(SUM(CASE WHEN status = 'Confirmed' THEN total_price END), 0) AS spent
        FROM bookings WHERE user_id = %s AND status <> 'Cancelled'
    """, (session['user_id'],))
    stats = cur.fetchone()
    stats = {k: int(v or 0) for k, v in stats.items()}
    return render_template('profile.html', user=user, stats=stats)
@app.route('/update_username', methods=['POST'])
@login_required
def update_username():
    data = request.get_json(silent=True) or {}
    new_username = str(data.get('username') or '').strip()
    if not 3 <= len(new_username) <= 50:
        return {"success": False, "message": "Name must be between 3 and 50 characters"}, 400
    cur = get_cursor()
    cur.execute(
        "UPDATE users SET name=%s WHERE id=%s",
        (new_username, session['user_id'])
    )
    get_db().commit()
    session['name'] = new_username
    return {"success": True, "username": new_username}
@app.route('/change_password', methods=['POST'])
@login_required
def change_password():
    data = request.get_json(silent=True) or {}
    current = data.get('current')
    new = data.get('new')
    confirm = data.get('confirm')
    if new != confirm:
        return {"success": False, "message": "New passwords don't match"}
    problem = password_problem(new)
    if problem:
        return {"success": False, "message": problem}
    cur = get_cursor()
    cur.execute(
        "SELECT password FROM users WHERE id=%s",
        (session['user_id'],)
    )
    user = cur.fetchone()
    if not user or not verify_password(current, user['password']):
        return {"success": False, "message": "Current password incorrect"}
    cur.execute(
        "UPDATE users SET password=%s WHERE id=%s",
        (hash_password(new), session['user_id'])
    )
    get_db().commit()
    return {"success": True}
@app.route('/admin')
@admin_required
def admin_dashboard():
    cur = get_cursor()
    cur.execute("""
        SELECT
          (SELECT COUNT(*) FROM users WHERE role = 'user') AS users,
          (SELECT COUNT(*) FROM users WHERE role = 'user' AND is_blocked) AS blocked,
          (SELECT COALESCE(SUM(car_count), 0) FROM cars WHERE available = 1) AS units,
          (SELECT COUNT(*) FROM bookings WHERE status = 'Pending') AS pending,
          (SELECT COUNT(*) FROM bookings WHERE status IN ('Pending', 'Confirmed')
             AND pickup_date <= CURDATE() AND drop_date > CURDATE()) AS out_today,
          (SELECT COALESCE(SUM(total_price), 0) FROM bookings WHERE status = 'Confirmed') AS revenue,
          (SELECT COALESCE(SUM(total_price), 0) FROM bookings WHERE status = 'Confirmed'
             AND pickup_date >= DATE_FORMAT(CURDATE(), '%Y-%m-01')
             AND pickup_date < DATE_FORMAT(CURDATE(), '%Y-%m-01') + INTERVAL 1 MONTH) AS revenue_month
    """)
    stats = {k: int(v or 0) for k, v in cur.fetchone().items()}
    stats['utilization'] = round(stats['out_today'] * 100 / stats['units']) if stats['units'] else 0

    cur.execute("""
        SELECT b.id, u.name AS user_name, c.brand, c.model, b.pickup_date, b.drop_date,
               b.total_price, b.status
        FROM bookings b JOIN users u ON b.user_id = u.id JOIN cars c ON b.car_id = c.id
        ORDER BY b.id DESC LIMIT 6
    """)
    recent = cur.fetchall()

    cur.execute("""
        SELECT c.brand, c.model, COUNT(*) AS trips, SUM(b.total_price) AS revenue
        FROM bookings b JOIN cars c ON b.car_id = c.id
        WHERE b.status = 'Confirmed'
        GROUP BY c.id ORDER BY revenue DESC LIMIT 5
    """)
    top_cars = [{**r, 'revenue': int(r['revenue'])} for r in cur.fetchall()]

    cur.execute("SELECT status, COUNT(*) AS n FROM bookings GROUP BY status")
    status_counts = {r['status']: r['n'] for r in cur.fetchall()}

    return render_template('admin/admin_dashboard.html', stats=stats, recent=recent,
                           top_cars=top_cars, status_counts=status_counts, today=date.today())


CAR_TYPES = ['Hatchback', 'Sedan', 'SUV', 'MPV']
FUEL_TYPES = ['Petrol', 'Diesel', 'CNG', 'Hybrid', 'Electric']


def parse_car_form(form, defaults=None):
    """Validate the add/edit car form. Returns (data, error)."""
    defaults = defaults or {}

    def field(name, default_key):
        return (form.get(name) if form.get(name) is not None else str(defaults.get(default_key, ''))).strip()

    data = {
        'brand': field('brand', 'brand'),
        'model': field('model', 'model'),
        'car_type': field('type', 'car_type'),
        'fuel_type': field('fuel', 'fuel_type'),
    }
    if not data['brand'] or not data['model']:
        return data, "Brand and model are required"
    if len(data['brand']) > 50 or len(data['model']) > 50:
        return data, "Brand and model must be 50 characters or fewer"
    if data['car_type'] not in CAR_TYPES:
        return data, "Please choose a valid car type"
    if data['fuel_type'] not in FUEL_TYPES:
        return data, "Please choose a valid fuel type"
    try:
        data['seats'] = int(field('seats', 'seats'))
        data['price_per_day'] = int(field('price', 'price_per_day'))
        data['car_count'] = int(field('car_count', 'car_count'))
    except ValueError:
        return data, "Seats, price and car count must be whole numbers"
    if not 2 <= data['seats'] <= 12:
        return data, "Seats must be between 2 and 12"
    if not 100 <= data['price_per_day'] <= 100000:
        return data, "Price per day must be between ₹100 and ₹1,00,000"
    if not 0 <= data['car_count'] <= 500:
        return data, "Car count must be between 0 and 500"
    available = form.get('available', defaults.get('available', 1))
    data['available'] = 1 if str(available) == '1' and data['car_count'] > 0 else 0
    return data, None


def save_car_image(file):
    """Save an uploaded image and return its static-relative path, or (None, error)."""
    if not file or file.filename == '':
        return None, "Please choose an image"
    if not allowed_file(file.filename):
        return None, "Image must be PNG, JPG, JPEG or WEBP"
    filename = secure_filename(file.filename) or 'car.jpg'
    unique_name = f"{int(datetime.now().timestamp())}_{filename}"
    file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_name))
    return f"images/{unique_name}", None


@app.route('/admin/manage_cars')
@admin_required
def manage_cars():
    cur = get_cursor()
    cur.execute("""
        SELECT c.*,
               (SELECT COUNT(*) FROM bookings b WHERE b.car_id = c.id) AS booking_count,
               c.car_count - (SELECT COUNT(*) FROM bookings b
                              WHERE b.car_id = c.id AND b.status IN ('Pending', 'Confirmed')
                                AND b.pickup_date <= CURDATE() AND b.drop_date > CURDATE())
                   AS free_today
        FROM cars c ORDER BY c.brand, c.model
    """)
    cars = cur.fetchall()
    return render_template('admin/manage_cars.html', cars=cars,
                           car_types=CAR_TYPES, fuel_types=FUEL_TYPES)


@app.route('/admin/manage_users')
@admin_required
def manage_users():
    q = request.args.get('q', '').strip()
    sql = """
        SELECT u.id, u.name, u.email, u.is_blocked,
               COUNT(b.id) AS booking_count,
               COALESCE(SUM(CASE WHEN b.status = 'Confirmed' THEN b.total_price END), 0) AS spent
        FROM users u LEFT JOIN bookings b ON b.user_id = u.id
        WHERE u.role = 'user'
    """
    params = []
    if q:
        sql += " AND (u.name LIKE %s OR u.email LIKE %s)"
        params += [f"%{q}%", f"%{q}%"]
    sql += " GROUP BY u.id ORDER BY u.name"
    cur = get_cursor()
    cur.execute(sql, tuple(params))
    return render_template('admin/manage_users.html', users=cur.fetchall(), q=q)


@app.route('/admin/toggle_user/<int:user_id>', methods=['POST'])
@admin_required
def toggle_user(user_id):
    cur = get_cursor()
    # role='user' guard: admins can't be blocked (and can't lock themselves out).
    cur.execute("UPDATE users SET is_blocked = NOT is_blocked WHERE id=%s AND role='user'",
                (user_id,))
    get_db().commit()
    if cur.rowcount:
        flash("User status updated", "success")
    else:
        flash("User not found", "error")
    return redirect(url_for('manage_users', q=request.args.get('q', '')))


@app.route('/admin/add_car', methods=['POST'])
@admin_required
def add_car():
    data, error = parse_car_form(request.form)
    if error:
        flash(error, "error")
        return redirect(url_for('manage_cars'))
    image_path, error = save_car_image(request.files.get('image'))
    if error:
        flash(error, "error")
        return redirect(url_for('manage_cars'))

    cur = get_cursor()
    cur.execute("""
        INSERT INTO cars (brand, model, car_type, fuel_type, seats, price_per_day,
                          car_count, available, image)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
    """, (data['brand'], data['model'], data['car_type'], data['fuel_type'], data['seats'],
          data['price_per_day'], data['car_count'], data['available'], image_path))
    get_db().commit()
    flash(f"{data['brand']} {data['model']} added", "success")
    return redirect(url_for('manage_cars'))


@app.route('/admin/edit_car/<int:car_id>', methods=['GET', 'POST'])
@admin_required
def edit_car(car_id):
    cur = get_cursor()
    cur.execute("SELECT * FROM cars WHERE id=%s", (car_id,))
    car = cur.fetchone()
    if not car:
        flash("Car not found", "error")
        return redirect(url_for('manage_cars'))

    if request.method == 'POST':
        data, error = parse_car_form(request.form, defaults=car)
        image_path = car['image']
        new_image = request.files.get('image')
        if not error and new_image and new_image.filename:
            image_path, error = save_car_image(new_image)
        if error:
            flash(error, "error")
            return render_template('admin/edit_car.html', car={**car, **data},
                                   car_types=CAR_TYPES, fuel_types=FUEL_TYPES)
        cur.execute("""
            UPDATE cars SET brand=%s, model=%s, car_type=%s, fuel_type=%s, seats=%s,
                            price_per_day=%s, car_count=%s, available=%s, image=%s
            WHERE id=%s
        """, (data['brand'], data['model'], data['car_type'], data['fuel_type'], data['seats'],
              data['price_per_day'], data['car_count'], data['available'], image_path, car_id))
        get_db().commit()
        flash("Car updated", "success")
        return redirect(url_for('manage_cars'))

    return render_template('admin/edit_car.html', car=car,
                           car_types=CAR_TYPES, fuel_types=FUEL_TYPES)


@app.route('/admin/delete_car/<int:car_id>', methods=['POST'])
@admin_required
def delete_car(car_id):
    cur = get_cursor()
    cur.execute("SELECT id, brand, model FROM cars WHERE id=%s", (car_id,))
    car = cur.fetchone()
    if not car:
        flash("Car not found", "error")
        return redirect(url_for('manage_cars'))
    cur.execute("SELECT COUNT(*) AS n FROM bookings WHERE car_id=%s", (car_id,))
    if cur.fetchone()['n']:
        # Deleting would orphan booking/payment history (and violates the FK).
        flash(f"{car['brand']} {car['model']} has booking history and can't be deleted. "
              "Edit it and set it to Hidden instead.", "error")
        return redirect(url_for('manage_cars'))
    cur.execute("DELETE FROM cars WHERE id=%s", (car_id,))
    get_db().commit()
    flash(f"{car['brand']} {car['model']} deleted", "success")
    return redirect(url_for('manage_cars'))


BOOKING_STATUSES = ['Pending', 'Confirmed', 'Rejected', 'Cancelled']


@app.route('/admin/manage_bookings')
@admin_required
def manage_bookings():
    status = request.args.get('status', '')
    sql = """
        SELECT b.id, u.name AS user_name, u.email AS user_email, c.brand, c.model,
               b.pickup_date, b.drop_date, b.total_price, b.status
        FROM bookings b
        JOIN users u ON b.user_id = u.id
        JOIN cars c ON b.car_id = c.id
    """
    params = []
    if status in BOOKING_STATUSES:
        sql += " WHERE b.status = %s"
        params.append(status)
    sql += " ORDER BY b.id DESC"
    cur = get_cursor()
    cur.execute(sql, tuple(params))
    bookings = cur.fetchall()
    cur.execute("SELECT status, COUNT(*) AS n FROM bookings GROUP BY status")
    counts = {r['status']: r['n'] for r in cur.fetchall()}
    return render_template('admin/manage_bookings.html', bookings=bookings, status=status,
                           statuses=BOOKING_STATUSES, counts=counts, today=date.today())


@app.route('/admin/update_booking/<int:booking_id>/<status>', methods=['POST'])
@admin_required
def update_booking(booking_id, status):
    cur = get_cursor()
    cur.execute("SELECT * FROM bookings WHERE id=%s FOR UPDATE", (booking_id,))
    booking = cur.fetchone()
    if not booking:
        flash("Booking not found", "error")
        return redirect(url_for('manage_bookings'))

    error = admin_transition_error(booking, status)
    if error:
        get_db().rollback()
        flash(error, "error")
        return redirect(request.referrer or url_for('manage_bookings'))

    # Re-activating a rejected booking must not overbook the car.
    if booking['status'] == 'Rejected' and status == 'Confirmed':
        car = lock_car(cur, booking['car_id'])
        if free_units(cur, car, booking['pickup_date'], booking['drop_date'],
                      exclude_booking_id=booking_id) <= 0:
            get_db().rollback()
            flash("No units of this car are free for those dates", "error")
            return redirect(url_for('manage_bookings'))

    cur.execute("UPDATE bookings SET status=%s WHERE id=%s", (status, booking_id))
    get_db().commit()
    flash(f"Booking #{booking_id} marked {status}", "success")
    return redirect(url_for('manage_bookings'))


@app.errorhandler(413)
def too_large(e):
    flash("That file is too large (max 5 MB)", "error")
    return redirect(request.referrer or url_for('index'))


if __name__ == '__main__':
    # Never enable debug in production: the Werkzeug debugger allows code execution.
    app.run(debug=config.DEBUG, port=config.PORT)