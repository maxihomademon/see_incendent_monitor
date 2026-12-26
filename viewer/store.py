import csv
import io
import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from . import incidents
from .events import natural

KINDS = ('problem', 'repeat', 'recovery', 'unknown')
LABELS = {'problem': 'Ошибка', 'repeat': 'Повтор', 'recovery': 'Восстановление', 'unknown': 'Без статуса'}
FIELDS = ('cnpl', 'lane', 'equipment')
MAX_ROWS = 10000
MAX_BYTES = 64 * 1024 * 1024
DAY = 86400000


def now_ms():
    return time.time_ns() // 1000000


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def common(params, now):
    cutoff = params.get('until') or now
    hours = int(params.get('hours') or 168)
    tests, args = ['received BETWEEN ? AND ?'], [cutoff - hours * 3600000, cutoff]
    if 'source' in params:
        tests.append('source=?')
        args.append(params['source'])
    if params.get('snapshot') or (params.get('until') and params.get('snapshot')==0):
        tests.append('id<=?')
        args.append(params['snapshot'])
    for name in FIELDS + ('stream',):
        if params.get(name):
            tests.append(name + '=?')
            args.append(params[name])
    if params.get('issues'):
        tests.append('issues=1')
    if params.get('q', '').strip():
        tests.append('instr(search,?)>0')
        args.append(params['q'].strip().casefold())
    return ' AND '.join(tests), args, cutoff, hours


def with_kind(params, clause, args):
    if params.get('kind') in KINDS:
        return clause + ' AND kind=?', args + [params['kind']]
    return clause, args


def ordering(params):
    key = {'cnpl': 'cnpl_order', 'lane': 'lane_order', 'equipment': 'equipment',
           'received': 'id', 'code': 'code'}.get(params.get('sort'), 'id')
    direction = 'ASC' if params.get('direction') == 'asc' else 'DESC'
    return f"({key}='') ASC, {key} {direction}, id DESC" if key != 'id' else 'id ' + direction


def csv_cell(text):
    text = str(text or '')
    return ("'" + text) if text.lstrip().startswith(('=', '+', '-', '@')) or text[:1] in ('\t', '\r', '\n') else text


