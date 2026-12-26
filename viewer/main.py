import asyncio
import hashlib
import hmac
import os
import re
import secrets
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from .broker import ConfigError, Receiver
from .connection import ConnectionForm, SettingsStore
from .store import Journal

STATIC = Path(__file__).parent / 'static'
COOKIE = 'rutoll_messages_sid'
TTL = 28800


def check_password(password, encoded):
    _, count, salt, value = encoded.split('$')
    result = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes.fromhex(salt), int(count)).hex()
    return hmac.compare_digest(result, value)


def settings():
    def need(key):
        if not os.environ.get(key):
            raise RuntimeError(f'Отсутствует параметр {key}.')
        return os.environ[key]
    password_hash = need('RUTOLL_ADMIN_PASSWORD_HASH')
    if not re.fullmatch(r'pbkdf2_sha256\$600000\$[a-f0-9]{32}\$[a-f0-9]{64}',password_hash):
        raise RuntimeError('Неверный формат хеша пароля веб-интерфейса.')
    path = Path(os.environ.get('JOURNAL_PATH','/data/messages.db'))
    store = SettingsStore(path.with_name('rabbitmq.enc'), need('VIEWER_KEY'))
    target = store.read()
    if not target and os.environ.get('RABBITMQ_HOST'):
        try:
            target = ConnectionForm(
                host=need('RABBITMQ_HOST'),port=int(need('RABBITMQ_PORT')),
                login=need('RABBITMQ_USER'),password=need('RABBITMQ_PASSWORD'),
                vhost=need('RABBITMQ_VHOST'),exchange=need('RABBITMQ_EXCHANGE'))
        except ValueError:
            raise RuntimeError('Проверьте параметры RabbitMQ в .env.') from None
    return path, store, target, need('RUTOLL_ADMIN_USER'), password_hash


async def clean(journal):
    while True:
        await asyncio.sleep(600)
        try:
            await asyncio.to_thread(journal.cleanup)
        except Exception as e:
            print('Очистка журнала отложена.', type(e).__name__, flush=True)


@asynccontextmanager
async def lifespan(app):
    path, store, target, user, password = settings()
    state = app.state
    state.user = user
    state.secret = password
    state.sessions = {}
    state.attempts = defaultdict(deque)
    state.limit = asyncio.Semaphore(2)
    state.journal = Journal(path, initial_source=target.source() if target else '')
    state.receiver = Receiver(state.journal, store, target)
    await state.receiver.toggle(True)
    tidier = asyncio.create_task(clean(state.journal))
    try:
        yield
    finally:
        tidier.cancel()
        with suppress(asyncio.CancelledError):
            await tidier
        await state.receiver.toggle(False)


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, error):
    fields = {'host':'адрес сервера','port':'порт AMQP','vhost':'vhost','login':'логин',
              'password':'пароль','exchange':'exchange','tls':'режим TLS'}
    problems = error.errors()
    name = problems[0].get('loc',[-1])[-1] if problems else None
    msg = 'Проверьте поле «'+fields[name]+'».' if name in fields else 'Проверьте параметры запроса.'
    return JSONResponse({'detail':msg},422)


@app.exception_handler(ConfigError)
async def invalid_connection(request, error):
    return JSONResponse({'detail':str(error)},400)


