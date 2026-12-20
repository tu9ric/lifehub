import os
import io, json, zipfile, csv, re, tempfile
from pathlib import Path
from datetime import timedelta
from uuid import UUID
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse, HttpResponse, FileResponse
from django.shortcuts import render, get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST, require_GET
from .models import Workspace, Item, History, Receipt, Attachment
from .validation import validate

@ensure_csrf_cookie
@login_required
def shell(request):
    return render(request,'index.html',{'owner_id':request.user.pk})

@ensure_csrf_cookie
def session(request):
    if not request.user.is_authenticated: return JsonResponse({'error':'Войдите для синхронизации'},status=401)
    return JsonResponse({'id':request.user.pk,'username':request.user.username})

@require_POST
def sync(request):
    if not request.user.is_authenticated: return JsonResponse({'error':'Войдите для синхронизации'},status=401)
    try:
        body = json.loads(request.body)
        operations = body.get('operations',[])
        if not isinstance(operations,list) or len(operations)>100: raise ValueError('До 100 операций за запрос')
        since = int(body.get('since',0))
        if since < 0: raise ValueError('Некорректный курсор')
        for op in operations: validate(op)
    except (ValueError,TypeError,KeyError,AttributeError) as exc:
        return JsonResponse({'error':str(exc)},status=400)
    results = []
    with transaction.atomic():
        Workspace.objects.get_or_create(owner=request.user)
        workspace = Workspace.objects.select_for_update().get(owner=request.user)
        if since>workspace.revision:
            return JsonResponse({'error':'Сервер восстановлен из более ранней копии. Сохраните локальные данные перед повторным подключением.'},status=409)
        for op in operations:
            receipt = Receipt.objects.filter(owner=request.user,operation=op['operation']).first()
            if receipt:
                results.append(receipt.result); continue
            item = Item.objects.filter(pk=op['id'],owner=request.user).first()
            if item is None and Item.objects.filter(pk=op['id']).exists():
                transaction.set_rollback(True)
                return JsonResponse({'error':'Недоступный идентификатор'},status=400)
            if (item.version if item else 0) != op['base']:
                result = {'operation':op['operation'],'status':'conflict','server':item.payload() if item else None,'local':op}
            else:
                if item and item.kind != op['kind']:
                    transaction.set_rollback(True)
                    return JsonResponse({'error':'Нельзя менять тип записи'},status=400)
                if item and item.kind=='account' and op.get('deleted'):
                    from django.db.models import Q
                    if Item.objects.filter(owner=request.user,kind='entry',deleted=False).filter(Q(data__account=str(item.pk))|Q(data__target=str(item.pk))).exists():
                        transaction.set_rollback(True)
                        return JsonResponse({'error':'Счёт используется в операциях'},status=400)
                if op['kind']=='entry' and not op.get('deleted'):
                    refs = [op['data']['account']]
                    if op['data']['type']=='transfer': refs.append(op['data']['target'])
                    try:
                        ids = [UUID(str(x)) for x in refs]
                    except ValueError:
                        transaction.set_rollback(True)
                        return JsonResponse({'error':'Некорректный счёт'},status=400)
                    if Item.objects.filter(owner=request.user,kind='account',deleted=False,pk__in=ids).count()!=len(set(ids)):
                        transaction.set_rollback(True)
                        return JsonResponse({'error':'Счёт отсутствует или удалён'},status=400)
                if item: History.objects.create(item=item,snapshot=item.payload())
                else: item = Item(id=op['id'],owner=request.user,kind=op['kind'],version=0)
                workspace.revision += 1
                item.data = op['data']; item.version += 1; item.revision = workspace.revision
                item.deleted = bool(op.get('deleted',False)); item.save()
                result = {'operation':op['operation'],'status':'ok','item':item.payload()}
            Receipt.objects.create(owner=request.user,operation=op['operation'],result=result)
            results.append(result)
        workspace.save()
        changes = [x.payload() for x in Item.objects.filter(owner=request.user,revision__gt=since).order_by('revision')]
        cursor = workspace.revision
    return JsonResponse({'results':results,'changes':changes,'cursor':cursor})

@login_required
@require_GET
def history(request, item_id):
    item = get_object_or_404(Item,pk=item_id,owner=request.user)
    rows = item.history.filter(created_at__gte=timezone.now()-timedelta(days=30)).order_by('-created_at')
    return JsonResponse({'history':[{'at':h.created_at.isoformat(),'snapshot':h.snapshot} for h in rows]})

@login_required
@require_POST
def upload(request):
    f = request.FILES.get('file')
    if not f or f.size > 100*1024*1024: return JsonResponse({'error':'Размер файла должен быть до 100 МБ'},status=400)
    item = Attachment.objects.create(owner=request.user,name=Path(f.name).name,file=f)
    return JsonResponse({'id':str(item.pk),'name':item.name,'url':f'/api/files/{item.pk}/'})

@login_required
@require_GET
def attachment(request,item_id):
    item = get_object_or_404(Attachment,pk=item_id,owner=request.user)
    response = FileResponse(item.file.open('rb'),as_attachment=True,filename=item.name)
    response['X-Content-Type-Options']='nosniff'
    return response

def ics_text(value):
    return str(value).replace('\\','\\\\').replace('\n','\\n').replace(';','\\;').replace(',','\\,')

