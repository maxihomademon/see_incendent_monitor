from contextlib import closing
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from viewer.events import decode
from viewer.store import DAY, Journal, now_ms


def incident(kind='problem', lane=1, segment=12, address='192.0.2.11', device='A',
             source='one', start=0, code='DW_04105'):
    cnpl=f'1.1.{segment}.{lane}'
    state='recovery' if kind=='recovery' else 'problem'
    title='Долгий выезд с обычной полосы, более 12 с'
    ref='lane.error.dw.long_departure.'+state+'.event'
    stamp=f'2026-03-19T{start:02d}:00:00Z'
    end=f'2026-03-19T{start:02d}:30:00Z'
    packet={'origin':{'cnpl':cnpl},'event_ref':ref,'payload':{
        'summary':title,'description':title+'; устройство '+device,
        'host':address,'device_id':device,'notification_reason':kind,
        'metadata':{'lane':str(lane),'starts_at':stamp},
        'event':{'code':code,'state':state,'timestamp':end if state=='recovery' else stamp}}}
    doc=decode(json.dumps(packet).encode(),cnpl+'.'+ref,received=now_ms())
    return dict(doc,source=source)


class ActiveTests(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path=Path(directory.name)/'test.db'
        self.db=Journal(self.path)

    def test_one_row_per_error(self):
        for kind in ('problem','repeat','problem'):
            self.db.add(incident(kind))
        data=self.db.active('one')
        self.assertEqual((data['total'],data['items'][0]['count']),(1,3))
        self.assertEqual(data['items'][0]['description'],
                         'Долгий выезд с обычной полосы, более 12 с. CNPL 1.1.12.1 · 192.0.2.11')
        self.db.add(incident('recovery'))
        self.assertEqual(self.db.active('one')['items'],[])
        self.assertEqual(self.db.active('one')['lanes'][0]['count'],0)
        self.assertEqual(self.db.view({'source':'one'})['total'],4)
        self.db.add(incident(start=1))
        self.assertEqual(self.db.active('one')['items'][0]['count'],1)

    def test_repeat_before_initial_and_late_delivery(self):
        self.db.add(incident('repeat'))
        self.assertEqual(self.db.active('one')['total'],1)
        self.db.add(incident('recovery'))
        self.db.add(incident('repeat'))
        self.assertEqual(self.db.active('one')['total'],0)
        self.db.add(incident(start=2))
        self.db.add(incident('repeat',start=2))
        self.db.add(incident('recovery',start=0))
        self.db.add(incident('problem',start=0))
        self.assertEqual(self.db.active('one')['items'][0]['count'],2)

    def test_by_lane_coordinate_code_device_and_broker(self):
        for kw in ({},{'segment':17},{'lane':10},{'lane':2},{'code':'LC_09001'},
                   {'device':'B'},{'source':'two'}):
            self.db.add(incident(**kw))
        self.db.add(incident('recovery'))
        self.assertEqual(self.db.active('one')['active_total'],5)
        self.assertEqual(self.db.active('two')['total'],1)
        self.assertEqual(self.db.active('one',lane='1')['total'],3)
        self.assertEqual(self.db.active('one',cnpl='1.1.12.1')['total'],2)
        self.assertEqual([x['lane'] for x in self.db.active('one')['lanes']],['1','1','2','10'])
        self.assertEqual(self.db.active('one',lane='1',cnpl='1.1.12.2')['items'],[])
        self.assertEqual(self.db.view({'source':'one','hours':1,'kind':'recovery'})['active_total'],5)

    def test_fallback_address_and_technical(self):
        for address in ('192.0.2.7','192.0.2.8'):
            self.db.add(incident(device='',address=address))
        self.db.add(incident('recovery',device='',address='192.0.2.7'))
        self.assertEqual(self.db.active('one')['total'],1)
        for state,n in [('firing',2),('resolved',1)]:
            alert={'status':state,'labels':{'cnpl':'1.1.12.1','alertname':'Alert1'},
                   'annotations':{'summary':'Пропала связь'},'startsAt':'2026-01-01T10:01:00Z'}
            doc=decode(json.dumps({'stream':'technical','alert':alert}).encode(),received=now_ms())
            self.db.add(dict(doc,source='one'))
            self.assertEqual(self.db.active('one')['total'],n)

    def test_retention_and_restart(self):
        self.db=Journal(self.path,max_rows=1)
        self.db.add(incident())
        self.db.add(incident('repeat'))
        self.db.add(incident(lane=2))
        with patch('viewer.store.now_ms',return_value=now_ms()+8*DAY):
            self.db.cleanup()
        self.assertEqual(self.db.view({'source':'one'})['total'],0)
        reopened=Journal(self.path)
        self.assertEqual(reopened.active('one',lane='1')['items'][0]['count'],2)
        reopened.add(incident('recovery'))
        self.assertEqual(reopened.active('one',lane='1')['total'],0)

    def test_first_upgrade_from_legacy_rows(self):
        path=self.path.with_name('v1.db')
        with closing(sqlite3.connect(path)) as old, old:
            old.execute('''CREATE TABLE events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, received INTEGER, kind TEXT, stream TEXT,
                cnpl TEXT, lane TEXT, equipment TEXT, code TEXT, cnpl_order TEXT, lane_order TEXT,
                issues INTEGER, search TEXT, info TEXT, stored INTEGER, source TEXT)''')
            old.execute('CREATE TABLE bodies (id INTEGER PRIMARY KEY, raw TEXT)')
            for event in [incident(),incident('repeat'),incident(lane=2),incident('recovery',lane=2)]:
                raw=event.pop('raw')
                event.pop('started')
                event.pop('fingerprint')
                ident=old.execute('''INSERT INTO events(received,kind,cnpl,lane,info,source)
                    VALUES(?,?,?,?,?,?)''',(event['received'],event['kind'],event['cnpl'],
                                            event['lane'],json.dumps(event),'one')).lastrowid
                old.execute('INSERT INTO bodies VALUES(?,?)',(ident,raw))
        for _ in range(2):
            data=Journal(path).active('one')
            self.assertEqual(data['total'],1)
            self.assertEqual(data['items'][0]['count'],2)

    def test_paging_and_unrecognised(self):
        self.db.add(dict(decode(b'invalid',received=now_ms()),source='one'))
        self.assertEqual(self.db.active('one')['total'],0)
        for n in range(52):
            self.db.add(incident(device=str(n)))
        result=self.db.active('one',page=2)
        self.assertEqual(len(result['items']),2)
        self.assertEqual(result['total'],52)
        self.db.add(incident('recovery',device='0'))
        self.db.add(incident('recovery',device='1'))
        self.assertEqual(self.db.active('one',page=2)['page'],1)
