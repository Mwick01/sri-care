import os, uuid, logging, asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import httpx
from fastapi import FastAPI, HTTPException, Depends, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from .database import engine
from .security import current_customer, require_internal, KEY
from .events import publish_event
from .jobs import run_daily

GATEWAY = os.environ.get('PAYMENT_GATEWAY_URL','http://mock-payment-gateway:8005')
PUBLIC = os.environ.get('PUBLIC_BASE_URL','http://localhost:8080').rstrip('/')
log = logging.getLogger(__name__)

def one(c, sql, **p): return c.execute(text(sql),p).mappings().first()
def many(c, sql, **p): return [dict(r) for r in c.execute(text(sql),p).mappings()]
def now(): return datetime.now(timezone.utc).replace(tzinfo=None)

async def scheduler():
    while True:
        try: await asyncio.to_thread(run_daily)
        except Exception: log.exception('Billing schedule failed')
        await asyncio.sleep(300)

@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(scheduler())
    try: yield
    finally:
        task.cancel()
        try: await task
        except asyncio.CancelledError: pass

app = FastAPI(title='Sri-Care billing-service', lifespan=lifespan)

@app.get('/health')
def health():
    try:
        with engine.connect() as c: c.execute(text('SELECT 1'))
    except SQLAlchemyError: raise HTTPException(503,'Database unavailable')
    return {'service':'billing-service','status':'ok','database':'connected','phase':'billing'}

@app.get('/bills/current')
def current(cid=Depends(current_customer)):
    with engine.connect() as c:
        r=one(c,'SELECT * FROM bills WHERE customer_id=:cid ORDER BY billing_period DESC LIMIT 1',cid=cid)
    return dict(r) if r else None

@app.get('/bills/history')
def history(cid=Depends(current_customer)):
    with engine.connect() as c: return many(c,'SELECT * FROM bills WHERE customer_id=:cid ORDER BY billing_period DESC',cid=cid)

@app.get('/bills/{bill_id}')
def bill(bill_id:int,cid=Depends(current_customer)):
    with engine.connect() as c: r=one(c,'SELECT * FROM bills WHERE bill_id=:id AND customer_id=:cid',id=bill_id,cid=cid)
    if not r: raise HTTPException(404,'Bill not found')
    return dict(r)

class Initiate(BaseModel):
    bill_id:int=Field(gt=0)

class Callback(BaseModel):
    gateway_ref:str=Field(min_length=1,max_length=100)

PAYMENT_SQL='''SELECT p.payment_id,p.bill_id,p.transaction_ref,p.gateway_ref,p.amount,p.status,p.created_at,p.completed_at,b.customer_id FROM payments p JOIN bills b ON b.bill_id=p.bill_id'''

def gateway(method,path,**kwargs):
    try:
        r=httpx.request(method,GATEWAY+path,headers={'X-Internal-API-Key':KEY},timeout=4,**kwargs)
        r.raise_for_status()
        return r.json()
    except (httpx.HTTPError,ValueError): raise HTTPException(503,'Payment gateway unavailable; payment remains pending')

def validate(p,g):
    try:
        valid=(g['transaction_ref']==p['transaction_ref'] and Decimal(str(g['amount']))==p['amount'] and g['currency']=='LKR' and g['status'] in ('PENDING','SUCCESS','FAILED','CANCELLED') and (not p['gateway_ref'] or p['gateway_ref']==g['gateway_ref']))
    except (KeyError,InvalidOperation,TypeError): valid=False
    if not valid: raise HTTPException(502,'Gateway transaction mismatch')

