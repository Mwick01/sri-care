"""Authentication primitives. Never log passwords, OTPs or bearer tokens."""
import os
import hmac
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from fastapi import HTTPException

SECRET = os.environ['JWT_SECRET']
INTERNAL_KEY = os.environ['INTERNAL_API_KEY']
ISSUER = 'sri-care'
AUDIENCE = 'sri-care-api'
ACCESS_SECONDS = 3600
hasher = PasswordHasher()

def password_hash(password):
    return hasher.hash(password)

def password_matches(encoded, password):
    try:
        return hasher.verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False

def digest(value, purpose):
    return hmac.new(SECRET.encode(), (purpose + ':' + value).encode(), hashlib.sha256).hexdigest()

def matches(encoded, value, purpose):
    return bool(encoded) and hmac.compare_digest(encoded, digest(value, purpose))

def make_otp():
    return f'{secrets.randbelow(1_000_000):06d}'

def make_token(customer_id, version):
    now = datetime.now(timezone.utc)
    return jwt.encode({'sub':str(customer_id), 'ver':version, 'iss':ISSUER, 'aud':AUDIENCE,
                       'iat':now, 'exp':now + timedelta(seconds=ACCESS_SECONDS)}, SECRET, algorithm='HS256')

def decode_token(token):
    try:
        claims = jwt.decode(token, SECRET, algorithms=['HS256'], issuer=ISSUER, audience=AUDIENCE,
                            options={'require':['sub','ver','iat','exp','iss','aud']})
        return int(claims['sub']), int(claims['ver'])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(401, 'Invalid or expired access token', headers={'WWW-Authenticate':'Bearer'})

def verify_internal(key):
    if not key or not hmac.compare_digest(key, INTERNAL_KEY):
        raise HTTPException(403, 'Forbidden')
