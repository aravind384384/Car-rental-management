"""Password hashing helpers (bcrypt) with transparent upgrade of legacy plaintext passwords."""
import hmac

import bcrypt

MIN_PASSWORD_LENGTH = 6


def hash_password(password):
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')


def is_hashed(stored):
    return bool(stored) and stored.startswith(('$2a$', '$2b$', '$2y$'))


def verify_password(password, stored):
    """Return True if `password` matches `stored` (bcrypt hash or legacy plaintext)."""
    if not stored or password is None:
        return False
    if is_hashed(stored):
        try:
            return bcrypt.checkpw(password.encode('utf-8'), stored.encode('utf-8'))
        except ValueError:
            return False
    # Legacy plaintext row: constant-time compare; caller should re-hash on success.
    return hmac.compare_digest(password.encode('utf-8'), stored.encode('utf-8'))


def password_problem(password):
    """Return an error message if the password is too weak, else None."""
    if not password or len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters"
    return None
