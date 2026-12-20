from datetime import timedelta
from django.core.management import BaseCommand
from django.utils import timezone
from hub.models import History,Item
class Command(BaseCommand):
    help='Удалить историю и содержимое корзины старше 30 дней; сохранить tombstones для офлайн-клиентов'
    def handle(self,*args,**opts):
        cutoff=timezone.now()-timedelta(days=30)
        count,_=History.objects.filter(created_at__lt=cutoff).delete()
        # Keep IDs, versions and deletion markers so returning devices learn deletions.
        tombstones=Item.objects.filter(deleted=True,updated_at__lt=cutoff)
        n=tombstones.count();tombstones.update(data={})
        self.stdout.write(f'Удалено записей истории: {count}; очищено записей корзины: {n}')
