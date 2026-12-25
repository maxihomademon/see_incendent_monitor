import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from viewer.events import decode, MAX_RAW, MAX_PARSE
from viewer.store import Journal, DAY, now_ms


def example(lane=9):
    cnpl='1.10.100.'+str(lane)
    device='lane-'+cnpl.replace('.','-')+'-transaction_camera'
    event={'code':'CAMTRX_03004','state':'problem','timestamp':'2026-03-19T13:26:48+03:00','source':'transaction.camera'}
    return {'event_ref':'lane.error.camtrx.response_lag.problem.event','origin':{'cnpl':cnpl},
            'payload':{'device_id':device,'host':'192.0.2.39','summary':'Высокое время ответа',
            'description':f'Высокое время ответа; Камера транзакций / Тестовый участок / {lane}; участок Тестовый участок, полоса {lane}, адрес 192.0.2.39, device_id={device}.',
            'event':event,'notification_reason':'problem','metadata':{'lane':str(lane),'lane_id':cnpl,'labels':{'role':'transaction_camera'}}}}


def parse(packet,received=None):
    return decode(json.dumps(packet,ensure_ascii=False).encode(),packet['origin']['cnpl']+'.'+packet['event_ref'],
                  received=received or now_ms())


class MessageTests(unittest.TestCase):
    def test_text(self):
        item=parse(example())
        self.assertEqual(item['notes'],[])
        self.assertEqual(item['lane'],'9')
        self.assertEqual(item['equipment'],'Камера транзакций')
        self.assertEqual(item['cnpl'],'1.10.100.9')
        self.assertEqual(item['code']+' "'+item['description']+'"','CAMTRX_03004 "Высокое время ответа; Камера транзакций / Тестовый участок / 9; участок Тестовый участок, полоса 9, адрес 192.0.2.39, device_id=lane-1-10-100-9-transaction_camera."')

    def test_state(self):
        p=example()
        p['payload']['notification_reason']='repeat'
        self.assertEqual(parse(p)['kind'],'repeat')
        p['payload']['event']['state']='recovery'
        p['payload']['notification_reason']='recovery'
        p['event_ref']=p['event_ref'].replace('problem','recovery')
        self.assertEqual(parse(p)['kind'],'recovery')
        self.assertEqual(parse(p)['notes'],[])

    def test_reversible(self):
        p=example()
        p['payload']['metadata']['lane']='Р2'
        self.assertEqual(parse(p)['lane'],'Р2')
        p['payload']['metadata']={}
        self.assertEqual(parse(p)['lane'],'9')
        self.assertEqual(parse(p)['equipment'],'Камера транзакций')

    def test_technical(self):
        p={'stream':'technical','quarantined':True,'alert':{'status':'resolved','labels':{'alertname':'PROBE',
           'role':'apus_controller','cnpl':'1.2.3.4'},'annotations':{'description':'Тест'}}}
        item=decode(json.dumps(p).encode())
        self.assertEqual((item['kind'],item['lane'],item['equipment'],item['description']),('recovery','4','Контроллер АПУС','Тест'))
        self.assertTrue(item['notes'])

    def test_catalogue_and_routing(self):
        p=example()
        p['payload']['summary']='Тест'
        p['event_ref']='lane.error.camtrx.wrong.problem.event'
        p['payload']['host']='192.0.2.1'
        issues=' '.join(decode(json.dumps(p).encode(),'incorrect.key')['notes'])
        for part in ('маршрутизации','заголовок','event_ref','адрес'):
            self.assertIn(part,issues)

    def test_input_limits(self):
        for body in (b'\xff',b'[]',b'{}',b'{"v":NaN}',b'['*2000,b'X'*(MAX_PARSE+1),b'{"payload":{"event":{"code":"\\ud800"}}}'):
            item=decode(body)
            self.assertTrue(item['notes'])
            self.assertLessEqual(len(item['raw']),MAX_RAW)
            json.dumps(item,ensure_ascii=False).encode()


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory()
        self.path=Path(self.dir.name)/'journal.db'
        self.db=Journal(self.path)

    def tearDown(self):
        self.dir.cleanup()

    def test_numbers_and_filters(self):
        for n in (10,9,2,12,1):
            self.db.add(parse(example(n)))
        for key in ('cnpl','lane'):
            page=self.db.view({'sort':key,'direction':'asc'})
            self.assertEqual([v['lane'] for v in page['items']],['1','2','9','10','12'])
            self.assertNotIn('raw',page['items'][0])
        filtered=self.db.view({'lane':'9','equipment':'Камера транзакций','kind':'problem','q':'вЫСоКоЕ'})
        self.assertEqual(filtered['total'],1)
        self.assertEqual(self.db.view({'q':"' OR 1=1"})['total'],0)
        self.assertEqual(self.db.view({'issues':True})['total'],0)

    def test_snapshot_retention_and_reload(self):
        self.db=Journal(self.path,max_rows=2)
        now=now_ms()
        empty=self.db.view({})
        first=self.db.add(parse(example(9),now))
        self.assertEqual(self.db.view({'until':empty['now'],'snapshot':0})['total'],0)
        self.assertTrue(self.db.get(first)['raw'])
        self.db.add(parse(example(10),now))
        self.assertEqual(self.db.view({'until':now,'snapshot':first})['total'],1)
        self.db.add(parse(example(2),now))
        self.assertIsNone(self.db.get(first))
        self.assertEqual(Journal(self.path).view({})['total'],2)
        with patch('viewer.store.now_ms',return_value=now+8*DAY):
            self.db.cleanup()
        self.assertEqual(self.db.view({})['total'],0)
        with self.db.open() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM bodies').fetchone()[0],0)
            self.assertEqual(tuple(db.execute('SELECT entries,bytes FROM totals').fetchone()),(0,0))

    def test_byte_budget(self):
        journal=Journal(self.path,max_bytes=128*1024)
        for i in range(75):
            journal.add(parse(example(i)))
        with journal.open() as db:
            self.assertLessEqual(db.execute('SELECT bytes FROM totals').fetchone()[0],128*1024)
        self.assertEqual(journal.view({})['items'][0]['lane'],'74')

    def test_csv(self):
        p=example(8)
        p['payload']['description']='=1+1'
        self.db.add(parse(p))
        self.db.add(parse(example(9)))
        body=''.join(self.db.export({'lane':'8'}))
        rows=list(csv.reader(io.StringIO(body.removeprefix('\ufeff')),delimiter=';'))
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[1][9],"'=1+1")


if __name__=='__main__':
    unittest.main()
