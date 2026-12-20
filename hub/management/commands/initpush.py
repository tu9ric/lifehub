import os
from pathlib import Path
from django.conf import settings
from django.core.management import BaseCommand
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization
class Command(BaseCommand):
    help='Создать постоянный VAPID-ключ для браузерных push-уведомлений'
    def handle(self,*args,**opts):
        path=Path(os.environ.get('VAPID_KEY_FILE',str(settings.BASE_DIR/'.vapid.private')))
        if path.exists():self.stdout.write('Ключ уже существует');return
        key=ec.generate_private_key(ec.SECP256R1())
        with path.open('xb') as f:
            path.chmod(0o600)
            f.write(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        self.stdout.write('VAPID-ключ создан')