@app.middleware('http')
async def guard(request: Request, call_next):
    if request.method not in ('HEAD','GET'):
        if request.headers.get('x-rutoll-messages') != '1':
            return JSONResponse({'detail':'Недопустимый источник запроса.'},403)
        if not re.fullmatch(r'[0-9]{1,6}',request.headers.get('content-length','')) or int(request.headers['content-length'])>8192:
            return JSONResponse({'detail':'Недопустимый размер запроса.'},413)
    response = await call_next(request)
    response.headers['Content-Security-Policy'] = (
        "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'; "
        "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response


def account(request: Request):
    key = request.cookies.get(COOKIE,'')
    if app.state.sessions.get(key, 0) <= time.monotonic():
        raise HTTPException(401, 'Требуется вход.')
    return app.state.user


class Credentials(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=1024)


@app.post('/api/login')
async def login(request: Request, data: Credentials):
    state = app.state
    now = time.monotonic()
    ip = request.client.host if request.client else 'local'
    for k in list(state.attempts):
        if not state.attempts[k] or state.attempts[k][-1] <= now-60:
            del state.attempts[k]
    if len(state.attempts) >= 1024 and ip not in state.attempts:
        raise HTTPException(429, 'Повторите через минуту.')
    recent = state.attempts[ip]
    while recent and recent[0] <= now-60:
        recent.popleft()
    if len(recent) >= 6 or state.limit.locked():
        raise HTTPException(429, 'Слишком много попыток. Повторите через минуту.')
    recent.append(now)
    async with state.limit:
        valid = await asyncio.to_thread(check_password, data.password, state.secret)
    if not valid or data.username != state.user:
        raise HTTPException(401, 'Неверный логин или пароль.')
    state.attempts.pop(ip,None)
    state.sessions = {key:t for key,t in state.sessions.items() if t>now}
    if len(state.sessions)>=100:
        state.sessions.pop(next(iter(state.sessions)))
    session = secrets.token_urlsafe(32)
    state.sessions[session] = time.monotonic() + TTL
    response = JSONResponse({'user':state.user})
    response.set_cookie(COOKIE,session,httponly=True,max_age=TTL,samesite='strict',
                        secure=os.getenv('VIEWER_HTTPS','false').lower()=='true')
    return response


@app.post('/api/logout')
async def logout(request: Request):
    app.state.sessions.pop(request.cookies.get(COOKIE,''),None)
    response = JSONResponse({'ok':True})
    response.delete_cookie(COOKIE)
    return response


@app.get('/api/status')
async def status(user: str = Depends(account)):
    return dict(user=user, broker=app.state.receiver.status())


@app.post('/api/broker/test')
async def test_broker(data: ConnectionForm, user: str = Depends(account)):
    await app.state.receiver.configure(data,save=False)
    return {'ok':True}


@app.post('/api/broker')
async def save_broker(data: ConnectionForm, user: str = Depends(account)):
    await app.state.receiver.configure(data,save=True)
    return app.state.receiver.status()


class Listen(BaseModel):
    enabled: bool


@app.post('/api/listen')
async def listen(data: Listen, user: str = Depends(account)):
    await app.state.receiver.toggle(data.enabled)
    return app.state.receiver.status()


class Filters(BaseModel):
    model_config = ConfigDict(extra='forbid')
    q: str = Field('',max_length=220)
    cnpl: str = Field('',max_length=80)
    lane: str = Field('',max_length=80)
    equipment: str = Field('',max_length=160)
    kind: Literal['','all','problem','repeat','recovery','unknown'] = 'all'
    stream: Literal['','document','technical','unknown'] = ''
    issues: bool = False
    hours: int = Field(168,ge=1,le=168)
    sort: Literal['received','lane','cnpl','equipment','code'] = 'received'
    direction: Literal['asc','desc'] = 'desc'
    page: int = Field(1,ge=1,le=10000)
    limit: int = Field(25,ge=1,le=100)
    until: int = Field(0,ge=0,le=9999999999999)
    snapshot: int = Field(0,ge=0,le=2**62)


@app.get('/api/messages')
def messages(params: Annotated[Filters, Query()], user: str = Depends(account)):
    status = app.state.receiver.status()
    data = app.state.journal.view(dict(params.model_dump(),source=status['source']))
    data['broker'] = status
    return data


@app.get('/api/active')
def active_messages(lane: str | None = Query(None,max_length=80),
                    cnpl: str | None = Query(None,max_length=80),
                    page: int = Query(1,ge=1,le=10000),user: str = Depends(account)):
    status = app.state.receiver.status()
    data = app.state.journal.active(status['source'],lane,cnpl,page)
    data['broker'] = status
    return data


@app.get('/api/export.csv')
def export(params: Annotated[Filters, Query()], user: str = Depends(account)):
    return StreamingResponse(app.state.journal.export(dict(params.model_dump(),source=app.state.receiver.source)),media_type='text/csv; charset=utf-8',
                             headers={'Content-Disposition':'attachment; filename="rutoll-messages.csv"'})


@app.get('/api/messages/{ident}')
def detail(ident: int, user: str = Depends(account)):
    row = app.state.journal.get(ident) if 0 < ident < 2**63 else None
    if row is None or row.get('source','')!=app.state.receiver.source:
        raise HTTPException(404,'Сообщение уже удалено по сроку хранения.')
    return row


@app.get('/healthz')
async def health():
    return {'status':'ok','reader':app.state.receiver.state}


@app.get('/')
async def index():
    return FileResponse(STATIC / 'index.html')


app.mount('/static', StaticFiles(directory=STATIC),name='static')
