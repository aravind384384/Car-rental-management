-- Database schema for the Car Rental app (MySQL 8+)
CREATE DATABASE IF NOT EXISTS car_rental;
USE car_rental;

CREATE TABLE IF NOT EXISTS users (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    email       VARCHAR(150) NOT NULL UNIQUE,
    password    VARCHAR(255) NOT NULL,
    role        ENUM('user', 'admin') NOT NULL DEFAULT 'user',
    is_blocked  BOOLEAN NOT NULL DEFAULT FALSE,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS cars (
    id             INT AUTO_INCREMENT PRIMARY KEY,
    brand          VARCHAR(50)  NOT NULL,
    model          VARCHAR(50)  NOT NULL,
    car_type       VARCHAR(30)  NOT NULL,   -- e.g. Hatchback, Sedan, SUV, MPV
    fuel_type      VARCHAR(20)  NOT NULL,   -- e.g. Petrol, Diesel, Hybrid, Electric
    seats          INT          NOT NULL,
    price_per_day  INT          NOT NULL,
    car_count      INT          NOT NULL DEFAULT 1,
    available      BOOLEAN      NOT NULL DEFAULT TRUE,
    image          VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS bookings (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    user_id      INT NOT NULL,
    car_id       INT NOT NULL,
    pickup_date  DATE NOT NULL,
    drop_date    DATE NOT NULL,
    total_price  INT  NOT NULL,
    status       VARCHAR(20) NOT NULL DEFAULT 'Pending',  -- Pending / Confirmed / Rejected / Cancelled
    created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (car_id)  REFERENCES cars(id)  ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS payments (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    booking_id      INT NOT NULL,
    user_id         INT NOT NULL,
    amount          INT NOT NULL,
    payment_method  VARCHAR(30) NOT NULL,
    payment_status  VARCHAR(20) NOT NULL,
    paid_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (booking_id) REFERENCES bookings(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id)    REFERENCES users(id)    ON DELETE CASCADE
);

-- Sample cars (images live in static/images)
INSERT INTO cars (brand, model, car_type, fuel_type, seats, price_per_day, car_count, available, image) VALUES
('Maruti',  'Swift',         'Hatchback', 'Petrol', 5, 1800, 3, 1, 'images/swift.jpg'),
('Maruti',  'Baleno',        'Hatchback', 'Petrol', 5, 2000, 2, 1, 'images/baleno.jpg'),
('Tata',    'Tiago',         'Hatchback', 'Petrol',    5, 1500, 2, 1, 'images/tiago.jpg'),
('Hyundai', 'i20',           'Hatchback', 'Petrol', 5, 2100, 2, 1, 'images/i20.jpg'),
('Honda',   'Amaze',         'Sedan',     'Petrol', 5, 2300, 2, 1, 'images/amaze.jpg'),
('Honda',   'City',          'Sedan',     'Petrol', 5, 2800, 1, 1, 'images/1767033601_city.jpg'),
('Hyundai', 'Creta',         'SUV',       'Diesel', 5, 3200, 2, 1, 'images/creta.jpg'),
('Mahindra','Thar',          'SUV',       'Diesel', 5, 3500, 1, 1, 'images/thar.jpg'),
('Maruti',  'Ertiga',        'MPV',       'Petrol',    7, 2700, 2, 1, 'images/ertiga.jpg'),
('Kia',     'Carens',        'MPV',       'Diesel', 7, 3000, 2, 1, 'images/carens.jpg'),
('Toyota',  'Innova Crysta', 'MPV',       'Diesel', 7, 4000, 1, 1, 'images/crysta.jpg');
