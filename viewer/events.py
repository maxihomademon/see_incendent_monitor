import json
import re
from pathlib import Path
from datetime import datetime

EQUIPMENT = json.loads(Path(__file__).with_name('equipment.json').read_bytes())
CATALOG = json.loads(Path(__file__).with_name('catalog.json').read_bytes())
ROLES = EQUIPMENT['roles']
PREFIX = EQUIPMENT['codes']
COORD = re.compile(r'[0-9]{1,14}(?:\.[0-9]{1,14}){3}')
DEVICE = re.compile(r'^lane-(\d+)-(\d+)-(\d+)-(\d+)-(.+)$')
CODE = re.compile(r'[A-Z]+_\d{5}')
MAX_RAW = 128 * 1024
MAX_PARSE = 1024 * 1024


def pick(*parts, n=220):
    for value in parts:
        if type(value) in (str, int, float):
            text = str(value).strip().replace('\x00', '�')
            if text:
                return text[:n]
    return ''


def obj(value):
    return value if isinstance(value, dict) else {}


def natural(s):
    return re.sub(r'[0-9]+', lambda m: m[0].lstrip('0').zfill(18), s.casefold())


def no_constant(value):
    raise ValueError('Недопустимое число')


def event_time(raw):
    try:
        dt = datetime.fromisoformat(raw.replace('Z', '+00:00'))
        if dt.tzinfo is not None and 1970 <= dt.year <= 9999:
            return int(dt.timestamp() * 1000)
    except (ValueError, OverflowError, OSError):
        pass
    return None


