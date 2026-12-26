import json
import re

from .events import CATALOG, decode, natural

ACTIVE_LIMIT = 10000


def signal(e):
    location = e['cnpl'] or e['lane']
    asset = e['device'] or e['address'] or e.get('fingerprint') or e['role']
    return json.dumps([e['stream'],location,e['code'],asset],ensure_ascii=False,separators=(',',':'))


def compact(e):
    title = e['summary'] or e['description'].partition(';')[0]
    title = re.split(r'\s+CNPL\s+\d+\.\d+\.\d+\.\d+',title,maxsplit=1,flags=re.I)[0].strip()
    if not title:
        title = CATALOG.get(e['code'],[e['code']])[0]
    place = ' · '.join(v for v in ('CNPL '+e['cnpl'] if e['cnpl'] else '',e['address']) if v)
    if not place:
        return title
    return title+(' ' if title.endswith(('.','!','?','…')) else '. ')+place


def update(db, ident, e):
    if e['kind'] not in ('problem','repeat','recovery') or e['code']=='БЕЗ КОДА':
        return
    key = (e.get('source',''), signal(e))
    previous = db.execute('SELECT hits,started,stamp FROM incidents WHERE source=? AND signal=?',key).fetchone()
    closing = e['kind']=='recovery'
    started, stamp = e.get('started'), e.get('happened')
    hits = 0
    if previous:
        count, old_start, old_stamp = previous
        dated = started is not None and old_start is not None
        if dated and started < old_start:
            return
        if dated and started == old_start and not count and not closing:
            return
        if not dated and stamp and old_stamp and stamp < old_stamp:
            return
        if count and not (dated and started > old_start):
            hits = count
            started = started or old_start
            stamp = stamp or old_stamp
    values = (*key,ident,e['lane'],e['cnpl'],e['code'],compact(e) if not closing else '',
              0 if closing else hits+1,started,stamp)
    db.execute('''INSERT OR REPLACE INTO incidents
        (source,signal,last_id,lane,cnpl,code,description,hits,started,stamp)
        VALUES (?,?,?,?,?,?,?,?,?,?)''',values)


def bound(db):
    if db.execute('SELECT count(*) FROM incidents').fetchone()[0] > ACTIVE_LIMIT:
        db.execute('''DELETE FROM incidents WHERE hits>0 AND last_id < (
            SELECT last_id FROM incidents WHERE hits>0 ORDER BY last_id DESC LIMIT 1 OFFSET ?
        )''',(ACTIVE_LIMIT-1,))


def initialize(db):
    db.execute('BEGIN IMMEDIATE')
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='incidents'").fetchone():
        return
    db.execute('''CREATE TABLE incidents (
        source TEXT NOT NULL, signal TEXT NOT NULL, last_id INTEGER PRIMARY KEY,
        lane TEXT, cnpl TEXT, code TEXT, description TEXT, hits INTEGER NOT NULL,
        started INTEGER, stamp INTEGER, UNIQUE(source,signal)
    )''')
    db.execute('CREATE INDEX current_by_source ON incidents(source,last_id) WHERE hits>0')
    db.execute('CREATE INDEX known_lanes ON events(source,lane,cnpl)')
    db.execute('''CREATE TRIGGER discard_closed AFTER DELETE ON events BEGIN
        DELETE FROM incidents WHERE last_id=OLD.id AND hits=0;
    END''')
    rows = db.execute('''SELECT id,source,info,raw FROM events JOIN bodies USING(id)
                         WHERE kind IN ('problem','repeat','recovery') ORDER BY id''')
    for ident,source,info,raw in rows:
        event = json.loads(info)
        event['source'] = source
        if 'started' not in event:
            details = decode(raw.encode(),routing_key=event['route'])
            event['started'] = details.get('started')
            event['fingerprint'] = details.get('fingerprint')
        update(db,ident,event)
    bound(db)


def total(db,source):
    return db.execute('SELECT count(*) FROM incidents WHERE source=? AND hits>0',(source,)).fetchone()[0]


def view(db,source,lane,cnpl,page,limit):
    lanes = {}
    for number,coordinate in db.execute('SELECT DISTINCT lane,cnpl FROM events WHERE source=?',(source,)):
        if number or coordinate:
            lanes[number,coordinate] = 0
    overall = 0
    for number,coordinate,count in db.execute('''SELECT lane,cnpl,count(*) FROM incidents
        WHERE source=? AND hits>0 GROUP BY lane,cnpl''',(source,)):
        lanes[number,coordinate] = count
        overall += count
    choices = [dict(lane=n,cnpl=c,count=lanes[n,c]) for n,c in sorted(lanes,
               key=lambda k:(not k[0],natural(k[0]),natural(k[1])))]
    clause = 'source=? AND hits>0'
    args = [source]
    if lane is not None:
        clause += ' AND lane=?'
        args.append(lane)
    if cnpl is not None:
        clause += ' AND cnpl=?'
        args.append(cnpl)
    count = db.execute('SELECT count(*) FROM incidents WHERE '+clause,args).fetchone()[0]
    page = min(page,max(1,(count+limit-1)//limit))
    query = '''SELECT last_id AS id,code,description,lane,cnpl,hits AS count
               FROM incidents WHERE '''+clause+' ORDER BY last_id DESC LIMIT ? OFFSET ?'
    items = [dict(row) for row in db.execute(query,args+[limit,(page-1)*limit])]
    return dict(items=items,lanes=choices,active_total=overall,total=count,page=page,limit=limit)
