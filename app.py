import os
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session, flash
import mysql.connector
from werkzeug.utils import secure_filename
from datetime import datetime
from otp import genotp
from stoken import entoken,dntoken
from cmail import send_mail
load_dotenv()

app = Flask(__name__)
UPLOAD_FOLDER = os.path.join(app.root_path, 'static', 'images')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")
db = mysql.connector.connect(
    host=os.environ.get("DB_HOST", "localhost"),
    user=os.environ.get("DB_USER", "root"),
    password=os.environ.get("DB_PASSWORD", ""),
    database=os.environ.get("DB_NAME", "car_rental"),
    autocommit=True
)
def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
def get_cursor():
    return db.cursor(dictionary=True)
def admin_required():
    return session.get('role') == 'admin'
def login_required():
    return 'user_id' in session
@app.route('/')
def index():
    return render_template('index.html')
@app.route('/register',methods=['GET','POST'])
def register():
    if request.method=='POST':
        name = request.form['fullname']
        email = request.form['email']
        password = request.form['password']
        cursor = db.cursor(buffered=True)
        cursor.execute('select count(email) from users where email=%s',[email])
        email_count=cursor.fetchone()
        if email_count[0] == 0:
            gotp=genotp()
            userdata={'useremail':email,'username':name,'password':password,'gotp':gotp}
            subject='OTP for Car-Rental Application'
            body=f'Use the given otp {gotp}'
            send_mail(to=email,body=body,subject=subject)
            flash(f'OTP has been sent to given {email}')
            return redirect(url_for('otpverify',endata=entoken(data=userdata)))
        elif email_count[0]==1:
            flash(f'{email} already existed pls login')
            return redirect(url_for('login'))
        else:
            flash('something went wrong')
    return render_template('register.html')
@app.route('/otpverify/<endata>',methods=['GET','POST'])
def otpverify(endata):
    if request.method=='POST':

        user_otp=request.form['otp']
        dndata=dntoken(data=endata)
        if dndata['gotp']==user_otp:
            cursor=db.cursor()
            cursor.execute('insert into users(name,email,password) values(%s,%s,%s)',[dndata['username'],dndata['useremail'],dndata['password']])
            db.commit()
            cursor.close()
            flash(f'details registered successfully')
            return redirect(url_for('login'))
        else:
            flash('otp was incorrect')

    return render_template('otp.html')
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        if not email or not password:
            flash("Email and password required")
            return render_template('login.html')
        cur = get_cursor()
        cur.execute(
            "SELECT id, password, role, is_blocked FROM users WHERE email=%s",
            (email,)
        )
        user = cur.fetchone()
        if not user:
            flash("Email not registered")
            return render_template('login.html')
        if user['is_blocked']:
            flash("Your account has been blocked by the administrator")
            return render_template('login.html')
        if password != user['password']:
            flash("Incorrect password")
            return render_template('login.html')
        session.clear()
        session['user_id'] = user['id']
        session['role'] = user['role']
        if user['role'] == 'admin':
            return redirect(url_for('admin_dashboard'))
        else:
            return redirect(url_for('dashboard'))
    return render_template('login.html')
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))
@app.route('/dashboard')
def dashboard():
    car_type = request.args.get('type')
    fuel = request.args.get('fuel')
    seats = request.args.get('seats')
    price = request.args.get('price')
    cursor = db.cursor(dictionary=True)
    query = "SELECT * FROM cars WHERE available=1"
    values = []
    if car_type:
        query += " AND car_type=%s"
        values.append(car_type)
    if fuel:
        query += " AND fuel_type=%s"
        values.append(fuel)
    if seats:
        query += " AND seats=%s"
        values.append(seats)
    if price:
        query += " AND price_per_day <= %s"
        values.append(int(price))
    cursor.execute(query, tuple(values))
    cars = cursor.fetchall()
    return render_template('cars.html', cars=cars)
