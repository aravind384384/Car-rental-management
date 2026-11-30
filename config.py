"""Central configuration loaded from environment variables / .env file."""
import os
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, '.env'))

SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-insecure-key')
DEBUG = os.environ.get('FLASK_DEBUG', '0').lower() in ('1', 'true', 'yes')
PORT = int(os.environ.get('PORT', '5000'))

DB_CONFIG = {
    'host': os.environ.get('DB_HOST', 'localhost'),
    'user': os.environ.get('DB_USER', 'root'),
    'password': os.environ.get('DB_PASSWORD', ''),
    'database': os.environ.get('DB_NAME', 'car_rental'),
}

# MAIL_USERNAME is the documented name; MAIL_USER is accepted for older .env files.
MAIL_USER = os.environ.get('MAIL_USERNAME') or os.environ.get('MAIL_USER', '')
MAIL_APP_PASSWORD = os.environ.get('MAIL_APP_PASSWORD', '')
