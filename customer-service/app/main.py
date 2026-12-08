from datetime import datetime, timedelta, timezone
import os, re, secrets, smtplib, uuid
from email.message import EmailMessage
from typing import Annotated
from fastapi import FastAPI, HTTPException, Depends, Header, BackgroundTasks
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
import httpx
from .database import engine
from .security import (password_hash, password_matches, digest, matches, make_otp,
                       make_token, decode_token, verify_internal, ACCESS_SECONDS)
from .events import publish_event

app = FastAPI(title='Sri-Care customer-service')
bearer = HTTPBearer(auto_error=False)
PROVISIONING_URL = os.getenv('PROVISIONING_URL','http://mock-provisioning:8004')
GENERIC_OTP = {'message':'If the number is eligible, a verification code will be sent.'}

def utcnow(): return datetime.now(timezone.utc).replace(tzinfo=None)
def one(conn, sql, **params): return conn.execute(text(sql),params).mappings().first()
def many(conn, sql, **params): return [dict(r) for r in conn.execute(text(sql),params).mappings()]
def run(conn, sql, **params): return conn.execute(text(sql),params)

def send_demo_sms(number, code, purpose):
    # This local-only inbox is not real SMS delivery.
    msg = EmailMessage()
    msg['From'] = 'sri-care@example.test'
    msg['To'] = f'{number}@sms.example.test'
    msg['Subject'] = f'Sri-Care simulated SMS - {purpose}'
    msg.set_content(f'Your Sri-Care verification code is {code}. It expires in 5 minutes. DEMO ONLY.')
    with smtplib.SMTP(os.getenv('SMTP_HOST','mailpit'),int(os.getenv('SMTP_PORT','1025')),timeout=4) as smtp:
        smtp.send_message(msg)

class Mobile(BaseModel):
    mobile_number: str
    @field_validator('mobile_number')
    @classmethod
    def normalize(cls, value):
        value = re.sub(r'[\s-]','',value)
        if value.startswith('+94'): value = '0'+value[3:]
        if not re.fullmatch(r'07\d{8}',value): raise ValueError('Enter a Sri Lankan mobile number')
        return value

class OTPRequest(Mobile):
    otp: str = Field(pattern=r'^\d{6}$')

Password = Annotated[str, Field(min_length=8,max_length=128)]
class Registration(Mobile):
    verification_token: str = Field(min_length=20,max_length=128)
    password: Password
class Login(Mobile):
    password: str = Field(min_length=1,max_length=128)
class Reset(OTPRequest):
    new_password: Password
class Change(BaseModel):
    current_password: str = Field(min_length=1,max_length=128)
    new_password: Password

@app.get('/health')
def health():
    try:
        with engine.connect() as c: c.execute(text('SELECT 1'))
    except SQLAlchemyError: raise HTTPException(503,'Database unavailable')
    return {'service':'customer-service','status':'ok','database':'connected','phase':'customer'}

def get_customer(c, mobile):
    return one(c,'SELECT * FROM customers WHERE mobile_number=:mobile FOR UPDATE',mobile=mobile)

def get_account(c, cid):
    return one(c,'SELECT * FROM accounts WHERE customer_id=:cid',cid=cid)

def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if credentials is None: raise HTTPException(401,'Authentication required',headers={'WWW-Authenticate':'Bearer'})
    cid, version = decode_token(credentials.credentials)
    with engine.connect() as c:
        row = one(c,'''SELECT c.customer_id,c.full_name,c.mobile_number,c.email,c.status,a.token_version
                      FROM customers c JOIN accounts a ON a.customer_id=c.customer_id WHERE c.customer_id=:cid''',cid=cid)
    if not row or row['status']!='ACTIVE' or row['token_version']!=version:
        raise HTTPException(401,'Session invalid',headers={'WWW-Authenticate':'Bearer'})
    return dict(row)

