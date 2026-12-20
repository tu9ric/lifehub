"""Streaming authenticated backups: ZIP -> AES-GCM, bounded memory."""
import os, json, zipfile, tempfile, sqlite3, struct, subprocess
from pathlib import Path
from datetime import datetime, timezone
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
from hub.models import History
MAGIC=b'ORBITBK1'
CHUNK=4*1024*1024

def encrypt(source,target,key):
    aes=AESGCM(key)
    with open(source,'rb') as src,open(target,'xb') as dst:
        os.chmod(target,0o600)
        prefix=os.urandom(8);dst.write(MAGIC+prefix)
        seq=0
        while True:
            block=src.read(CHUNK)
            nonce=prefix+struct.pack('>I',seq)
            sealed=aes.encrypt(nonce,block,MAGIC+struct.pack('>I',seq))
            dst.write(struct.pack('>I',len(sealed))+sealed)
            seq+=1
            if not block:break

def decrypt(source,target,key):
    aes=AESGCM(key)
    with open(source,'rb') as src,open(target,'wb') as dst:
        if src.read(8)!=MAGIC:raise CommandError('Неверный формат копии')
        prefix=src.read(8);seq=0
        while True:
            header=src.read(4)
            if len(header)!=4:raise CommandError('Копия обрезана')
            size=struct.unpack('>I',header)[0]
            if size<16 or size>CHUNK+16:raise CommandError('Некорректный блок')
            sealed=src.read(size)
            block=aes.decrypt(prefix+struct.pack('>I',seq),sealed,MAGIC+struct.pack('>I',seq))
            seq+=1
            if not block:
                if src.read(1):raise CommandError('Лишние данные после конца копии')
                break
            dst.write(block)

class Command(BaseCommand):
    help='Зашифрованная резервная копия. На время копирования остановите запись (см. README).'
    def add_arguments(self,p):
        p.add_argument('--output',default=str(settings.BASE_DIR/'backups'))
        p.add_argument('--key-file',required=True)
        p.add_argument('--check',help='Расшифровать и проверить указанную копию без восстановления')
        p.add_argument('--extract',help='Извлечь проверенную копию в новую папку (только с --check)')
    def handle(self,*args,**opts):
        key_path=Path(opts['key_file'])
        if not key_path.exists():raise CommandError('Создайте ключ: python -c "import secrets; from pathlib import Path; p=Path(\'backup.key\'); p.write_bytes(secrets.token_bytes(32)); p.chmod(0o600)"')
        key=key_path.read_bytes()
        if len(key)!=32:raise CommandError('Ключ должен содержать 32 байта')
        with tempfile.TemporaryDirectory() as tmp:
            archive=Path(tmp)/'data.zip'
            if opts['check']:
                decrypt(opts['check'],archive,key)
                with zipfile.ZipFile(archive) as z:
                    bad=z.testzip()
                    if bad:raise CommandError(f'Повреждён файл {bad}')
                    if opts['extract']:
                        dest=Path(opts['extract'])
                        if dest.exists():raise CommandError('Папка назначения уже существует')
                        for n in z.namelist():
                            if Path(n).is_absolute() or '..' in Path(n).parts:raise CommandError('Недопустимый путь в архиве')
                        dest.mkdir(mode=0o700,parents=True);z.extractall(dest)
                self.stdout.write(self.style.SUCCESS('Копия расшифрована и проверена'))
                return
            db=settings.DATABASES['default']
            metadata={'created_at':datetime.now(timezone.utc).isoformat(),'database':db['ENGINE'],'format':1}
            with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,allowZip64=True) as z:
                if db['ENGINE'].endswith('sqlite3'):
                    snapshot=Path(tmp)/'db.sqlite3'
                    with sqlite3.connect(db['NAME']) as src,sqlite3.connect(snapshot) as dst:src.backup(dst)
                    z.write(snapshot,'db.sqlite3')
                else:
                    dump=Path(tmp)/'database.dump'
                    env={**os.environ,'PGPASSWORD':db['PASSWORD']}
                    subprocess.run(['pg_dump','-h',db['HOST'],'-U',db['USER'],'-d',db['NAME'],'-Fc','-f',str(dump)],env=env,check=True)
                    z.write(dump,'database.dump')
                z.writestr('manifest.json',json.dumps(metadata))
                push_key=Path(os.environ.get('VAPID_KEY_FILE',str(settings.BASE_DIR/'.vapid.private')))
                if push_key.exists():z.write(push_key,'.vapid.private')
                if settings.MEDIA_ROOT.exists():
                    for p in settings.MEDIA_ROOT.rglob('*'):
                        if p.is_file():z.write(p,'media/'+str(p.relative_to(settings.MEDIA_ROOT)))
            dest=Path(opts['output']);dest.mkdir(parents=True,exist_ok=True,mode=0o700)
            output=dest/(datetime.now(timezone.utc).strftime('orbit-%Y%m%dT%H%M%S%fZ')+'.orbit')
            encrypt(archive,output,key)
            self.stdout.write(str(output))
