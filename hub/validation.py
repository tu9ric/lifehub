from datetime import date, datetime
from uuid import UUID
from .models import KINDS

def validate(op):
    if not isinstance(op,dict): raise ValueError('Некорректная операция')
    UUID(str(op.get('id',''))); UUID(str(op.get('operation','')))
    if op.get('kind') not in KINDS: raise ValueError('Неизвестный тип записи')
    if type(op.get('base')) is not int or op['base'] < 0: raise ValueError('Некорректная версия')
    d = op.get('data')
    if not isinstance(d,dict): raise ValueError('Данные должны быть объектом')
    for key in ['title','content','tags','description','category','status','type','folder','project','parent','goal','calendar','account','target','repeat']:
        if key in d and not isinstance(d[key],str): raise ValueError(f'Поле {key} должно быть строкой')
    for key in ['nodes','strokes','links','fields','widgets','navOrder']:
        if key in d and not isinstance(d[key],list): raise ValueError(f'Поле {key} должно быть списком')
    if d.get('repeat','') not in ['','daily','weekly','monthly','yearly']: raise ValueError('Некорректное повторение')
    if not isinstance(d.get('title',''),str) or len(d.get('title','')) > 500: raise ValueError('Слишком длинное название')
    for key in ['date','due']:
        if d.get(key): date.fromisoformat(d[key])
    if op['kind'] == 'event':
        start = datetime.fromisoformat(d['start']); end = datetime.fromisoformat(d['end'])
        if end <= start: raise ValueError('Конец события должен быть позже начала')
    if op['kind'] in ['account','entry','budget','saving','payment']:
        amount = d.get('amount',0)
        if type(amount) is not int or abs(amount) > 10**15: raise ValueError('Сумма должна быть целым числом копеек')
        if op['kind'] != 'account' and amount < 0: raise ValueError('Сумма не может быть отрицательной')
    if op['kind'] == 'entry':
        if d.get('type') not in ['income','expense','transfer']: raise ValueError('Некорректный тип операции')
        if not d.get('account'): raise ValueError('Выберите счёт')
        if d['type'] == 'transfer' and (not d.get('target') or d['target'] == d['account']): raise ValueError('Выберите другой счёт получателя')
