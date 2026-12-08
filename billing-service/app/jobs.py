"""Local scheduler and protected operator CLI (not a public HTTP endpoint)."""
import argparse, os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import httpx
from sqlalchemy import text
from .database import engine
from .events import publish_event

LK=timezone(timedelta(hours=5,minutes=30))
def today(): return datetime.now(LK).date()

def generate(cid,period,amount,due):
    if amount<=0 or amount>Decimal('99999999.99') or amount!=amount.quantize(Decimal('.01')): raise ValueError('Invalid amount')
    datetime.strptime(period,'%Y-%m')
    r=httpx.get(os.environ['CUSTOMER_SERVICE_URL']+f'/internal/customers/{cid}',headers={'X-Internal-API-Key':os.environ['INTERNAL_API_KEY']},timeout=3)
    r.raise_for_status()
    if r.json()['status']!='ACTIVE': return False
    with engine.begin() as c:
        result=c.execute(text('INSERT IGNORE INTO bills(customer_id,billing_period,amount,due_date) VALUES(:cid,:period,:amount,:due)'),dict(cid=cid,period=period,amount=amount,due=due))
        if result.rowcount!=1: return False
        bid=result.lastrowid
    publish_event('bill.generated',cid,{'bill_id':bid,'amount':str(amount),'currency':'LKR','due_date':str(due),'billing_period':period})
    return True

def reminders(day=None):
    day=day or today()
    count=0
    with engine.connect() as c:
        ids=c.execute(text("SELECT bill_id FROM bills WHERE status!='PAID' AND due_date<=:cutoff"),{'cutoff':day+timedelta(days=3)}).scalars().all()
    for bid in ids:
        with engine.begin() as c:
            b=c.execute(text('SELECT * FROM bills WHERE bill_id=:id FOR UPDATE'),{'id':bid}).mappings().first()
            if not b or b['status']=='PAID': continue
            days=(day-b['due_date']).days
            if days>=1:
                topic='service.disconnection.warning'
                c.execute(text("UPDATE bills SET status='OVERDUE' WHERE bill_id=:id"),{'id':bid})
            elif days==0: topic='bill.overdue'  # due today, not yet marked overdue
            elif days>=-3: topic='bill.reminder'
            else: continue
            result=c.execute(text('INSERT IGNORE INTO reminder_logs(bill_id,reminder_type) VALUES(:id,:topic)'),{'id':bid,'topic':topic})
            if result.rowcount!=1: continue
            data={'bill_id':bid,'amount':str(b['amount']),'currency':'LKR','due_date':str(b['due_date']),'days_past_due':days}
        publish_event(topic,b['customer_id'],data)
        count+=1
    return count

def run_daily():
    day=today()
    if day.day==1:
        # Demo billing population: known customers who already have billing records.
        with engine.connect() as c: ids=c.execute(text('SELECT DISTINCT customer_id FROM bills')).scalars().all()
        for cid in ids:
            generate(cid,day.strftime('%Y-%m'),Decimal('1850.00'),day+timedelta(days=14))
    return reminders(day)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='command',required=True)
    g=sub.add_parser('generate'); g.add_argument('--customer',type=int,required=True); g.add_argument('--period',default=today().strftime('%Y-%m')); g.add_argument('--amount',type=Decimal,default=Decimal('1850.00')); g.add_argument('--due-days',type=int,default=7)
    r=sub.add_parser('reminders'); r.add_argument('--offset-days',type=int,default=0)
    args=parser.parse_args()
    if args.command=='generate': print('Created' if generate(args.customer,args.period,args.amount,today()+timedelta(days=args.due_days)) else 'Skipped (already exists or inactive customer)')
    else: print(f'Reminders created: {reminders(today()+timedelta(days=args.offset_days))}')