@app.route('/car/<int:car_id>', methods=['GET', 'POST'])
def car_details(car_id):
    if not login_required():
        return redirect(url_for('login'))

    cur = get_cursor()
    cur.execute("SELECT * FROM cars WHERE id=%s", (car_id,))
    car = cur.fetchone()

    if not car:
        flash("Car not found")
        return redirect(url_for('dashboard'))

    if car['car_count'] <= 0:
        flash("This car is currently unavailable")
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        pickup = request.form['pickup']
        drop = request.form['drop']

        start = datetime.strptime(pickup, "%Y-%m-%d")
        end = datetime.strptime(drop, "%Y-%m-%d")

        if end <= start:
            flash("Invalid dates")
            return redirect(request.url)

        days = (end - start).days
        total = days * car['price_per_day']

        # 1️⃣ create booking
        cur.execute("""
            INSERT INTO bookings
            (user_id, car_id, pickup_date, drop_date, total_price, status)
            VALUES (%s,%s,%s,%s,%s,'Pending')
        """, (session['user_id'], car_id, pickup, drop, total))

        booking_id = cur.lastrowid

        # 2️⃣ reduce stock
        cur.execute("""
            UPDATE cars
            SET car_count = car_count - 1
            WHERE id=%s AND car_count > 0
        """, (car_id,))

        # 3️⃣ fix availability
        cur.execute("""
            UPDATE cars
            SET available = CASE
                WHEN car_count <= 0 THEN 0
                ELSE 1
            END
            WHERE id=%s
        """, (car_id,))

        db.commit()
        return redirect(url_for('payment_page', booking_id=booking_id))

    return render_template('car_details.html', car=car)

@app.route('/payment/<int:booking_id>')
def payment_page(booking_id):
    if not login_required():
        return redirect(url_for('login'))
    cur = get_cursor()
    cur.execute("""
        SELECT b.*, c.brand, c.model, u.name, u.email
        FROM bookings b
        JOIN cars c ON b.car_id = c.id
        JOIN users u ON b.user_id = u.id
        WHERE b.id=%s AND b.user_id=%s
    """, (booking_id, session['user_id']))
    booking = cur.fetchone()
    if not booking:
        flash("Invalid payment request")
        return redirect(url_for('dashboard'))
    return render_template('payment.html', booking=booking)
@app.route('/confirm_payment/<int:booking_id>', methods=['POST'])
def confirm_payment(booking_id):
    if not login_required():
        return redirect(url_for('login'))

    cur = get_cursor()

    cur.execute("""
        SELECT car_id, total_price
        FROM bookings
        WHERE id=%s AND user_id=%s AND status='Pending'
    """, (booking_id, session['user_id']))
    booking = cur.fetchone()

    if not booking:
        flash("Invalid or completed booking")
        return redirect(url_for('my_bookings'))

    # payment
    cur.execute("""
        INSERT INTO payments
        (booking_id, user_id, amount, payment_method, payment_status)
        VALUES (%s,%s,%s,'PhonePe','Paid')
    """, (booking_id, session['user_id'], booking['total_price']))

    # confirm booking
    cur.execute("""
        UPDATE bookings SET status='Confirmed' WHERE id=%s
    """, (booking_id,))
    db.commit()
    flash("Payment successful. Booking confirmed!")
    return redirect(url_for('my_bookings'))

@app.route('/my_bookings')
def my_bookings():
    if not login_required():
        return redirect(url_for('login'))
    cur = get_cursor()
    cur.execute("""
        SELECT b.*, c.model
        FROM bookings b
        JOIN cars c ON b.car_id = c.id
        WHERE b.user_id = %s
    """, (session['user_id'],))
    bookings = cur.fetchall()
    for b in bookings:
        if b['status']:
            b['status'] = b['status'].strip().capitalize()
    return render_template('my_bookings.html', bookings=bookings)
@app.route('/cancel_booking/<int:booking_id>', methods=['POST'])
def cancel_booking(booking_id):
    if not login_required():
        return redirect(url_for('login'))

    cur = get_cursor()

    cur.execute("""
        SELECT status, car_id
        FROM bookings
        WHERE id=%s AND user_id=%s
    """, (booking_id, session['user_id']))
    booking = cur.fetchone()

    if not booking:
        flash("Booking not found")
        return redirect(url_for('my_bookings'))

    if booking['status'] != 'Pending':
        flash("You cannot cancel this booking")
        return redirect(url_for('my_bookings'))

    # cancel booking
    cur.execute("""
        UPDATE bookings
        SET status='Cancelled'
        WHERE id=%s
    """, (booking_id,))

    # restore stock
    cur.execute("""
        UPDATE cars
        SET car_count = car_count + 1,
            available = 1
        WHERE id=%s
    """, (booking['car_id'],))

    db.commit()
    flash("Booking cancelled successfully")
    return redirect(url_for('my_bookings'))