def request_otp(mobile, purpose):
    now=utcnow(); code=make_otp(); otp_id=None
    with engine.begin() as c:
        customer=get_customer(c,mobile)
        if not customer or customer['status']!='ACTIVE': return GENERIC_OTP
        cid=customer['customer_id']; account=get_account(c,cid)
        if (purpose=='REGISTRATION' and account) or (purpose=='PASSWORD_RESET' and not account): return GENERIC_OTP
        latest=one(c,'''SELECT * FROM otp_codes WHERE customer_id=:cid AND purpose=:purpose
                       ORDER BY otp_id DESC LIMIT 1''',cid=cid,purpose=purpose)
        if latest and latest['created_at'] > now-timedelta(seconds=60): return GENERIC_OTP
        count=one(c,'''SELECT COUNT(*) AS n FROM otp_codes WHERE customer_id=:cid AND purpose=:purpose
                       AND created_at>=:start''',cid=cid,purpose=purpose,start=now-timedelta(hours=1))['n']
        if count>=5: return GENERIC_OTP
        run(c,'UPDATE otp_codes SET used=TRUE WHERE customer_id=:cid AND purpose=:purpose AND used=FALSE',cid=cid,purpose=purpose)
        result=run(c,'''INSERT INTO otp_codes(customer_id,otp_hash,purpose,expires_at,created_at)
                  VALUES(:cid,:hash,:purpose,:expires,:now)''',cid=cid,hash=digest(code,f'{purpose}:{cid}'),purpose=purpose,expires=now+timedelta(minutes=5),now=now)
        otp_id=result.lastrowid
    try: send_demo_sms(mobile,code,purpose)
    except (OSError,smtplib.SMTPException):
        with engine.begin() as c: run(c,'UPDATE otp_codes SET used=TRUE WHERE otp_id=:id',id=otp_id)
        # Avoid leaking whether a number exists.
        return GENERIC_OTP
    return GENERIC_OTP

@app.post('/auth/register/request-otp')
def registration_otp(body:Mobile): return request_otp(body.mobile_number,'REGISTRATION')
@app.post('/auth/password/forgot')
def forgot(body:Mobile): return request_otp(body.mobile_number,'PASSWORD_RESET')

def find_otp(c,cid,purpose):
    return one(c,'''SELECT * FROM otp_codes WHERE customer_id=:cid AND purpose=:purpose
                     ORDER BY otp_id DESC LIMIT 1 FOR UPDATE''',cid=cid,purpose=purpose)

def check_otp(c, cid, purpose, supplied):
    otp=find_otp(c,cid,purpose)
    if not otp or otp['used'] or otp['verified_at'] or otp['attempts']>=5 or otp['expires_at']<=utcnow(): return None
    if not matches(otp['otp_hash'],supplied,f'{purpose}:{cid}'):
        run(c,'UPDATE otp_codes SET attempts=attempts+1, used=IF(attempts>=5,TRUE,used) WHERE otp_id=:id',id=otp['otp_id'])
        return None
    return otp

@app.post('/auth/register/verify-otp')
def verify_registration(body:OTPRequest):
    token=None
    with engine.begin() as c:
        customer=get_customer(c,body.mobile_number)
        if customer and customer['status']=='ACTIVE' and not get_account(c,customer['customer_id']):
            cid=customer['customer_id']; otp=check_otp(c,cid,'REGISTRATION',body.otp)
            if otp:
                token=secrets.token_urlsafe(32)
                run(c,'''UPDATE otp_codes SET verification_token_hash=:hash,verified_at=:now
                         WHERE otp_id=:id''',hash=digest(token,f'registration:{cid}'),now=utcnow(),id=otp['otp_id'])
    if not token: raise HTTPException(400,'Invalid or expired verification code')
    return {'verification_token':token,'message':'Mobile number verified'}

@app.post('/auth/register',status_code=201)
def register(body:Registration):
    with engine.begin() as c:
        customer=get_customer(c,body.mobile_number)
        if not customer or customer['status']!='ACTIVE': raise HTTPException(400,'Registration not available')
        cid=customer['customer_id']
        if get_account(c,cid): raise HTTPException(409,'Account already registered')
        otp=find_otp(c,cid,'REGISTRATION')
        if not otp or otp['used'] or not otp['verified_at'] or otp['expires_at']<=utcnow() or not matches(otp['verification_token_hash'],body.verification_token,f'registration:{cid}'):
            raise HTTPException(400,'Invalid or expired registration token')
        run(c,'INSERT INTO accounts(customer_id,password_hash) VALUES(:cid,:hash)',cid=cid,hash=password_hash(body.password))
        run(c,'UPDATE otp_codes SET used=TRUE WHERE otp_id=:id',id=otp['otp_id'])
    return {'message':'Account created successfully'}

# Dummy hash helps avoid an obvious password-check timing difference for absent accounts.
DUMMY_HASH=password_hash(secrets.token_urlsafe(32))
@app.post('/auth/login')
def login(body:Login):
    with engine.connect() as c:
        row=one(c,'''SELECT c.customer_id,c.status,a.password_hash,a.token_version FROM customers c
                     JOIN accounts a ON a.customer_id=c.customer_id WHERE c.mobile_number=:mobile''',mobile=body.mobile_number)
    valid=password_matches(row['password_hash'] if row else DUMMY_HASH,body.password)
    if not valid or not row or row['status']!='ACTIVE': raise HTTPException(401,'Invalid mobile number or password')
    return {'access_token':make_token(row['customer_id'],row['token_version']),'token_type':'bearer','expires_in':ACCESS_SECONDS}