@app.post('/payments/initiate')
def initiate(body:Initiate,bg:BackgroundTasks,cid=Depends(current_customer)):
    # Lock the bill before creating/reusing a payment; the schema also prevents duplicates.
    with engine.begin() as c:
        b=one(c,'SELECT * FROM bills WHERE bill_id=:id AND customer_id=:cid FOR UPDATE',id=body.bill_id,cid=cid)
        if not b: raise HTTPException(404,'Bill not found')
        if b['status']=='PAID': raise HTTPException(409,'Bill already paid')
        p=one(c,'SELECT * FROM payments WHERE bill_id=:id AND status=\'PENDING\'',id=body.bill_id)
        if not p:
            ref=str(uuid.uuid4())
            result=c.execute(text('INSERT INTO payments(bill_id,transaction_ref,amount) VALUES(:id,:ref,:amount)'),{'id':body.bill_id,'ref':ref,'amount':b['amount']})
            p=one(c,'SELECT * FROM payments WHERE payment_id=:id',id=result.lastrowid)
        p=dict(p)
    # Retry using the same merchant reference if gateway creation was interrupted.
    if p['gateway_ref']:
        g=gateway('GET','/gateway/transactions/'+p['gateway_ref'])
    else:
        g=gateway('POST','/gateway/transactions',json={'transaction_ref':p['transaction_ref'],'amount':str(p['amount']),'currency':'LKR'})
    validate(p,g)
    with engine.begin() as c:
        c.execute(text('UPDATE payments SET gateway_ref=:ref WHERE payment_id=:id AND gateway_ref IS NULL'),{'ref':g['gateway_ref'],'id':p['payment_id']})
    status=p['status']
    if g['status']!='PENDING': status=reconcile(g['gateway_ref'],bg)['status']
    return {'payment_id':p['payment_id'],'transaction_ref':p['transaction_ref'],'status':status,'amount':p['amount'],'checkout_url':PUBLIC+'/gateway/checkout/'+g['gateway_ref']}

def reconcile(ref,bg):
    g=gateway('GET','/gateway/transactions/'+ref)
    event=None
    with engine.begin() as c:
        initial=one(c,'SELECT bill_id FROM payments WHERE transaction_ref=:ref',ref=g.get('transaction_ref'))
        if not initial: raise HTTPException(404,'Payment not found')
        b=one(c,'SELECT * FROM bills WHERE bill_id=:id FOR UPDATE',id=initial['bill_id'])
        p=one(c,'SELECT * FROM payments WHERE transaction_ref=:ref FOR UPDATE',ref=g.get('transaction_ref'))
        validate(p,g)
        if p['status']=='PENDING' and g['status']!='PENDING':
            if g['status']=='SUCCESS':
                if b['status']=='PAID': raise HTTPException(409,'Bill already paid by another transaction')
                c.execute(text("UPDATE bills SET status='PAID',paid_at=:now WHERE bill_id=:id"),{'now':now(),'id':b['bill_id']})
                event=(b['customer_id'],{'bill_id':b['bill_id'],'amount':str(p['amount']),'currency':'LKR','transaction_ref':p['transaction_ref']})
            c.execute(text('UPDATE payments SET gateway_ref=:ref,status=:status,completed_at=:now WHERE payment_id=:id'),{'ref':ref,'status':g['status'],'now':now(),'id':p['payment_id']})
        result=dict(one(c,PAYMENT_SQL+' WHERE p.payment_id=:id FOR UPDATE',id=p['payment_id']))
    if event: bg.add_task(publish_event,'payment.completed',*event)
    return result

@app.post('/payments/callback',dependencies=[Depends(require_internal)])
def callback(body:Callback,bg:BackgroundTasks):
    return reconcile(body.gateway_ref,bg)

@app.get('/payments/history')
def payments(cid=Depends(current_customer)):
    with engine.connect() as c: return many(c,PAYMENT_SQL+' WHERE b.customer_id=:cid ORDER BY p.payment_id DESC',cid=cid)

@app.get('/payments/{payment_id}')
def payment(payment_id:int,bg:BackgroundTasks,cid=Depends(current_customer)):
    with engine.connect() as c: p=one(c,PAYMENT_SQL+' WHERE p.payment_id=:id AND b.customer_id=:cid',id=payment_id,cid=cid)
    if not p: raise HTTPException(404,'Payment not found')
    if p['status']=='PENDING' and p['gateway_ref']:
        try: return reconcile(p['gateway_ref'],bg)
        except HTTPException as e:
            if e.status_code!=503: raise
    return dict(p)