@app.route('/profile')
def profile():
    if not login_required():
        return redirect(url_for('login'))
    cur = get_cursor()
    cur.execute(
        "SELECT name, email FROM users WHERE id=%s",
        (session['user_id'],)
    )
    user = cur.fetchone()
    return render_template('profile.html', user=user)
@app.route('/update_username', methods=['POST'])
def update_username():
    if not login_required():
        return {"success": False, "message": "Unauthorized"}, 401
    new_username = request.json.get('username')
    if not new_username or len(new_username) < 3:
        return {"success": False, "message": "Username must be at least 3 characters"}
    cur = get_cursor()
    cur.execute(
        "UPDATE users SET name=%s WHERE id=%s",
        (new_username, session['user_id'])
    )
    db.commit()
    return {"success": True, "username": new_username}
@app.route('/change_password', methods=['POST'])
def change_password():
    if not login_required():
        return {"success": False, "message": "Unauthorized"}, 401
    data = request.json
    current = data.get('current')
    new = data.get('new')
    confirm = data.get('confirm')
    if new != confirm:
        return {"success": False, "message": "Passwords do not match"}
    if len(new) < 3:
        return {"success": False, "message": "Password must be at least 3 characters"}
    cur = get_cursor()
    cur.execute(
        "SELECT password FROM users WHERE id=%s",
        (session['user_id'],)
    )
    user = cur.fetchone()
    if not user or user['password'] != current:
        return {"success": False, "message": "Current password incorrect"}
    cur.execute(
        "UPDATE users SET password=%s WHERE id=%s",
        (new, session['user_id'])
    )
    db.commit()
    return {"success": True}
@app.route('/admin')
def admin_dashboard():
    if not admin_required():
        return redirect(url_for('login'))
    cur = get_cursor()
    cur.execute("SELECT COUNT(*) total_users FROM users where role='user'")
    users = cur.fetchone()
    cur.execute("SELECT COUNT(*) total_cars FROM cars")
    cars = cur.fetchone()
    cur.execute("SELECT COUNT(*) total_bookings FROM bookings")
    bookings = cur.fetchone()
    return render_template(
        'admin/admin_dashboard.html',
        users=users, cars=cars, bookings=bookings
    )
@app.route('/admin/manage_cars')
def manage_cars():
    if not admin_required():
        return redirect(url_for('login'))
    cur = get_cursor()
    cur.execute("SELECT * FROM cars")
    cars = cur.fetchall()
    return render_template('admin/manage_cars.html', cars=cars)
@app.route('/admin/manage_users')
def manage_users():
    if session.get('role') != 'admin':
        return redirect(url_for('login'))
    cursor = get_cursor()
    cursor.execute("SELECT id, name, email, is_blocked FROM users where role='user'")
    users = cursor.fetchall()
    return render_template('admin/manage_users.html', users=users)
@app.route('/admin/toggle_user/<int:user_id>', methods=['POST'])
def toggle_user(user_id):
    if session.get('role') != 'admin':
        return redirect(url_for('login'))
    cursor = get_cursor()
    cursor.execute(
        "UPDATE users SET is_blocked = NOT is_blocked WHERE id = %s",
        (user_id,)
    )
    db.commit()
    return redirect(url_for('manage_users'))
