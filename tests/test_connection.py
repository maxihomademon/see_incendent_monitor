import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from cryptography.fernet import Fernet
from pydantic import ValidationError

from viewer.broker import ConfigError, Receiver
from viewer.connection import ConnectionForm, SettingsStore
from viewer.events import decode
from viewer.store import Journal, now_ms


def params(**changes):
    values = dict(host='192.0.2.14',port=25672,login='user',vhost='/',exchange='test.events',
                  password=secrets.token_urlsafe(18),tls=False)
    return dict(values,**changes)


class ConfigTests(unittest.TestCase):
    def test_validate(self):
        for item in ({'host':'localhost'},{'host':'http://192.0.2.1'},{'host':'0.0.0.0'},
                     {'host':'999.1.1.1'},{'host':'192.0.2.9:5672'},{'login':' '},{'port':0},
                     {'port':65536},{'port':True},{'vhost':''},{'exchange':'test\nqueue'}):
            with self.subTest(item=item),self.assertRaises(ValidationError):
                ConnectionForm(**params(**item))
        valid=ConnectionForm(**params(host='Broker-1.local',tls=True))
        self.assertEqual(valid.host,'broker-1.local')
        self.assertNotIn('password',valid.public())
        self.assertNotIn(valid.password.get_secret_value(),repr(valid))
        self.assertNotIn(valid.login,valid.source())

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'broker.enc'
            key=Fernet.generate_key()
            store=SettingsStore(path,key)
            self.assertIsNone(store.read())
            target=ConnectionForm(**params())
            store.save(target)
            self.assertEqual(os.stat(path).st_mode & 0o777,0o600)
            self.assertNotIn(target.password.get_secret_value().encode(),path.read_bytes())
            self.assertEqual(SettingsStore(path,key).read(),target)
            with self.assertRaises(RuntimeError):
                SettingsStore(path,Fernet.generate_key()).read()

    def test_source_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            db=Journal(Path(d)/'events.db')
            for n in ('2','9','10'):
                packet=decode(b'{}',received=now_ms())
                packet.update(lane=n,source='first' if n=='2' else 'second')
                db.add(packet)
            data=db.view({'source':'second'})
            self.assertEqual(data['choices']['lane'],['9','10'])
            self.assertEqual(data['total'],2)
            self.assertEqual(len(list(db.export({'source':'first'}))),2)


class ReceiverTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.target=ConnectionForm(**params())
        self.store=Mock()
        self.reader=Receiver(None,self.store,self.target)

    def test_password_bound_to_broker(self):
        for changes in ({'host':'192.0.2.15'},{'port':5671},{'login':'other'},{'tls':True}):
            with self.assertRaises(ConfigError):
                self.reader.complete(ConnectionForm(**params(password='',**changes)))
        form=ConnectionForm(**params(password='',exchange='other'))
        self.assertEqual(self.reader.complete(form).password,self.target.password)

    async def test_probe_does_not_subscribe(self):
        connection=AsyncMock()
        with patch('viewer.broker.open_session',return_value=connection) as opener:
            await self.reader.configure(self.target,save=False)
            opener.assert_awaited_once_with(self.target,False)
        connection.close.assert_awaited_once()
        self.store.save.assert_not_called()

    async def test_failure_leaves_previous_active(self):
        self.reader.state='connected'
        with patch('viewer.broker.open_session',side_effect=TimeoutError):
            with self.assertRaises(ConfigError):
                await self.reader.configure(ConnectionForm(**params(exchange='missing')),save=True)
        self.store.save.assert_not_called()
        self.assertEqual(self.reader.state,'connected')
        self.assertEqual(self.reader.target,self.target)

    async def test_rollback_on_write_error(self):
        connection=AsyncMock()
        self.store.save.side_effect=OSError
        with patch('viewer.broker.open_session',return_value=connection):
            with self.assertRaises(ConfigError):
                await self.reader.configure(ConnectionForm(**params(exchange='other')),save=True)
        connection.close.assert_awaited_once()
        self.assertEqual(self.reader.target,self.target)


if __name__=='__main__':
    unittest.main()
