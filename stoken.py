import os
from itsdangerous import URLSafeTimedSerializer

salt = 'OTPverifyadmin'
secret_key = os.environ.get('TOKEN_SECRET', 'dev-token-secret-change-me')


def entoken(data):
    serializer = URLSafeTimedSerializer(secret_key)
    return serializer.dumps(data, salt=salt)


def dntoken(data):
    serializer = URLSafeTimedSerializer(secret_key)
    # OTP tokens expire after 60 seconds
    return serializer.loads(data, salt=salt, max_age=60)
