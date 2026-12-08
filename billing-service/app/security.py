import os, hmac
import jwt, httpx
from fastapi import Depends, HTTPException, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

KEY = os.environ['INTERNAL_API_KEY']
CUSTOMER_URL = os.environ.get('CUSTOMER_SERVICE_URL','http://customer-service:8001')
bearer = HTTPBearer(auto_error=False)

def require_internal(x_internal_api_key: str | None = Header(default=None)):
    if not x_internal_api_key or not hmac.compare_digest(KEY, x_internal_api_key):
        raise HTTPException(403, 'Forbidden')

def current_customer(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not credentials:
        raise HTTPException(401, 'Authentication required')
    token = credentials.credentials
    try:
        claims = jwt.decode(token, os.environ['JWT_SECRET'], algorithms=['HS256'], issuer='sri-care', audience='sri-care-api', options={'require':['sub','ver','iat','exp','iss','aud']})
        cid = int(claims['sub'])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(401, 'Invalid or expired access token')
    try:
        r = httpx.get(CUSTOMER_URL+'/internal/session', headers={'X-Internal-API-Key':KEY,'Authorization':'Bearer '+token}, timeout=3)
        if r.status_code in (401,403): raise HTTPException(401, 'Session expired')
        r.raise_for_status()
        if r.json()['customer_id'] != cid: raise HTTPException(401, 'Invalid session')
    except (httpx.HTTPError, ValueError, KeyError):
        raise HTTPException(503, 'Session validation unavailable')
    return cid