@app.post('/auth/password/reset')
def reset(body:Reset):
    success=False
    with engine.begin() as c:
        customer=get_customer(c,body.mobile_number)
        if customer and customer['status']=='ACTIVE':
            cid=customer['customer_id']; account=get_account(c,cid)
            if account:
                otp=check_otp(c,cid,'PASSWORD_RESET',body.otp)
                if otp:
                    run(c,'UPDATE accounts SET password_hash=:hash,token_version=token_version+1 WHERE customer_id=:cid',hash=password_hash(body.new_password),cid=cid)
                    run(c,'UPDATE otp_codes SET used=TRUE WHERE customer_id=:cid AND purpose=\'PASSWORD_RESET\'',cid=cid)
                    success=True
    if not success: raise HTTPException(400,'Invalid or expired verification code')
    return {'message':'Password reset successfully. Please log in again.'}

@app.post('/auth/password/change')
def change(body:Change,user=Depends(current_user)):
    cid=user['customer_id']
    with engine.begin() as c:
        account=one(c,'SELECT * FROM accounts WHERE customer_id=:cid FOR UPDATE',cid=cid)
        if account['token_version']!=user['token_version'] or not password_matches(account['password_hash'],body.current_password): raise HTTPException(400,'Incorrect current password or expired session')
        run(c,'UPDATE accounts SET password_hash=:hash,token_version=token_version+1 WHERE customer_id=:cid',hash=password_hash(body.new_password),cid=cid)
        run(c,"UPDATE otp_codes SET used=TRUE WHERE customer_id=:cid AND purpose='PASSWORD_RESET'",cid=cid)
    return {'message':'Password changed. Please log in again.'}

@app.get('/customers/me')
def profile(user=Depends(current_user)):
    return {k:v for k,v in user.items() if k!='token_version'}

@app.get('/internal/customers/{cid}')
def internal_customer(cid:int,x_internal_api_key:str|None=Header(default=None)):
    verify_internal(x_internal_api_key)
    with engine.connect() as c:
        row=one(c,'SELECT customer_id,full_name,mobile_number,email,status FROM customers WHERE customer_id=:cid',cid=cid)
    if not row: raise HTTPException(404,'Customer not found')
    return dict(row)

@app.get('/internal/session')
def internal_session(x_internal_api_key:str|None=Header(default=None),user=Depends(current_user)):
    verify_internal(x_internal_api_key)
    return {'customer_id':user['customer_id']}

@app.get('/services')
def services(user=Depends(current_user)):
    with engine.connect() as c: return many(c,'SELECT * FROM services WHERE available=TRUE ORDER BY service_id')

@app.get('/subscriptions')
def subscriptions(user=Depends(current_user)):
    with engine.connect() as c:
        return many(c,'''SELECT s.*,v.name,v.service_code,v.service_type FROM subscriptions s JOIN services v
                        ON v.service_id=s.service_id WHERE s.customer_id=:cid ORDER BY s.subscription_id DESC''',cid=user['customer_id'])


