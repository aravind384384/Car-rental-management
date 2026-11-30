-- Optional sample fleet (images are in static/images). Usage: mysql -u root -p car_rental < seed.sql
INSERT INTO cars (brand, model, car_type, fuel_type, seats, price_per_day, image, available, car_count) VALUES
  ('Toyota', 'Innova', 'MPV', 'Hybrid', 8, 6000, 'images/crysta.jpg', 1, 2),
  ('Honda', 'Amaze', 'Sedan', 'Petrol', 5, 2000, 'images/amaze.jpg', 1, 2),
  ('Kia', 'Carens', 'MPV', 'Petrol', 7, 3000, 'images/carens.jpg', 1, 2),
  ('Maruti Suzuki', 'Ertiga', 'MPV', 'Petrol', 7, 3200, 'images/ertiga.jpg', 1, 2),
  ('Mahindra', 'Thar', 'SUV', 'Diesel', 5, 4600, 'images/thar.jpg', 1, 2),
  ('Hyundai', 'Creta', 'SUV', 'Hybrid', 5, 4000, 'images/creta.jpg', 1, 2),
  ('Hyundai', 'i20', 'Hatchback', 'Petrol', 5, 1500, 'images/i20.jpg', 1, 2),
  ('Maruti Suzuki', 'Swift', 'Hatchback', 'Petrol', 5, 1800, 'images/swift.jpg', 1, 2),
  ('Tata', 'Tiago', 'Hatchback', 'Petrol', 5, 1700, 'images/tiago.jpg', 1, 2),
  ('Maruti Suzuki', 'Baleno', 'Hatchback', 'Petrol', 5, 1800, 'images/baleno.jpg', 1, 2),
  ('Honda', 'City', 'Sedan', 'Petrol', 5, 2400, 'images/1767033601_city.jpg', 1, 2);
