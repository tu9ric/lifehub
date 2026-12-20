import uuid
from django.conf import settings
from django.db import models

KINDS = ['note','folder','database','record','goal','project','task','event','calendar','board','account','entry','budget','saving','payment','settings']

class Workspace(models.Model):
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    revision = models.PositiveBigIntegerField(default=0)

class Item(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    kind = models.CharField(max_length=24, choices=[(x,x) for x in KINDS])
    data = models.JSONField(default=dict)
    version = models.PositiveIntegerField(default=1)
    revision = models.PositiveBigIntegerField(default=0)
    deleted = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        indexes = [models.Index(fields=['owner','revision'])]
    def payload(self):
        return {'id':str(self.id),'kind':self.kind,'data':self.data,'version':self.version,'revision':self.revision,'deleted':self.deleted,'updated_at':self.updated_at.isoformat()}

class History(models.Model):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='history')
    snapshot = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

class Receipt(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    operation = models.UUIDField()
    result = models.JSONField()
    class Meta:
        constraints = [models.UniqueConstraint(fields=['owner','operation'],name='unique_operation')]

class Attachment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=255)
    file = models.FileField(upload_to='attachments/%Y/%m/')
    created_at = models.DateTimeField(auto_now_add=True)

class PushSubscription(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    endpoint = models.URLField(max_length=2000,unique=True)
    data = models.JSONField()

class PushDelivery(models.Model):
    subscription = models.ForeignKey(PushSubscription,on_delete=models.CASCADE)
    key = models.CharField(max_length=200)
    sent_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['subscription','key'],name='unique_push_delivery')]
