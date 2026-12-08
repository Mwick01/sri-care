"""Fictional hosted checkout: never accepts real card data."""
import os, secrets, hmac, threading, html
from decimal import Decimal
from typing import Literal
import httpx
from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

app=FastAPI(title='Sri-Care mock-payment-gateway')
KEY=os.environ['INTERNAL_API_KEY']
BILLING=os.environ.get('BILLING_SERVICE_URL','http://billing-service:8002')
PUBLIC=os.environ.get('PUBLIC_BASE_URL','http://localhost:8080').rstrip('/')
transactions={}
by_merchant={}
lock=threading.Lock()

def internal(x_internal_api_key:str|None=Header(default=None)):
    if not x_internal_api_key or not hmac.compare_digest(KEY,x_internal_api_key): raise HTTPException(403,'Forbidden')

class Create(BaseModel):
    transaction_ref:str=Field(min_length=1,max_length=100)
    amount:Decimal=Field(gt=0,max_digits=10,decimal_places=2)
    currency:Literal['LKR']

@app.get('/health')
def health(): return {'service':'mock-payment-gateway','status':'ok','phase':'billing'}

@app.post('/gateway/transactions',dependencies=[Depends(internal)])
def create(body:Create):
    with lock:
        ref=by_merchant.get(body.transaction_ref)
        if ref:
            t=transactions[ref]
            if t['amount']!=str(body.amount.quantize(Decimal('.01'))) or t['currency']!=body.currency: raise HTTPException(409,'Merchant reference already exists')
            return dict(t)
        ref=secrets.token_urlsafe(32)
        t={'gateway_ref':ref,'transaction_ref':body.transaction_ref,'amount':str(body.amount.quantize(Decimal('.01'))),'currency':body.currency,'status':'PENDING'}
        transactions[ref]=t; by_merchant[body.transaction_ref]=ref
        return dict(t)

def lookup(ref):
    with lock:
        if ref not in transactions: raise HTTPException(404,'Transaction not found')
        return dict(transactions[ref])

@app.get('/gateway/transactions/{ref}',dependencies=[Depends(internal)])
def verify(ref:str): return lookup(ref)

STYLE='''<meta name="viewport" content="width=device-width, initial-scale=1"><style>body{font:16px system-ui;background:#f1f5f9;color:#172033;padding:32px}main{max-width:480px;margin:auto;background:white;padding:32px;border-radius:12px}button,a{display:block;padding:12px;margin:12px 0;border:1px solid #bbc4d2;border-radius:6px;text-align:center}button{width:100%;cursor:pointer}small{color:#59677a}</style>'''

def page(body): return HTMLResponse('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Sri-Care Demo Checkout</title>'+STYLE+'</head><body><main>'+body+'</main></body></html>')

@app.get('/gateway/checkout/{ref}',response_class=HTMLResponse)
def checkout(ref:str):
    t=lookup(ref); safe=html.escape(ref,quote=True)
    controls=''.join(f'<form method="post" action="/gateway/checkout/{safe}?outcome={v}"><button>{label}</button></form>' for v,label in [('SUCCESS','Simulate successful card payment'),('FAILED','Simulate failed payment'),('CANCELLED','Cancel payment')])
    if t['status']!='PENDING': controls=f'<form method="post" action="/gateway/checkout/{safe}?outcome={t["status"]}"><button>Retry confirmation</button></form>'
    return page(f'<small>EXTERNAL PAYMENT GATEWAY · MOCK</small><h1>Hosted checkout</h1><p>Amount: <strong>LKR {html.escape(t["amount"])}</strong></p><p>Status: {t["status"]}</p><p>No actual card data or money is collected.</p>'+controls)

@app.post('/gateway/checkout/{ref}',response_class=HTMLResponse)
def complete(ref:str,outcome:Literal['SUCCESS','FAILED','CANCELLED']):
    with lock:
        if ref not in transactions: raise HTTPException(404,'Transaction not found')
        t=transactions[ref]
        if t['status']=='PENDING': t['status']=outcome
        status=t['status']
    # No lock held during callback: Billing will query the gateway to verify the transaction.
    try:
        r=httpx.post(BILLING+'/payments/callback',json={'gateway_ref':ref},headers={'X-Internal-API-Key':KEY},timeout=8)
        r.raise_for_status()
        message='Billing confirmation received.'
    except httpx.HTTPError:
        message='Billing confirmation pending. Retry confirmation from the checkout page.'
    return page(f'<small>MOCK PAYMENT RESULT</small><h1>{status}</h1><p>{message}</p><a href="/gateway/checkout/{html.escape(ref,quote=True)}">View checkout</a><a href="{html.escape(PUBLIC,quote=True)}/">Return to Sri-Care</a>')
