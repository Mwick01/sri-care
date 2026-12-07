"""Best-effort publisher, invoked after the business transaction commits."""
import os, json, logging, uuid
from datetime import datetime, timezone
import pika

log = logging.getLogger(__name__)

def publish_event(event_type, customer_id, data):
    event = {'event_id':str(uuid.uuid4()), 'event_type':event_type, 'version':1,
             'source':'customer-service', 'timestamp':datetime.now(timezone.utc).isoformat(),
             'customer_id':customer_id, 'data':data}
    conn = None
    try:
        conn = pika.BlockingConnection(pika.ConnectionParameters(
            host=os.getenv('RABBITMQ_HOST','rabbitmq'), port=int(os.getenv('RABBITMQ_PORT','5672')),
            credentials=pika.PlainCredentials(os.environ['RABBITMQ_USER'],os.environ['RABBITMQ_PASSWORD']),
            connection_attempts=1, socket_timeout=2, stack_timeout=3, blocked_connection_timeout=3))
        ch = conn.channel()
        ch.confirm_delivery()
        ch.basic_publish('sricare.events',event_type,json.dumps(event),
                         pika.BasicProperties(content_type='application/json',delivery_mode=2), mandatory=True)
        return True
    except Exception:
        log.warning('Best-effort publication failed: %s %s',event_type,event['event_id'])
        return False
    finally:
        if conn and conn.is_open:
            try: conn.close()
            except Exception: pass