def parse(body, routing_key='', message_id='', headers=None, received=0):
    headers = obj(headers)
    notes = []
    raw = body[:MAX_RAW].decode('utf-8', 'replace')
    truncated = len(body) > MAX_RAW
    if truncated:
        notes.append('Показаны только первые 128 КиБ тела сообщения.')
    packet = {}
    if len(body) > MAX_PARSE:
        notes.append('Размер сообщения превышает 1 МиБ. Разбор пропущен.')
    else:
        try:
            packet = json.loads(body.decode('utf-8-sig'),parse_constant=no_constant)
            if not isinstance(packet, dict):
                packet = {}
                notes.append('Ожидался JSON-объект.')
        except (ValueError, UnicodeError, RecursionError):
            notes.append('Тело не удалось прочитать как JSON в UTF-8.')
    stream = pick(packet.get('stream'))
    if isinstance(packet.get('body'), dict) and 'payload' not in packet:
        packet = packet['body']
    technical = stream == 'technical' or isinstance(packet.get('alert'), dict)
    alert = obj(packet.get('alert')) if technical else packet
    payload = obj(packet.get('payload'))
    if not payload and 'event' in packet:
        payload = packet
    meta = obj(payload.get('metadata'))
    cat = obj(meta.get('catalog'))
    labels = obj(meta.get('labels')) or obj(alert.get('labels'))
    annot = obj(meta.get('annotations')) or obj(alert.get('annotations'))
    event = obj(payload.get('event'))
    src = obj(packet.get('origin'))
    stream = 'technical' if technical or ('labels' in alert and not payload) else ('document' if payload else 'unknown')
    route = pick(routing_key, n=512)
    route_cnpl = '.'.join(route.split('.')[:4])
    if not COORD.fullmatch(route_cnpl):
        route_cnpl = ''
    code = pick(event.get('code'), payload.get('code'), labels.get('error-code'), labels.get('error_code'),
                cat.get('code'), labels.get('alertname'), packet.get('code'), n=140)
    state = pick(event.get('state'), alert.get('status'), payload.get('state'), packet.get('state')).lower()
    reason = pick(payload.get('notification_reason'), packet.get('notification_reason')).lower()
    if state in ('recovery', 'resolved', 'ok', 'recovered') or reason == 'recovery':
        kind = 'recovery'
    elif reason in ('repeat', 'repeat interval elapsed') or state == 'repeat':
        kind = 'repeat'
    elif state in ('problem', 'firing', 'alarm', 'error') or reason == 'problem':
        kind = 'problem'
    else:
        kind = 'unknown'
    device = pick(payload.get('device_id'), meta.get('device_id'), labels.get('device_id'),
                  labels.get('device-id'), labels.get('host_id'), packet.get('device_id'), n=340)
    dev = DEVICE.fullmatch(device)
    dev_cnpl = '.'.join(dev.groups()[:4]) if dev else ''
    cnpl = pick(src.get('cnpl'), meta.get('cnpl'), labels.get('cnpl'), packet.get('cnpl'),
                route_cnpl, dev_cnpl, n=80)
    lanes = (meta.get('lane'), labels.get('lane'), meta.get('lane_id'), labels.get('lane_id'),
             packet.get('lane'), labels.get('physical_lane_id'))
    lane = next((v for v in map(pick, lanes) if v and not COORD.fullmatch(v)), '')
    if not lane and COORD.fullmatch(cnpl):
        lane = cnpl.split('.')[-1]
    lane = lane[:80]
    section = pick(meta.get('section'), meta.get('plaza'), labels.get('plaza'), labels.get('section'), meta.get('site'))
    address = pick(payload.get('host'), meta.get('target'), labels.get('target'), labels.get('address'),
                   labels.get('ip'), labels.get('instance'), packet.get('host'))
    display = pick(labels.get('display_name'), meta.get('display_name'))
    role = pick(labels.get('role'), meta.get('role'), labels.get('actor'), dev[5] if dev else '',
                event.get('source')).lower().replace('-', '_').replace('.', '_')
    if role not in ROLES and dev and dev[5] in ROLES:
        role = dev[5]
    typed = ROLES.get(role) if role not in ('host', 'other') else ''
    equipment = pick(typed, cat.get('group'), PREFIX.get(code.partition('_')[0]),
                     display.partition(' / ')[0], labels.get('equipment_hostname'), meta.get('equipment_hostname'),
                     ROLES.get(role), meta.get('group'), labels.get('group'), role, n=160)
    summary = pick(payload.get('summary'), annot.get('summary'), cat.get('title'), packet.get('summary'), n=512)
    description = pick(payload.get('description'), annot.get('description'), packet.get('description'),
                       packet.get('message'), n=4097)
    if len(description)>4096:
        notes.append('В строке оставлены первые 4096 символов описания. Проверьте тело сообщения.')
        description=description[:4096]
    if not summary:
        summary = description.partition(';')[0][:512]
    if not description:
        description = summary
    ref = pick(packet.get('event_ref'), n=320)
    timestamp = pick(event.get('timestamp'), alert.get('endsAt') if kind == 'recovery' else '',
                     alert.get('startsAt'), packet.get('timestamp'), packet.get('received_at'))
    happened = event_time(timestamp)
    started = event_time(pick(meta.get('starts_at'), alert.get('startsAt')))
    fingerprint = pick(payload.get('id'),alert.get('fingerprint'))
    if stream == 'document':
        if not CODE.fullmatch(pick(event.get('code'))):
            notes.append('Поле payload.event.code отсутствует или не соответствует формату D5.')
        elif code not in CATALOG:
            notes.append('В каталоге этой версии нет такого кода. Проверьте пользовательские правила.')
        else:
            title, base_ref = CATALOG[code]
            if pick(payload.get('summary'),n=2048) != title:
                notes.append('По каталогу для этого кода ожидается заголовок «'+title+'».')
            if state in ('problem','recovery') and ref != f'{base_ref}.{state}.event':
                notes.append('Для этого кода и состояния ожидается event_ref '+base_ref+'.'+state+'.event.')
        if not COORD.fullmatch(pick(src.get('cnpl'))):
            notes.append('В origin.cnpl ожидаются четыре числа через точку.')
        if state not in ('problem', 'recovery'):
            notes.append('Неизвестное состояние payload.event.state.')
        elif reason not in (('problem','repeat') if state=='problem' else ('recovery',)):
            notes.append('Поле notification_reason отсутствует или не согласовано с состоянием.')
        if not pick(payload.get('description')):
            notes.append('Нет payload.description. Выведен краткий текст.')
        elif summary and not description.startswith(summary):
            notes.append('Описание не начинается с заголовка payload.summary.')
        if not pick(payload.get('host')) or not pick(payload.get('device_id')):
            notes.append('Проверьте payload.host и payload.device_id.')
        if not event_time(pick(event.get('timestamp'))):
            notes.append('Нет корректной метки времени события с часовым поясом.')
        if not ref or not ref.endswith(f'.{state}.event'):
            notes.append('Поле event_ref не согласовано с состоянием события.')
        if not route or route != f'{cnpl}.{ref}':
            notes.append('Ключ маршрутизации отличается от origin.cnpl + event_ref.')
        if cat.get('code') and cat['code'] != code:
            notes.append('Код события отличается от кода в каталоге сообщения.')
        if labels.get('cnpl') and labels['cnpl'] != cnpl:
            notes.append('C.N.P.L. меток отличается от origin.cnpl.')
        if labels.get('error-code') and labels['error-code'] != code:
            notes.append('Код события отличается от error-code в метках.')
        if pick(meta.get('target')) and meta['target']!=address:
            notes.append('Адрес в payload.host отличается от metadata.target.')
        described, sep, described_id = description.rpartition(', device_id=')
        if sep and device and not truncated and described_id.removesuffix('.') != device:
            notes.append('В описании указан другой device_id.')
        if ', адрес ' in described and address and described.rpartition(', адрес ')[2] != address:
            notes.append('В описании указан другой адрес.')
    elif stream == 'technical':
        if packet.get('quarantined') or headers.get('quarantined'):
            notes.append('Сообщение помещено в карантин отправителем.')
        if not code or kind == 'unknown':
            notes.append('У технического оповещения отсутствует код или состояние.')
    elif not notes:
        notes.append('Неизвестная структура сообщения.')
    if not code:
        code = 'БЕЗ КОДА'
    if not description:
        description = notes[0] if notes else 'Описание отсутствует'
    return dict(received=received, happened=happened, started=started, fingerprint=fingerprint,
                cnpl=cnpl, lane=lane, equipment=equipment,
                role=role, section=section, address=address, device=device, code=code, kind=kind,
                summary=summary, description=description, stream=stream, route=route, ref=ref,
                mid=pick(message_id, headers.get('event_id'), meta.get('event_id'), packet.get('uuid')),
                severity=pick(meta.get('severity'), labels.get('severity'), headers.get('severity')),
                reason=pick(packet.get('reason'), headers.get('classification_reason'), reason),
                notes=notes, raw=raw, size=len(body), truncated=truncated)


def decode(*args, **kwargs):
    try:
        doc = parse(*args, **kwargs)
        for key, value in doc.items():
            if isinstance(value, str):
                doc[key] = value.encode('utf-8', 'replace').decode('utf-8')
        return doc
    except (TypeError, ValueError, RecursionError, OverflowError, AttributeError):
        body = args[0] if args else kwargs['body']
        doc = parse(b'', received=kwargs.get('received', 0))
        doc.update(raw=body[:MAX_RAW].decode('utf-8', 'replace'), size=len(body), truncated=len(body)>MAX_RAW)
        return doc
