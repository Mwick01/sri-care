"""One-time infrastructure initialization; no message consumer in Phase 1."""
import os
import time
import pika

EVENTS = (
    "bill.generated", "bill.reminder", "bill.overdue", "payment.completed",
    "service.activated", "service.deactivated", "service.issue",
    "service.disconnection.warning",
)
BINDINGS = {
    "email.queue": tuple(e for e in EVENTS if e not in ("service.activated", "service.deactivated")),
    "sms.queue": EVENTS,
    "push.queue": EVENTS,
}

def connect():
    for attempt in range(20):
        try:
            return pika.BlockingConnection(pika.ConnectionParameters(
                host=os.environ["RABBITMQ_HOST"],
                port=int(os.getenv("RABBITMQ_PORT", "5672")),
                credentials=pika.PlainCredentials(os.environ["RABBITMQ_USER"], os.environ["RABBITMQ_PASSWORD"]),
                socket_timeout=5, blocked_connection_timeout=10,
            ))
        except pika.exceptions.AMQPConnectionError:
            if attempt == 19:
                raise
            time.sleep(2)

def main():
    conn = connect()
    try:
        ch = conn.channel()
        ch.exchange_declare(exchange="sricare.events", exchange_type="topic", durable=True)
        ch.exchange_declare(exchange="sricare.dlx", exchange_type="direct", durable=True)
        ch.queue_declare(queue="notifications.dead", durable=True)
        ch.queue_bind(queue="notifications.dead", exchange="sricare.dlx", routing_key="notifications.failed")
        for queue, keys in BINDINGS.items():
            ch.queue_declare(queue=queue, durable=True, arguments={
                "x-dead-letter-exchange": "sricare.dlx",
                "x-dead-letter-routing-key": "notifications.failed",
            })
            for key in keys:
                ch.queue_bind(queue=queue, exchange="sricare.events", routing_key=key)
            print(f"Ready: {queue} ({len(keys)} bindings)", flush=True)
    finally:
        conn.close()

if __name__ == "__main__":
    main()
