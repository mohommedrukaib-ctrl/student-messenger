import os
from pathlib import Path
import dj_database_url
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

# -----------------------------------------------------------------------------
# CORE SECURITY & ENVIRONMENT
# -----------------------------------------------------------------------------
SECRET_KEY = os.getenv('SECRET_KEY', 'django-insecure-dev-key-change-in-production')
DEBUG = os.getenv('DEBUG', 'False').lower() in ('true', '1', 'yes')

# Host parsing
_raw_hosts = os.getenv('ALLOWED_HOSTS', '*')
ALLOWED_HOSTS = [h.strip() for h in _raw_hosts.split(',') if h.strip()]

# -----------------------------------------------------------------------------
# AUTHENTICATION & SESSION SECURITY
# -----------------------------------------------------------------------------
LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'dashboard'
LOGOUT_REDIRECT_URL = 'login'

# Persistent Login with Security Constraints
SESSION_COOKIE_AGE = 86400 * 7  # 7 Days persistent login
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_COOKIE_HTTPONLY = True  # Prevents JS/XSS scripts from stealing session tokens
CSRF_COOKIE_HTTPONLY = False   # Set to False so HTMX can read csrftoken cookie
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'

# -----------------------------------------------------------------------------
# CSRF & TRUSTED ORIGINS
# -----------------------------------------------------------------------------
CSRF_TRUSTED_ORIGINS = [
    'http://localhost:8000',
    'http://127.0.0.1:8000',
    'https://*.trycloudflare.com',
    'https://*.ngrok-free.app',
    'https://*.onrender.com',
]

# Allow adding custom domains dynamically via .env (comma-separated)
_extra_origins = os.getenv('CSRF_TRUSTED_ORIGINS', '')
if _extra_origins:
    CSRF_TRUSTED_ORIGINS.extend([o.strip() for o in _extra_origins.split(',') if o.strip()])

# -----------------------------------------------------------------------------
# PRODUCTION SSL / TLS ENFORCEMENT & HARDENING (ACTIVE WHEN DEBUG = False)
# -----------------------------------------------------------------------------
if not DEBUG:
    # Tell Django it's behind a secure reverse proxy (Cloudflare, Render, Nginx, etc.)
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = True
    
    # Encrypted cookie transmission only
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    
    # Browser defenses
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = 'DENY'
    
    # HTTP Strict Transport Security (HSTS) - 1 Year
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

# -----------------------------------------------------------------------------
# APPS & MIDDLEWARE
# -----------------------------------------------------------------------------
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'core',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',  # High-performance static assets
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'student_messenger.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'student_messenger.wsgi.application'

# -----------------------------------------------------------------------------
# DATABASE CONFIGURATION (SUPABASE CLOUD / LOCAL POSTGRES / SQLITE)
# -----------------------------------------------------------------------------
DB_MODE = os.getenv('DB_MODE', 'local').lower()

if DB_MODE == 'supabase':
    DATABASES = {
        'default': dj_database_url.parse(
            os.getenv('SUPABASE_DATABASE_URL', ''),
            conn_max_age=600,
            ssl_require=True,
        )
    }
elif DB_MODE == 'sqlite':
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.getenv('LOCAL_DB_NAME', 'student_messenger'),
            'USER': os.getenv('LOCAL_DB_USER', 'postgres'),
            'PASSWORD': os.getenv('LOCAL_DB_PASSWORD', 'postgres'),
            'HOST': os.getenv('LOCAL_DB_HOST', '127.0.0.1'),
            'PORT': os.getenv('LOCAL_DB_PORT', '5432'),
            'CONN_MAX_AGE': 60,
        }
    }

# -----------------------------------------------------------------------------
# INTERNATIONALIZATION & TIMEZONE
# -----------------------------------------------------------------------------
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Colombo'
USE_I18N = True
USE_TZ = True

# -----------------------------------------------------------------------------
# STATIC FILES (WHITENOISE OPTIMIZED STORAGE)
# -----------------------------------------------------------------------------
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

# -----------------------------------------------------------------------------
# HARDWARE GATEWAY SECURITY
# -----------------------------------------------------------------------------
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
DEVICE_PAIRING_SECRET = os.getenv('DEVICE_PAIRING_SECRET', 'SM-2025')