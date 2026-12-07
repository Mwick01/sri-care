"""Local simulator, not a real telecom provisioning system."""
from threading import Lock
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title='Sri-Care mock-provisioning')
operations={}
active=set()
lock=Lock()
CATALOG={'ROAMING','RINGTONE','VOICE_500','DATA_5GB'}

class Request(BaseModel):
    customer_id:int=Field(gt=0)
    mobile_number:str=Field(pattern=r'^07\d{8}$')
    service_code:str
    request_id:str=Field(min_length=1,max_length=100)

@app.get('/health')
def health(): return {'service':'mock-provisioning','status':'ok','phase':'provisioning'}

def operate(body,action):
    fingerprint=(body.customer_id,body.mobile_number,body.service_code,action)
    with lock:
        if body.request_id in operations:
            old,result=operations[body.request_id]
            if fingerprint!=old: raise HTTPException(409,'Request ID already used')
            return result
        key=(body.customer_id,body.service_code)
        if body.service_code not in CATALOG or (action=='deactivate' and body.service_code=='DATA_5GB'):
            result={'reference':body.request_id,'status':'FAILED','service_status':'ACTIVE' if key in active else 'INACTIVE'}
        else:
            if action=='activate': active.add(key)
            else: active.discard(key)
            result={'reference':body.request_id,'status':'SUCCESS','service_status':'ACTIVE' if action=='activate' else 'INACTIVE'}
        operations[body.request_id]=(fingerprint,result)
        return result

@app.post('/provisioning/activate')
def activate(body:Request): return operate(body,'activate')
@app.post('/provisioning/deactivate')
def deactivate(body:Request): return operate(body,'deactivate')
@app.get('/provisioning/status/{request_id}')
def status(request_id:str):
    with lock:
        if request_id not in operations: raise HTTPException(404,'Operation not found')
        return operations[request_id][1]
