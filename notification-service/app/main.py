import logging
from contextlib import asynccontextmanager
from threading import Event, Thread
from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from .database import engine
from .security import current_customer
from .worker import CHANNELS, run

logging.basicConfig(level=logging.INFO)

@asynccontextmanager
async def lifespan(app):
    stop = Event()
    states = {q: Event() for q in CHANNELS}
    app.state.worker_states = states
    threads = [Thread(target=run, args=(q, stop, states[q]), daemon=True, name=q) for q in CHANNELS]
    for t in threads:
        t.start()
    yield
    stop.set()
    for t in threads:
        t.join(timeout=5)

app = FastAPI(title='Sri-Care notification-service', lifespan=lifespan)

@app.get('/health')
def health():
    try:
        with engine.connect() as c:
            c.execute(text('SELECT 1'))
    except SQLAlchemyError:
        raise HTTPException(503, 'Database unavailable')
    states = {q: ('connected' if e.is_set() else 'reconnecting') for q,e in app.state.worker_states.items()}
    return {'service':'notification-service', 'status':'ok', 'database':'connected', 'phase':'notifications', 'workers':states}

@app.get('/notifications')
def history(limit: int = Query(100, ge=1, le=500), cid: int = Depends(current_customer)):
    with engine.connect() as c:
        rows = c.execute(text('''SELECT notification_id,event_id,event_type,channel,message,status,attempts,created_at,sent_at
            FROM notifications WHERE customer_id=:cid ORDER BY notification_id DESC LIMIT :limit'''), {'cid':cid,'limit':limit}).mappings()
        return [dict(row) for row in rows]