@app.route('/admin/add_car', methods=['POST'])
def add_car():
    if not admin_required():
        return redirect(url_for('login'))

    file = request.files.get('image')

    if not file or file.filename == '':
        flash("No image selected")
        return redirect(url_for('manage_cars'))

    if not allowed_file(file.filename):
        flash("Invalid image type")
        return redirect(url_for('manage_cars'))

    filename = secure_filename(file.filename)
    unique_name = f"{int(datetime.now().timestamp())}_{filename}"

    file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_name))
    image_path = f"images/{unique_name}"

    d = request.form
    car_count = int(d['car_count'])

    # ✅ availability logic
    available = 0 if car_count == 0 else 1

    cur = get_cursor()
    cur.execute("""
        INSERT INTO cars
        (brand, model, car_type, fuel_type, seats, price_per_day, car_count, available, image)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, (
        d['brand'],
        d['model'],
        d['type'],
        d['fuel'],
        d['seats'],
        d['price'],
        car_count,
        available,
        image_path
    ))

    db.commit()
    flash("Car added successfully")
    return redirect(url_for('manage_cars'))

@app.route('/admin/edit_car/<int:car_id>', methods=['GET', 'POST'])
def edit_car(car_id):
    if not admin_required():
        return redirect(url_for('login'))

    cur = get_cursor()
    cur.execute("SELECT * FROM cars WHERE id=%s", (car_id,))
    car = cur.fetchone()

    if not car:
        flash("Car not found")
        return redirect(url_for('manage_cars'))

    if request.method == 'POST':
        brand = request.form['brand']
        model = request.form['model']
        price = request.form['price']
        car_count = int(request.form['car_count'])
        available = int(request.form['available'])

        # 🔒 enforce consistency
        if car_count <= 0:
            available = 0

        cur.execute("""
            UPDATE cars
            SET brand=%s,
                model=%s,
                price_per_day=%s,
                car_count=%s,
                available=%s
            WHERE id=%s
        """, (brand, model, price, car_count, available, car_id))

        db.commit()
        flash("Car updated successfully")
        return redirect(url_for('manage_cars'))

    return render_template('admin/edit_car.html', car=car)

@app.route('/admin/delete_car/<int:car_id>', methods=['POST', 'GET'])
def delete_car(car_id):
    if not admin_required():
        return redirect(url_for('login'))
    cur = get_cursor()
    cur.execute("SELECT id FROM cars WHERE id=%s", (car_id,))
    car = cur.fetchone()
    if not car:
        flash("Car not found")
        return redirect(url_for('manage_cars'))
    cur.execute("DELETE FROM cars WHERE id=%s", (car_id,))
    db.commit()
    flash("Car deleted successfully")
    return redirect(url_for('manage_cars'))
@app.route('/admin/manage_bookings')
def manage_bookings():
    if session.get('role') != 'admin':
        return redirect(url_for('login'))
    cur = get_cursor()
    cur.execute("""
    SELECT 
    b.id,
    u.name AS user_name,
    c.brand,
    c.model,
    c.car_count,
    c.available,
    b.pickup_date,
    b.drop_date,
    b.total_price,
    b.status
    FROM bookings b
    JOIN users u ON b.user_id = u.id
    JOIN cars c ON b.car_id = c.id
    ORDER BY b.id DESC

    """)
    bookings = cur.fetchall()
    return render_template('admin/manage_bookings.html', bookings=bookings)
@app.route('/admin/update_booking/<int:booking_id>/<status>', methods=['POST'])
def update_booking(booking_id, status):
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    if status not in ['Confirmed', 'Rejected']:
        return redirect(url_for('manage_bookings'))

    cur = get_cursor()

    cur.execute("""
        SELECT status, car_id
        FROM bookings
        WHERE id=%s
    """, (booking_id,))
    booking = cur.fetchone()

    if not booking:
        flash("Booking not found")
        return redirect(url_for('manage_bookings'))

    old_status = booking['status']
    car_id = booking['car_id']

    # Pending → Rejected
    if old_status == 'Pending' and status == 'Rejected':
        cur.execute("""
            UPDATE cars
            SET car_count = car_count + 1,
                available = 1
            WHERE id=%s
        """, (car_id,))

    # Confirmed → Rejected
    elif old_status == 'Confirmed' and status == 'Rejected':
        cur.execute("""
            UPDATE cars
            SET car_count = car_count + 1,
                available = 1
            WHERE id=%s
        """, (car_id,))

    # Rejected → Confirmed
    elif old_status == 'Rejected' and status == 'Confirmed':
        cur.execute("""
            UPDATE cars
            SET car_count = car_count - 1
            WHERE id=%s AND car_count > 0
        """, (car_id,))

        cur.execute("""
            UPDATE cars
            SET available = CASE
                WHEN car_count <= 0 THEN 0
                ELSE 1
            END
            WHERE id=%s
        """, (car_id,))

    # update booking status
    cur.execute("""
        UPDATE bookings
        SET status=%s
        WHERE id=%s
    """, (status, booking_id))

    db.commit()
    flash(f"Booking updated to {status}")
    return redirect(url_for('manage_bookings'))

if __name__ == '__main__':
    app.run(debug=os.environ.get("FLASK_DEBUG", "1") == "1", use_reloader=True)