from pathlib import Path
import json,os
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from dateutil.relativedelta import relativedelta
from dateutil.rrule import rrule,DAILY,WEEKLY,MONTHLY,YEARLY
from django.conf import settings
from django.core.management import BaseCommand,CommandError
from django.utils import timezone
from pywebpush import webpush,WebPushException
from hub.models import Item,PushSubscription,PushDelivery

class Command(BaseCommand):
    help='Отправить напоминания (запускается каждую минуту одним планировщиком)'
    def handle(self,*args,**opts):
        key=Path(os.environ.get('VAPID_KEY_FILE',str(settings.BASE_DIR/'.vapid.private')))
        if not key.exists():raise CommandError('Сначала выполните initpush')
        now=timezone.now();zone=ZoneInfo('Asia/Tomsk')
        for item in Item.objects.filter(kind__in=['event','task'],deleted=False):
            d=item.data
            if item.kind=='task' and (d.get('status')=='done' or not d.get('due')):continue
            stamp=d.get('start') if item.kind=='event' else d['due']+'T'+(d.get('time') or '09:00')
            try:
                start=datetime.fromisoformat(stamp)
                if start.tzinfo is None:start=start.replace(tzinfo=zone)
                reminder=max(0,min(10080,int(d.get('reminder',15))))
            except (ValueError,TypeError):continue
            target=now+timedelta(minutes=reminder)
            occurrence=start
            if item.kind=='event' and d.get('repeat') in ['daily','weekly','monthly','yearly']:
                kwargs={}
                if d.get('until'):kwargs['until']=datetime.fromisoformat(d['until']+'T23:59:59').replace(tzinfo=zone)
                if d['repeat'] in ['monthly','yearly']:
                    local_target=target.astimezone(zone)
                    count=(local_target.year-start.year)*12+local_target.month-start.month if d['repeat']=='monthly' else local_target.year-start.year
                    step=lambda n:relativedelta(months=n) if d['repeat']=='monthly' else relativedelta(years=n)
                    occurrence=start+step(count)
                    if occurrence>target:occurrence=start+step(count-1)
                    if occurrence<start or (kwargs.get('until') and occurrence>kwargs['until']):occurrence=None
                else:
                    occurrence=rrule({'daily':DAILY,'weekly':WEEKLY}[d['repeat']],dtstart=start,**kwargs).before(target,inc=True)
            if not occurrence or not target-timedelta(minutes=2)<=occurrence<=target:continue
            delivery_key=f'{item.pk}:{occurrence.isoformat()}:{reminder}'
            for sub in PushSubscription.objects.filter(owner=item.owner):
                if PushDelivery.objects.filter(subscription=sub,key=delivery_key).exists():continue
                try:
                    webpush(subscription_info=sub.data,data=json.dumps({'title':d.get('title','Напоминание'),'body':'Начало: '+occurrence.astimezone(zone).strftime('%H:%M'),'url':'/#'+('calendar' if item.kind=='event' else 'tasks')},ensure_ascii=False),vapid_private_key=str(key),vapid_claims={'sub':os.environ.get('VAPID_SUBJECT','mailto:owner@example.com')},ttl=120)
                    PushDelivery.objects.get_or_create(subscription=sub,key=delivery_key)
                except WebPushException as exc:
                    if exc.response is not None and exc.response.status_code in [404,410]:sub.delete()
                    else:self.stderr.write(f'Не удалось доставить напоминание, подписка {sub.pk}')
        PushDelivery.objects.filter(sent_at__lt=now-timedelta(days=30)).delete()
