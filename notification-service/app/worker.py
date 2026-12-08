"""Independent channel consumers. At-least-once delivery, best-effort side effects."""
import json
import logging
import os
import smtplib
from email.message import EmailMessage
from threading import Event
from uuid import UUID

import httpx
import pika
from sqlalchemy import text
from .database import engine
from .setup_broker import BINDINGS

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
TERMINAL = {'SENT', 'SKIPPED', 'FAILED'}
CUSTOMER_URL = os.getenv('CUSTOMER_SERVICE_URL', 'http://customer-service:8001')
CHANNELS = {'email.queue': 'EMAIL', 'sms.queue': 'SMS', 'push.queue': 'PUSH'}


def decode_event(body, routing_key, queue):
    e = json.loads(body)
    if not isinstance(e, dict) or type(e.get('version')) is not int or e['version'] != 1:
        raise ValueError('Unsupported event')
    if e.get('event_type') != routing_key or routing_key not in BINDINGS[queue]:
        raise ValueError('Unexpected routing key')
    e['event_id'] = str(UUID(e['event_id']))
    if type(e.get('customer_id')) is not int or e['customer_id'] <= 0:
        raise ValueError('Invalid customer ID')
    if not isinstance(e.get('data'), dict):
        raise ValueError('Invalid event data')
    return e


def render(e):
    d = e['data']
    topic = e['event_type']
    bill = d.get('bill_id', '?')
    amount = d.get('amount', '?')
    due = d.get('due_date', '?')
    name = d.get('service_name', d.get('service_code', 'Telecom service'))
    messages = {
        'bill.generated': f'Your new bill #{bill} of LKR {amount} is available. Due date: {due}.',
        'bill.reminder': f'Reminder: bill #{bill} of LKR {amount} is due on {due}. Please check Sri-Care.',
        'bill.overdue': f'Bill #{bill} of LKR {amount} is due on {due}. Please check your payment status.',
        'payment.completed': f'Payment of LKR {amount} for bill #{bill} was confirmed. Thank you.',
        'service.activated': f'{name} was activated successfully.',
        'service.deactivated': f'{name} was deactivated successfully.',
        'service.issue': f'Service issue: {d.get("description", "A network issue has been reported.")}',
        'service.disconnection.warning': f'Bill #{bill} was unpaid after its due date ({due}). Check your balance in Sri-Care to avoid possible disconnection.',
    }
    return messages[topic][:4000]


def reserve(e, channel, message):
    params = dict(eid=e['event_id'], cid=e['customer_id'], topic=e['event_type'], channel=channel, message=message)
    with engine.begin() as c:
        c.execute(text('''INSERT INTO notifications(event_id,customer_id,event_type,channel,message)
            VALUES(:eid,:cid,:topic,:channel,:message)
            ON DUPLICATE KEY UPDATE notification_id=notification_id'''), params)
        return dict(c.execute(text('SELECT notification_id,status,attempts FROM notifications WHERE event_id=:eid AND channel=:channel'), params).mappings().one())


def begin_attempt(nid):
    with engine.begin() as c:
        return c.execute(text("UPDATE notifications SET attempts=attempts+1 WHERE notification_id=:id AND status='PENDING' AND attempts<:max"), {'id': nid, 'max': MAX_ATTEMPTS}).rowcount == 1


def finish(nid, status, recipient=None):
    with engine.begin() as c:
        c.execute(text('''UPDATE notifications SET status=:status,recipient=:recipient,
            sent_at=CASE WHEN :status='SENT' THEN UTC_TIMESTAMP() ELSE NULL END
            WHERE notification_id=:id AND status='PENDING' '''), dict(id=nid,status=status,recipient=recipient))


def customer(cid):
    r = httpx.get(f'{CUSTOMER_URL}/internal/customers/{cid}', headers={'X-Internal-API-Key':os.environ['INTERNAL_API_KEY']}, timeout=3)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()


