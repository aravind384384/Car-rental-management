from itsdangerous import URLSafeTimedSerializer

import config

salt = 'OTPverifyadmin'


def entoken(data):
    serializer = URLSafeTimedSerializer(config.SECRET_KEY)
    return serializer.dumps(data, salt=salt)


def dntoken(data):
    serializer = URLSafeTimedSerializer(config.SECRET_KEY)
    return serializer.loads(data, salt=salt, max_age=60)