class Journal:
    def __init__(self, path, max_rows=MAX_ROWS, max_bytes=MAX_BYTES, initial_source=''):
        self.path = Path(path)
        self.max_rows = max_rows
        self.max_bytes = max_bytes
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.open() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript('''
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, received INTEGER NOT NULL, kind TEXT, stream TEXT,
                    cnpl TEXT, lane TEXT, equipment TEXT, code TEXT, cnpl_order TEXT, lane_order TEXT,
                    issues INTEGER, search TEXT, info TEXT, stored INTEGER, source TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS bodies (id INTEGER PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE, raw TEXT);
                CREATE INDEX IF NOT EXISTS by_time ON events(received);
                CREATE INDEX IF NOT EXISTS by_cnpl ON events(cnpl);
                CREATE INDEX IF NOT EXISTS by_lane ON events(lane);
                CREATE INDEX IF NOT EXISTS by_equipment ON events(equipment);
                CREATE TABLE IF NOT EXISTS totals (slot INTEGER PRIMARY KEY, bytes INTEGER, entries INTEGER);
                INSERT OR IGNORE INTO totals VALUES (1,0,0);
                CREATE TRIGGER IF NOT EXISTS added AFTER INSERT ON events BEGIN
                    UPDATE totals SET bytes=bytes+NEW.stored, entries=entries+1 WHERE slot=1;
                END;
                CREATE TRIGGER IF NOT EXISTS removed AFTER DELETE ON events BEGIN
                    UPDATE totals SET bytes=bytes-OLD.stored, entries=entries-1 WHERE slot=1;
                END;
            ''')
            if not any(row[1]=='source' for row in db.execute('PRAGMA table_info(events)')):
                db.execute("ALTER TABLE events ADD COLUMN source TEXT NOT NULL DEFAULT ''")
                db.execute('UPDATE events SET source=?',(initial_source,))
            db.execute('CREATE INDEX IF NOT EXISTS by_source ON events(source,id)')
            db.commit()
            incidents.initialize(db)
            self.trim(db, now_ms())

    @contextmanager
    def open(self):
        db = sqlite3.connect(self.path, timeout=5, check_same_thread=False)
        try:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('PRAGMA synchronous=NORMAL')
            db.execute('PRAGMA wal_autocheckpoint=256')
            with db:
                yield db
        finally:
            db.close()

    def trim(self, db, now):
        db.execute('DELETE FROM events WHERE received < ?', (now - 7 * DAY,))
        total, count = db.execute('SELECT bytes, entries FROM totals WHERE slot=1').fetchone()
        while total > self.max_bytes or count > self.max_rows:
            n = max(1, count - self.max_rows, min(32, count) if total > self.max_bytes else 0)
            db.execute('DELETE FROM events WHERE id IN (SELECT id FROM events ORDER BY id LIMIT ?)', (n,))
            total, count = db.execute('SELECT bytes, entries FROM totals WHERE slot=1').fetchone()

    def cleanup(self):
        with self.open() as db:
            self.trim(db, now_ms())

    def add(self, doc):
        data = dict(doc)
        raw = data.pop('raw')
        info = encode(data)
        search = '\n'.join(data[k] for k in ('code','summary','description','section','cnpl','lane',
                                              'device','address','equipment','route','mid','role')).casefold()
        amount = len((raw + info + search).encode()) + 512
        with self.open() as db:
            ident = db.execute('''INSERT INTO events(received,kind,stream,cnpl,lane,equipment,code,cnpl_order,
                                 lane_order,issues,search,info,stored,source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                               (data['received'], data['kind'], data['stream'], data['cnpl'], data['lane'],
                                data['equipment'], data['code'], natural(data['cnpl']), natural(data['lane']),
                                int(bool(data['notes'])), search, info, amount, data.get('source',''))).lastrowid
            db.execute('INSERT INTO bodies VALUES (?,?)', (ident, raw))
            incidents.update(db,ident,data)
            if ident % 128 == 0:
                incidents.bound(db)
            self.trim(db, now_ms())
        return ident

    def get(self, ident):
        with self.open() as db:
            row = db.execute('SELECT info,raw,source FROM events JOIN bodies USING(id) WHERE id=?', (ident,)).fetchone()
            return dict(json.loads(row[0]), id=ident, raw=row[1], source=row[2]) if row else None

    def active(self, source, lane=None, cnpl=None, page=1, limit=50):
        with self.open() as db:
            db.execute('BEGIN')
            data = incidents.view(db,source,lane,cnpl,page,limit)
            return dict(data,now=now_ms())

    def view(self, params):
        now = now_ms()
        clause, args, end, hours = common(params, now)
        length = params.get('limit', 25)
        page = params.get('page', 1)
        with self.open() as db:
            db.execute('BEGIN')
            src = params.get('source','')
            last, latest = db.execute('SELECT id,received FROM events WHERE source=? ORDER BY id DESC LIMIT 1',(src,)).fetchone() or (0,0)
            choices = {k: sorted((r[0] for r in db.execute(f"SELECT DISTINCT {k} FROM events WHERE source=? AND {k}<>''",(src,))), key=natural)
                       for k in FIELDS}
            series = {k: [0]*32 for k in KINDS}
            width = max(1, hours * 3600000 // 32)
            sql = f'SELECT kind, min(31,(?-received)/?) AS bucket, count(*) FROM events WHERE {clause} GROUP BY kind,bucket'
            for kind, bucket, n in db.execute(sql, [end, width] + args):
                series[kind][31-bucket] = n
            counts = {k: sum(v) for k,v in series.items()}
            counts['all'] = sum(counts.values())
            series['all'] = list(map(sum,zip(*series.values())))
            clause, args = with_kind(params, clause, args)
            total = counts.get(params.get('kind'), counts['all'])
            page = min(page, max(1,(total + length - 1)//length))
            sql = f'SELECT id,info FROM events WHERE {clause} ORDER BY {ordering(params)} LIMIT ? OFFSET ?'
            rows = [dict(json.loads(row['info']), id=row['id']) for row in db.execute(sql, args+[length,(page-1)*length])]
            return dict(now=end, snapshot=params.get('snapshot',last) if params.get('until') else last, latest=latest, choices=choices, items=rows,
                        series=series, counts=counts, total=total, page=page, latest_id=last,
                        active_total=incidents.total(db,src))

    def export(self, params):
        clause, args, *_ = common(params, now_ms())
        clause, args = with_kind(params, clause, args)
        sql = f'SELECT info FROM events WHERE {clause} ORDER BY {ordering(params)}'
        buf = io.StringIO(newline='')
        writer = csv.writer(buf, delimiter=';', quoting=csv.QUOTE_ALL)
        writer.writerow(['Принято (UTC)','Состояние','C.N.P.L.','Полоса','Участок','Оборудование',
                         'Адрес','device_id','Код','Описание','Ключ маршрутизации','Message ID','Замечания'])
        yield '\ufeff'+buf.getvalue()
        with self.open() as db:
            for index, row in enumerate(db.execute(sql, args)):
                e = json.loads(row[0])
                t = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(e['received']/1000))
                buf.seek(0)
                buf.truncate()
                writer.writerow(map(csv_cell,[t, LABELS[e['kind']],e['cnpl'],e['lane'],e['section'],e['equipment'],
                                              e['address'],e['device'],e['code'],e['description'],e['route'],e['mid'],
                                              ' / '.join(e['notes'])]))
                yield buf.getvalue()