def provision(service_id,user,action,bg):
    cid=user['customer_id']; req=str(uuid.uuid4())
    with engine.begin() as c:
        # Serialize decisions for the same customer; network calls are outside the transaction.
        one(c,'SELECT customer_id FROM customers WHERE customer_id=:cid FOR UPDATE',cid=cid)
        svc=one(c,'SELECT * FROM services WHERE service_id=:id',id=service_id)
        if not svc or (action=='activate' and not svc['available']): raise HTTPException(404,'Service unavailable')
        if action=='deactivate' and svc['service_type']=='TOPUP': raise HTTPException(400,'Data top-ups cannot be deactivated')
        existing=one(c,'''SELECT * FROM subscriptions WHERE customer_id=:cid AND service_id=:sid
                         AND status IN ('PENDING','ACTIVE','UNKNOWN') ORDER BY subscription_id DESC LIMIT 1''',cid=cid,sid=service_id)
        if existing and existing['status'] in ('PENDING','UNKNOWN'): raise HTTPException(409,'Previous operation has not been confirmed')
        if action=='activate':
            if existing and svc['service_type']=='SUBSCRIPTION': raise HTTPException(409,'Service already active')
            subid=run(c,'''INSERT INTO subscriptions(customer_id,service_id,request_id,status)
                          VALUES(:cid,:sid,:req,'PENDING')''',cid=cid,sid=service_id,req=req).lastrowid
        else:
            if not existing: raise HTTPException(409,'Service is not active')
            subid=existing['subscription_id']
            run(c,"UPDATE subscriptions SET request_id=:req,status='PENDING' WHERE subscription_id=:id",req=req,id=subid)
    payload={'customer_id':cid,'mobile_number':user['mobile_number'],'service_code':svc['service_code'],'request_id':req}
    final='UNKNOWN'; ref=None
    try:
        response=httpx.post(f'{PROVISIONING_URL}/provisioning/{action}',json=payload,timeout=5)
        response.raise_for_status(); result=response.json()
        if result.get('reference')==req and result.get('status')=='SUCCESS' and result.get('service_status')==('ACTIVE' if action=='activate' else 'INACTIVE'):
            final=result['service_status']; ref=req
        elif result.get('status')=='FAILED': final='FAILED' if action=='activate' else 'ACTIVE'
    except (httpx.HTTPError,ValueError): pass
    with engine.begin() as c:
        updated=run(c,'''UPDATE subscriptions SET status=:status,provisioning_ref=COALESCE(:ref,provisioning_ref),
                 activated_at=CASE WHEN :activated=1 THEN UTC_TIMESTAMP() ELSE activated_at END,
                 deactivated_at=CASE WHEN :deactivated=1 THEN UTC_TIMESTAMP() ELSE deactivated_at END
                 WHERE subscription_id=:id AND request_id=:req AND status IN ('PENDING','UNKNOWN')''',status=final,ref=ref,activated=int(final=='ACTIVE' and action=='activate'),deactivated=int(final=='INACTIVE'),id=subid,req=req).rowcount
    if ref:
        if updated: bg.add_task(publish_event,'service.activated' if action=='activate' else 'service.deactivated',cid,{'service_id':service_id,'service_code':svc['service_code'],'service_name':svc['name'],'subscription_id':subid})
        return {'subscription_id':subid,'status':final,'provisioning_ref':ref}
    if final=='UNKNOWN': raise HTTPException(503,{'message':'Provisioning result unconfirmed','subscription_id':subid,'request_id':req})
    raise HTTPException(502,'Provisioning system rejected the request')

@app.post('/services/{service_id}/activate')
def activate(service_id:int,bg:BackgroundTasks,user=Depends(current_user)): return provision(service_id,user,'activate',bg)
@app.post('/services/{service_id}/deactivate')
def deactivate(service_id:int,bg:BackgroundTasks,user=Depends(current_user)): return provision(service_id,user,'deactivate',bg)

@app.post('/subscriptions/{subscription_id}/reconcile')
def reconcile(subscription_id:int,bg:BackgroundTasks,user=Depends(current_user)):
    cid=user['customer_id']
    with engine.connect() as c:
        sub=one(c,'''SELECT s.*,v.name,v.service_code FROM subscriptions s JOIN services v ON v.service_id=s.service_id
                     WHERE s.subscription_id=:id AND s.customer_id=:cid''',id=subscription_id,cid=cid)
    if not sub: raise HTTPException(404,'Subscription not found')
    if sub['status'] not in ('PENDING','UNKNOWN'): return {'subscription_id':subscription_id,'status':sub['status']}
    try:
        response=httpx.get(f"{PROVISIONING_URL}/provisioning/status/{sub['request_id']}",timeout=5)
        response.raise_for_status(); result=response.json()
    except (httpx.HTTPError,ValueError): raise HTTPException(503,'Provisioning result still unconfirmed')
    final=result.get('service_status')
    if result.get('reference')!=sub['request_id'] or result.get('status')!='SUCCESS' or final not in ('ACTIVE','INACTIVE'):
        raise HTTPException(503,'Provisioning result still unconfirmed')
    with engine.begin() as c:
        updated=run(c,'''UPDATE subscriptions SET status=:status,provisioning_ref=:req,
                        activated_at=CASE WHEN :status='ACTIVE' THEN COALESCE(activated_at,UTC_TIMESTAMP()) ELSE activated_at END,
                        deactivated_at=CASE WHEN :status='INACTIVE' THEN UTC_TIMESTAMP() ELSE deactivated_at END
                        WHERE subscription_id=:id AND customer_id=:cid AND request_id=:req AND status IN ('PENDING','UNKNOWN')''',status=final,req=sub['request_id'],id=subscription_id,cid=cid).rowcount
    if updated: bg.add_task(publish_event,'service.activated' if final=='ACTIVE' else 'service.deactivated',cid,{'service_id':sub['service_id'],'service_code':sub['service_code'],'service_name':sub['name'],'subscription_id':subscription_id})
    return {'subscription_id':subscription_id,'status':final}