def deliver(e, channel, message):
    profile = customer(e['customer_id'])
    if not profile:
        return 'SKIPPED', None
    if channel == 'EMAIL':
        recipient = profile.get('email')
        if not recipient:
            return 'SKIPPED', None
        mail = EmailMessage()
        mail['From'] = 'Sri-Care <sri-care@example.test>'
        mail['To'] = recipient
        mail['Subject'] = 'Sri-Care | ' + e['event_type'].replace('.', ' ').title()
        mail['Message-ID'] = f'<{e["event_id"]}.email@sri-care.example.test>'
        mail.set_content(message)
        with smtplib.SMTP(os.getenv('SMTP_HOST','mailpit'), int(os.getenv('SMTP_PORT','1025')), timeout=4) as smtp:
            refused = smtp.send_message(mail)
            if refused:
                raise smtplib.SMTPRecipientsRefused(refused)
    elif channel == 'SMS':
        recipient = profile.get('mobile_number')
        if not recipient:
            return 'SKIPPED', None
        # Simulation: the persisted SENT record is the simulated delivery.
    else:
        recipient = f'customer:{e["customer_id"]}'
        # Simulation: notification history is the local push inbox.
    return 'SENT', recipient


def process(ch, method, body, queue, stop):
    tag = method.delivery_tag
    try:
        event = decode_event(body, method.routing_key, queue)
    except (ValueError, TypeError, KeyError, AttributeError):
        log.warning('Malformed event in %s; dead-lettering', queue)
        ch.basic_nack(tag, requeue=False)
        return
    channel = CHANNELS[queue]
    message = render(event)
    row = reserve(event, channel, message)
    nid = row['notification_id']
    if row['status'] in TERMINAL:
        if row['status'] == 'FAILED':
            ch.basic_nack(tag, requeue=False)
        else:
            ch.basic_ack(tag)
        return
    while not stop.is_set() and begin_attempt(nid):
        try:
            status, recipient = deliver(event, channel, message)
        except (httpx.HTTPError, OSError, smtplib.SMTPException, ValueError, KeyError):
            log.warning('Delivery attempt failed: %s %s', channel, event['event_id'])
            # Keep the message unacknowledged during a short bounded retry.
            if stop.wait(1):
                return
            continue
        finish(nid, status, recipient)
        log.info('%s %s %s', channel, event['event_id'], status)
        ch.basic_ack(tag)
        return
    if not stop.is_set():
        finish(nid, 'FAILED')
        ch.basic_nack(tag, requeue=False)
        log.warning('Delivery exhausted: %s %s', channel, event['event_id'])


def run(queue: str, stop: Event, connected: Event):
    while not stop.is_set():
        conn = None
        try:
            conn = pika.BlockingConnection(pika.ConnectionParameters(
                host=os.getenv('RABBITMQ_HOST','rabbitmq'),
                port=int(os.getenv('RABBITMQ_PORT','5672')),
                credentials=pika.PlainCredentials(os.environ['RABBITMQ_USER'],os.environ['RABBITMQ_PASSWORD']),
                connection_attempts=1, socket_timeout=3, stack_timeout=5,
                blocked_connection_timeout=5, heartbeat=60))
            ch = conn.channel()
            ch.basic_qos(prefetch_count=1)
            connected.set()
            log.info('Consuming %s', queue)
            for method, props, body in ch.consume(queue, inactivity_timeout=1, auto_ack=False):
                if stop.is_set():
                    break
                if method is not None:
                    process(ch, method, body, queue, stop)
        except Exception:
            # Closing the connection requeues any unacknowledged message.
            # DB outages do not silently acknowledge and lose messages.
            if not stop.is_set():
                log.exception('Consumer interrupted: %s', queue)
        finally:
            connected.clear()
            if conn and conn.is_open:
                try:
                    conn.close()
                except Exception:
                    pass
        stop.wait(3)
