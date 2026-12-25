import asyncio
import logging
import ssl
from contextlib import suppress
from dataclasses import dataclass

import aio_pika
from .events import decode
from .store import now_ms

for name in ('aio_pika','aiormq','pamqp'):
    logging.getLogger(name).setLevel(logging.CRITICAL)


class ConfigError(Exception):
    pass


def explain(exc):
    name = type(exc).__name__
    if 'AccessRefused' in name or 'Auth' in name or 'NotAllowed' in name:
        return 'Проверьте логин, пароль, vhost и права на exchange и временные очереди.'
    if 'NotFound' in name:
        return 'Exchange не найден. Проверьте vhost и имя exchange.'
    if type(exc).__module__=='sqlite3':
        return 'Ошибка локального журнала. Проверьте место на диске и права на том.'
    if isinstance(exc, ssl.SSLError):
        return 'Ошибка TLS. Проверьте сертификат, адрес и порт AMQPS.'
    if isinstance(exc, TimeoutError):
        return 'Истекло время ожидания. Проверьте доступность AMQP и режим TLS.'
    return 'Нет связи с RabbitMQ. Проверьте адрес, порт AMQP, режим TLS и доступность брокера.'


@dataclass
class Session:
    connection: object
    queue: object = None

    async def close(self):
        with suppress(Exception):
            await asyncio.wait_for(self.connection.close(),timeout=5)


async def open_session(target, subscribe):
    connection = await aio_pika.connect(
        host=target.host, port=target.port, login=target.login,
        password=target.password.get_secret_value(), virtualhost=target.vhost,
        ssl=target.tls, ssl_context=ssl.create_default_context() if target.tls else None,
        heartbeat=25, timeout=8, client_properties={'connection_name':'rutoll-messages'})
    session = Session(connection)
    try:
        channel = await connection.channel(publisher_confirms=False)
        await channel.get_exchange(target.exchange,ensure=True)
        if subscribe:
            await channel.set_qos(prefetch_count=16)
            session.queue = await channel.declare_queue('',exclusive=True,durable=False,auto_delete=True,
                arguments={'x-message-ttl':120000,'x-max-length':2000,'x-max-length-bytes':16777216},timeout=8)
            await session.queue.bind(target.exchange,routing_key='#',timeout=8)
        return session
    except BaseException:
        await session.close()
        raise


class Receiver:
    def __init__(self, journal, settings, target):
        self.journal = journal
        self.settings = settings
        self.target = target
        self.state = 'connecting' if target else 'unconfigured'
        self.hint = ''
        self.queue = ''
        self.since = self.total = self.last = self.attempt = 0
        self.worker = None
        self.session = None
        self.lock = asyncio.Lock()

    @property
    def source(self):
        return self.target.source() if self.target else ''

    def status(self):
        config = self.target.public() if self.target else dict(host='',port=5672,login='',tls=False,
                                                            vhost='vh_main',exchange='d5-alerts-exchange')
        return dict(config, state=self.state, configured=bool(self.target), source=self.source,
                    hint=self.hint,queue=self.queue,since=self.since,received=self.total,
                    last=self.last,retry=self.attempt,binding='#')

    def complete(self, target):
        if target.password.get_secret_value():
            return target
        if not self.target or self.target.identity()!=target.identity():
            raise ConfigError('Введите пароль RabbitMQ для этого адреса, порта, логина и режима TLS.')
        return target.model_copy(update={'password':self.target.password})

    async def configure(self, target, save):
        if self.lock.locked():
            raise ConfigError('Дождитесь завершения предыдущей проверки.')
        async with self.lock:
            target = self.complete(target)
            same = target == self.target and self.state=='connected'
            try:
                session = await asyncio.wait_for(open_session(target, save and not same),timeout=14)
            except Exception as exc:
                raise ConfigError(explain(exc)) from None
            try:
                if not save:
                    return
                try:
                    self.settings.save(target)
                except OSError:
                    raise ConfigError('Не удалось сохранить настройки. Проверьте доступ к тому журнала.') from None
                if same:
                    return
                await self._stop()
                if not self.target or self.source!=target.source():
                    self.last = self.total = 0
                self.target = target
                self._start(session)
                session = None
            finally:
                if session:
                    await session.close()

    def _start(self, session=None):
        self.state = 'connecting'
        self.attempt = 0
        self.hint = ''
        self.session = session
        self.worker = asyncio.create_task(self.run(self.target))

    async def _stop(self):
        if self.worker:
            self.worker.cancel()
            with suppress(asyncio.CancelledError):
                await self.worker
        if self.session:
            await self.session.close()
        self.session = self.worker = None
        self.queue = ''
        self.since = self.attempt = 0
        self.state = 'stopped' if self.target else 'unconfigured'
        self.hint = 'Приём остановлен для всех пользователей.' if self.target else ''

    async def toggle(self, enabled):
        async with self.lock:
            if not enabled:
                await self._stop()
            elif self.target and (not self.worker or self.worker.done()):
                self._start()

    async def run(self, target):
        delay = 2
        while True:
            self.state = 'connecting'
            try:
                try:
                    if not self.session:
                        self.session = await asyncio.wait_for(open_session(target,True),timeout=15)
                    queue = self.session.queue
                    async with queue.iterator() as stream:
                        self.state = 'connected'
                        self.hint = ''
                        self.attempt = 0
                        self.since = now_ms()
                        self.queue = queue.name
                        delay = 2
                        async for message in stream:
                            doc = decode(message.body,routing_key=message.routing_key,message_id=message.message_id,
                                         headers=message.headers,received=now_ms())
                            doc['source'] = target.source()
                            await asyncio.to_thread(self.journal.add,doc)
                            await message.ack()
                            self.total += 1
                            self.last = doc['received']
                finally:
                    self.queue = ''
                    self.since = 0
                    if self.session:
                        await self.session.close()
                        self.session = None
                raise ConnectionError
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.hint = explain(exc)
                self.state = 'retry'
                self.attempt = now_ms()+delay*1000
                print(f'RabbitMQ / {type(exc).__name__}. {self.hint} Следующая попытка через {delay} с.',flush=True)
                await asyncio.sleep(delay)
                delay = min(delay*2,30)
