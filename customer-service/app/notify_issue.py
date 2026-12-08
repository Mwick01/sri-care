"""Operator-only service issue simulation (no public endpoint)."""
import argparse
from sqlalchemy import text
from .database import engine
from .events import publish_event

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--customer', type=int, required=True)
    parser.add_argument('--description', required=True)
    args = parser.parse_args()
    if not args.description.strip() or len(args.description) > 500:
        parser.error('Description must contain 1 to 500 characters')
    with engine.connect() as c:
        exists = c.execute(text('SELECT customer_id FROM customers WHERE customer_id=:cid'), {'cid':args.customer}).scalar()
    if exists is None:
        parser.error('Unknown customer')
    if not publish_event('service.issue', args.customer, {'description':args.description}):
        raise SystemExit('Publication failed (best effort)')
    print('Service issue event published')