@login_required
@require_GET
def export(request):
    items = list(Item.objects.filter(owner=request.user,deleted=False))
    out = tempfile.TemporaryFile()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('lifehub.json',json.dumps([x.payload() for x in items],ensure_ascii=False,indent=2))
        for item in items:
            if item.kind=='note':
                title = re.sub(r'[^\w .-]','_',item.data.get('title','Заметка'))[:100]
                content = item.data.get('content','')
                for f in Attachment.objects.filter(owner=request.user):
                    content = content.replace(f'/api/files/{f.pk}/',f'../attachments/{f.pk}/{f.name}')
                z.writestr(f'notes/{title}-{item.pk}.md',content)
        for f in Attachment.objects.filter(owner=request.user):
            if f.file and Path(f.file.path).exists(): z.write(f.file.path,f'attachments/{f.pk}/{f.name}')
        for kind in ['entry','account','record','task']:
            selected = [i for i in items if i.kind==kind]
            fields = sorted({k for i in selected for k in i.data})
            buf = io.StringIO(); writer = csv.DictWriter(buf,fieldnames=['id']+fields); writer.writeheader()
            for i in selected:
                row = {'id':str(i.pk),**i.data}
                for k,v in row.items():
                    if isinstance(v,(dict,list)): row[k]=json.dumps(v,ensure_ascii=False)
                    if isinstance(row[k],str) and row[k].startswith(('=','+','-','@')): row[k]="'"+row[k]
                writer.writerow(row)
            z.writestr(f'{kind}.csv','\ufeff'+buf.getvalue())
        lines = ['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Lifehub//RU','X-WR-TIMEZONE:Asia/Tomsk']
        for i in items:
            if i.kind!='event': continue
            d=i.data
            lines += ['BEGIN:VEVENT',f'UID:{i.pk}@lifehub',f'DTSTAMP:{timezone.now().strftime("%Y%m%dT%H%M%SZ")}',f'SUMMARY:{ics_text(d.get("title",""))}']
            for key,label in [('start','DTSTART'),('end','DTEND')]:
                value=d[key].replace('-','').replace(':','')
                if d.get('allDay'): lines.append(f'{label};VALUE=DATE:{value[:8]}')
                else: lines.append(f'{label};TZID=Asia/Tomsk:{value[:15] if len(value)>=15 else value+"00"}')
            if d.get('repeat') in ['daily','weekly','monthly','yearly']: lines.append('RRULE:FREQ='+d['repeat'].upper())
            lines.append('END:VEVENT')
        lines.append('END:VCALENDAR'); z.writestr('calendar.ics','\r\n'.join(lines)+'\r\n')
    out.seek(0)
    return FileResponse(out,as_attachment=True,filename='lifehub-export.zip')

@require_GET
def service_worker(request):
    response=HttpResponse((settings.BASE_DIR/'static/sw.js').read_text(),content_type='application/javascript')
    response['Cache-Control']='no-cache'; response['Service-Worker-Allowed']='/'
    return response

def setup(request):
    from django.contrib.auth import get_user_model,login
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError
    from django.shortcuts import redirect
    User=get_user_model()
    if User.objects.exists() or not settings.DEBUG or request.META.get('REMOTE_ADDR') not in ['127.0.0.1','::1']:
        return redirect('/login/')
    error=''
    if request.method=='POST':
        name=request.POST.get('username','').strip();password=request.POST.get('password','')
        try:
            if not name or len(name)>150:raise ValidationError('Укажите имя пользователя до 150 символов')
            if password!=request.POST.get('confirm'):raise ValidationError('Пароли не совпадают')
            validate_password(password)
            with transaction.atomic():
                if User.objects.exists():return redirect('/login/')
                user=User.objects.create_user(username=name,password=password)
            login(request,user)
            return redirect('/')
        except ValidationError as exc:error=' '.join(exc.messages)
    return render(request,'setup.html',{'error':error})

@login_required
def push_config(request):
    from cryptography.hazmat.primitives import serialization
    from base64 import urlsafe_b64encode
    path=Path(os.environ.get('VAPID_KEY_FILE',str(settings.BASE_DIR/'.vapid.private')))
    if not path.exists():return JsonResponse({'error':'На сервере выполните manage.py initpush'},status=503)
    key=serialization.load_pem_private_key(path.read_bytes(),password=None)
    public=key.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
    return JsonResponse({'publicKey':urlsafe_b64encode(public).decode().rstrip('=')})

@login_required
@require_POST
def push_subscribe(request):
    from urllib.parse import urlparse
    from .models import PushSubscription
    try:
        data=json.loads(request.body);url=urlparse(data['endpoint'])
        hosts=['fcm.googleapis.com','updates.push.services.mozilla.com','web.push.apple.com']
        if url.scheme!='https' or not any(url.hostname==h or url.hostname.endswith('.'+h) for h in hosts):raise ValueError('Неподдерживаемый сервер push')
        if not data['keys']['p256dh'] or not data['keys']['auth']:raise ValueError('Отсутствуют ключи')
        old=PushSubscription.objects.filter(endpoint=data['endpoint']).first()
        if old and old.owner_id!=request.user.pk:return JsonResponse({'error':'Подписка принадлежит другому аккаунту'},status=409)
        PushSubscription.objects.update_or_create(endpoint=data['endpoint'],defaults={'owner':request.user,'data':data})
        return JsonResponse({'ok':True})
    except (ValueError,KeyError,TypeError,AttributeError):return JsonResponse({'error':'Некорректная push-подписка'},status=400)
