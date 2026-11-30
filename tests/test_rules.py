"""Unit tests for the pure business rules (no database needed).

Run from the car_rental/ folder:
    python -m unittest discover -s tests -v
"""
import os
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bookings import (ADMIN_TRANSITIONS, MAX_RENTAL_DAYS,  # noqa: E402
                      admin_transition_error, validate_range)
from otp import OTP_LENGTH, check_otp, genotp, hash_otp  # noqa: E402
from security import (LoginThrottle, hash_password, is_hashed,  # noqa: E402
                      password_problem, verify_password)

TODAY = date(2026, 6, 15)


def d(offset):
    return (TODAY + timedelta(days=offset)).isoformat()


class ValidateRangeTests(unittest.TestCase):
    def check(self, pickup, drop):
        return validate_range(pickup, drop, today=TODAY)[2]

    def test_valid_range(self):
        p, dr, err = validate_range(d(1), d(4), today=TODAY)
        self.assertIsNone(err)
        self.assertEqual((dr - p).days, 3)

    def test_same_day_pickup_allowed(self):
        self.assertIsNone(self.check(d(0), d(1)))

    def test_past_pickup_rejected(self):
        self.assertIn("past", self.check(d(-1), d(2)))

    def test_drop_must_be_after_pickup(self):
        self.assertIn("after", self.check(d(3), d(3)))
        self.assertIn("after", self.check(d(3), d(2)))

    def test_max_length(self):
        self.assertIsNone(self.check(d(0), d(MAX_RENTAL_DAYS)))
        self.assertIn(str(MAX_RENTAL_DAYS), self.check(d(0), d(MAX_RENTAL_DAYS + 1)))

    def test_malformed_dates(self):
        for bad in ('', None, 'tomorrow', '2026-13-01', '15/06/2026'):
            self.assertIn("valid", self.check(bad, d(2)))


class TransitionTests(unittest.TestCase):
    def test_cancelled_is_final(self):
        self.assertFalse(any(src == 'Cancelled' for src, _ in ADMIN_TRANSITIONS))

    def test_expected_moves(self):
        self.assertIn(('Pending', 'Confirmed'), ADMIN_TRANSITIONS)
        self.assertIn(('Confirmed', 'Rejected'), ADMIN_TRANSITIONS)
        self.assertNotIn(('Confirmed', 'Pending'), ADMIN_TRANSITIONS)


class AdminTransitionErrorTests(unittest.TestCase):
    def booking(self, status, pickup, drop):
        return {'status': status, 'pickup_date': TODAY + timedelta(days=pickup),
                'drop_date': TODAY + timedelta(days=drop)}

    def err(self, b, new):
        return admin_transition_error(b, new, today=TODAY)

    def test_future_booking_moves_freely(self):
        self.assertIsNone(self.err(self.booking('Pending', 2, 4), 'Confirmed'))
        self.assertIsNone(self.err(self.booking('Confirmed', 2, 4), 'Rejected'))
        self.assertIsNone(self.err(self.booking('Rejected', 2, 4), 'Confirmed'))

    def test_completed_trip_cannot_be_rejected(self):
        self.assertIn("completed", self.err(self.booking('Confirmed', -5, -1), 'Rejected'))
        self.assertIn("completed", self.err(self.booking('Confirmed', -5, 0), 'Rejected'))

    def test_ongoing_trip_can_still_be_rejected(self):
        self.assertIsNone(self.err(self.booking('Confirmed', -1, 2), 'Rejected'))

    def test_cannot_confirm_after_pickup_date(self):
        self.assertIn("pickup date", self.err(self.booking('Rejected', -1, 2), 'Confirmed'))

    def test_invalid_transition(self):
        self.assertIn("Can't", self.err(self.booking('Cancelled', 2, 4), 'Confirmed'))


class PasswordTests(unittest.TestCase):
    def test_hash_roundtrip(self):
        h = hash_password('s3cret!!')
        self.assertTrue(is_hashed(h))
        self.assertNotIn('s3cret', h)
        self.assertTrue(verify_password('s3cret!!', h))
        self.assertFalse(verify_password('wrong', h))

    def test_legacy_plaintext_still_verifies(self):
        self.assertFalse(is_hashed('legacy-pw1'))
        self.assertTrue(verify_password('legacy-pw1', 'legacy-pw1'))
        self.assertFalse(verify_password('legacy-pw2', 'legacy-pw1'))

    def test_empty_inputs(self):
        self.assertFalse(verify_password('x', None))
        self.assertFalse(verify_password(None, hash_password('x' * 6)))

    def test_password_policy(self):
        self.assertIsNotNone(password_problem('12345'))
        self.assertIsNotNone(password_problem(''))
        self.assertIsNone(password_problem('123456'))


class ThrottleTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        self.t = LoginThrottle(max_failures=3, window=60, clock=lambda: self.now)

    def test_locks_after_max_failures_and_expires(self):
        for _ in range(3):
            self.assertEqual(self.t.retry_after('k'), 0)
            self.t.fail('k')
        self.assertGreater(self.t.retry_after('k'), 0)
        self.now += 61
        self.assertEqual(self.t.retry_after('k'), 0)

    def test_reset_and_isolation(self):
        for _ in range(3):
            self.t.fail('a')
        self.assertEqual(self.t.retry_after('b'), 0)
        self.t.reset('a')
        self.assertEqual(self.t.retry_after('a'), 0)


class OtpTests(unittest.TestCase):
    def test_format(self):
        for _ in range(50):
            code = genotp()
            self.assertEqual(len(code), OTP_LENGTH)
            self.assertTrue(code.isdigit())

    def test_hash_check(self):
        h = hash_otp('123456', 'User@Example.com')
        self.assertNotIn('123456', h)
        self.assertTrue(check_otp(' 123456 ', 'user@example.com', h))
        self.assertFalse(check_otp('123457', 'user@example.com', h))
        self.assertFalse(check_otp('123456', 'other@example.com', h))


class CsrfTests(unittest.TestCase):
    def setUp(self):
        from flask import Flask
        import csrf
        app = Flask(__name__)
        app.secret_key = 'test'
        csrf.init_app(app)

        @app.route('/', methods=['GET', 'POST'])
        def index():
            return {'token': csrf.get_token()}

        self.client = app.test_client()

    def test_post_requires_matching_token(self):
        token = self.client.get('/').json['token']
        self.assertEqual(self.client.post('/', data={'csrf_token': token}).status_code, 200)
        self.assertEqual(self.client.post('/', data={'csrf_token': 'nope'}).status_code, 302)
        self.assertEqual(self.client.post('/').status_code, 302)
        self.assertEqual(self.client.post('/', json={}).status_code, 400)
        self.assertEqual(self.client.post('/', json={}, headers={'X-CSRFToken': token}).status_code, 200)


if __name__ == '__main__':
    unittest.main()
