"""One-time password helpers for email verification."""
import hashlib
import hmac
import secrets

import config

OTP_LENGTH = 6
OTP_TTL_SECONDS = 10 * 60
OTP_MAX_ATTEMPTS = 5


def genotp():
    """Cryptographically random numeric OTP, e.g. '048213'."""
    return ''.join(secrets.choice('0123456789') for _ in range(OTP_LENGTH))


def hash_otp(otp, email):
    """Keyed hash so the OTP itself never has to leave the server."""
    msg = f"{email.lower()}:{otp}".encode('utf-8')
    return hmac.new(config.SECRET_KEY.encode('utf-8'), msg, hashlib.sha256).hexdigest()


def check_otp(otp, email, expected_hash):
    return hmac.compare_digest(hash_otp(otp.strip(), email), expected_hash)
