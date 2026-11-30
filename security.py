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


class LoginThrottle:
    """In-memory limiter for failed logins, keyed by (email, ip).

    After `max_failures` failures within `window` seconds the key is locked for the
    rest of the window. Per-process only, which is fine for a single-server app.
    """

    def __init__(self, max_failures=5, window=300, clock=None):
        import time
        self.max_failures = max_failures
        self.window = window
        self.clock = clock or time.monotonic
        self._failures = {}

    def _recent(self, key):
        now = self.clock()
        hits = [t for t in self._failures.get(key, []) if now - t < self.window]
        if hits:
            self._failures[key] = hits
        else:
            self._failures.pop(key, None)
        return hits

    def retry_after(self, key):
        """Seconds until `key` may try again, or 0 if not locked."""
        hits = self._recent(key)
        if len(hits) < self.max_failures:
            return 0
        return max(1, int(self.window - (self.clock() - hits[0])))

    def fail(self, key):
        self._recent(key)
        self._failures.setdefault(key, []).append(self.clock())

    def reset(self, key):
        self._failures.pop(key, None)
