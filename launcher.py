import argparse
import base64
import getpass
import hashlib
import ipaddress
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
PROJECT = 'rutoll-messages'
IMAGE = 'rutoll-messages:1.1.0'
DOCKER_ENV = {k:v for k,v in os.environ.items() if k in ('HOME','PATH','USER','XDG_RUNTIME_DIR','LANG','LC_ALL') or k.startswith('DOCKER_')}
BROKER_KEYS = ('RABBITMQ_HOST','RABBITMQ_PORT','RABBITMQ_USER','RABBITMQ_PASSWORD','RABBITMQ_VHOST','RABBITMQ_EXCHANGE')
ADMIN_KEYS = ('RUTOLL_ADMIN_USER','RUTOLL_ADMIN_PASSWORD_HASH')


class Failure(Exception):
    pass


def docker(args, error, timeout=60):
    r = subprocess.run(['docker',*args], cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       text=True, timeout=timeout, env=DOCKER_ENV)
    if r.returncode:
        reason = r.stderr.lower()
        if 'port is already allocated' in reason or 'address already in use' in reason:
            raise Failure('Порт занят. Выберите другой, например sudo bash start.sh --port 8597.')
        if 'no space left' in reason:
            raise Failure('Недостаточно места на диске Docker.')
        raise Failure(error)
    return r.stdout.strip()


def compose(root, file, env_file):
    return ['compose','--project-directory',str(root),'--env-file',str(env_file),'-f',str(root/file)]


def normalized(values):
    if values.get('RUTOLL_ADMIN_PASSWORD_HASH','').startswith('pbkdf2_sha256$$'):
        return {k:v.replace('$$','$') for k,v in values.items()}
    return values


def check_port(value):
    if not str(value).isdigit() or not 1 <= int(value) <= 65535:
        raise Failure('Укажите TCP-порт от 1 до 65535.')
    return int(value)


def automatic(root):
    root=root.resolve()
    if not all((root/name).is_file() for name in ('.env','docker-compose.yml')):
        raise Failure(f'В {root} нужны .env и docker-compose.yml. Проверьте --root или запустите без этого параметра.')
    cmd=compose(root,'docker-compose.yml',root/'.env')
    model=json.loads(docker([*cmd,'config','--format','json'],'Не удалось прочитать конфигурацию мониторинга. Проверьте .env и docker-compose.yml.'))
    services=model['services']
    webhook=services['rutoll-incident-webhook']['environment']
    manager=services['rutoll-manager']
    cfg={k:webhook[k] for k in BROKER_KEYS}
    cfg.update({k:manager['environment'][k] for k in ADMIN_KEYS})
    network=model['networks']['monitoring']['name']
    docker(['network','inspect',network],f'Нет сети {network}. Сначала запустите основной мониторинг.')
    bind=next((p.get('host_ip') for p in manager.get('ports',[]) if str(p['target'])=='8090'),None)
    public=urlsplit(manager['environment'].get('RUTOLL_PUBLIC_URL','')).hostname
    return normalized(cfg), network, bind or '0.0.0.0', public


def prompt(label, default=''):
    return input(label+(' ['+default+']' if default else '')+' > ').strip() or default


def manual():
    host=prompt('IP или DNS RabbitMQ, доступный из контейнера')
    if not host or host.lower() in ('localhost','::1','127.0.0.1') or '/' in host:
        raise Failure('Укажите сетевой адрес брокера. Для локального мониторинга используйте --root.')
    cfg=dict(RABBITMQ_HOST=host,RABBITMQ_PORT=prompt('Порт AMQP','5672'),
             RABBITMQ_VHOST=prompt('Виртуальный хост','vh_main'),
             RABBITMQ_EXCHANGE=prompt('Exchange','d5-alerts-exchange'),
             RABBITMQ_USER=prompt('Логин RabbitMQ','monitoring'),
             RABBITMQ_PASSWORD=getpass.getpass('Пароль RabbitMQ > '))
    return cfg, PROJECT+'_default','0.0.0.0',None


def administrator():
    print('Создайте учётную запись для входа в веб-журнал. RabbitMQ можно настроить в браузере.')
    cfg=dict(RUTOLL_ADMIN_USER=prompt('Логин веб-журнала','admin'))
    if len(cfg['RUTOLL_ADMIN_USER'])>100:
        raise Failure('Логин должен содержать не более 100 символов.')
    password=getpass.getpass('Новый пароль веб-журнала (от 12 символов) > ')
    if not 12<=len(password)<=1024 or password!=getpass.getpass('Повторите пароль веб-журнала > '):
        raise Failure('Пароли не совпадают или пароль слишком короткий.')
    salt=secrets.token_bytes(16)
    digest=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,600000).hex()
    cfg['RUTOLL_ADMIN_PASSWORD_HASH']='pbkdf2_sha256$600000$'+salt.hex()+'$'+digest
    return cfg


def check_installation(bind,port):
    existing=docker(['ps','-aq','--filter','label=com.docker.compose.project='+PROJECT],
                    'Не удалось получить состояние Docker.').splitlines()
    matching=False
    for ident in existing:
        container=json.loads(docker(['inspect',ident],'Не удалось проверить контейнер журнала.'))[0]
        labels=container['Config']['Labels']
        if labels.get('com.docker.compose.project.working_dir')!=str(HERE) or labels.get('com.docker.compose.service')!='journal':
            raise Failure('Проект rutoll-messages уже используется в другом каталоге. Чужие контейнеры не изменены.')
        for p in container['NetworkSettings'].get('Ports',{}).get('8080/tcp') or []:
            if p.get('HostIp')==bind and int(p['HostPort'])==port:
                matching=True
    if not matching:
        with socket.socket() as sock:
            try:
                sock.bind((bind,port))
            except OSError:
                raise Failure(f'Адрес {bind} или порт {port} недоступен. Например, укажите --port 8597.') from None


def offline_image():
    directory = HERE/'offline'
    files = sorted(directory.glob('part-[0-9][0-9][0-9]'))
    checksum = directory/'image.sha256'
    if not files or not checksum.is_file():
        raise Failure('Загрузите весь каталог offline или используйте --build при наличии интернета.')
    binary = b''.join(p.read_bytes() for p in files)
    if hashlib.sha256(binary).hexdigest()!=checksum.read_text().strip():
        raise Failure('Не совпала контрольная сумма образа в offline. Проверьте целостность архива.')
    return binary


def load_image(binary):
    if binary is None:
        print('Сборка образа из исходного кода…',flush=True)
        docker(['build','--tag',IMAGE,'.'],'Не удалось собрать образ. Проверьте доступ к Docker Hub и PyPI.',timeout=900)
    else:
        print('Загрузка проверенного локального образа…',flush=True)
        result = subprocess.run(['docker','image','load'],input=binary,env=DOCKER_ENV,
                                stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=600)
        if result.returncode:
            raise Failure('Docker не смог загрузить локальный образ. Проверьте место на диске.')
    docker(['image','inspect',IMAGE],'В архиве отсутствует образ '+IMAGE)


def existing():
    path=HERE/'.env'
    if not path.exists():
        return {},None,None,None
    if path.is_symlink() or not path.is_file() or 'VIEW_NETWORK=' not in path.read_text():
        raise Failure('В каталоге уже есть другой файл .env. Используйте отдельный каталог.')
    model=json.loads(docker([*compose(HERE,'compose.yaml',path),'config','--format','json'],
                            'Проверьте локальный .env. В нём хранится ключ шифрования настроек.'))
    service=model['services']['journal']
    config=normalized(service['environment'])
    return config,model['networks']['default'],service['ports'][0].get('host_ip','0.0.0.0'),int(service['ports'][0]['published'])


def write_env(config, secret):
    path=HERE/'.env'
    if path.is_symlink() or (path.exists() and (not path.is_file() or 'VIEW_NETWORK=' not in path.read_text())):
        raise Failure('В каталоге журнала уже есть посторонний .env. Используйте отдельный каталог.')
    tmp=None
    try:
        with tempfile.NamedTemporaryFile('w',dir=HERE,encoding='utf-8',delete=False) as f:
            tmp=Path(f.name)
            for k,v in config.items():
                if not v and k in BROKER_KEYS:
                    continue
                if not v or any(s in v for s in ('\x00','\r','\n')):
                    raise Failure(f'Проверьте значение {k}.')
                f.write(k+"='"+v.replace("'","\\'")+"'\n")
        model=json.loads(docker([*compose(HERE,'compose.yaml',tmp),'config','--format','json'],
                                'Не удалось проверить конфигурацию журнала. Нужен Docker Compose 2.29 или новее.'))
        if normalized(model['services']['journal']['environment'])!=secret:
            raise Failure('Docker Compose изменил параметры при чтении. Проверьте специальные символы в настройках.')
        os.replace(tmp,path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def main():
    parser=argparse.ArgumentParser(description='Веб-журнал сообщений RUTOLL')
    source=parser.add_mutually_exclusive_group()
    source.add_argument('--root',type=Path,help='каталог действующего мониторинга')
    source.add_argument('--manual',action='store_true',help='ввести параметры отдельного RabbitMQ')
    parser.add_argument('--build',action='store_true',help='собрать образ из исходников через интернет')
    parser.add_argument('--port',type=int,help='порт журнала (8596)')
    parser.add_argument('--bind',help='IPv4-адрес веб-журнала на этом сервере')
    parser.add_argument('--check',action='store_true',help='только проверить окружение без изменений')
    args=parser.parse_args()
    platform=docker(['version','--format','{{.Server.Os}}/{{.Server.Arch}}'],'Нет доступа к Docker. Запустите Docker и повторите с sudo.')
    if platform!='linux/amd64' and not args.build:
        raise Failure('Готовый образ рассчитан на Linux x86_64. Для другой архитектуры используйте --build.')
    docker(['compose','version'],'Требуется Docker Compose 2.29 или новее.')
    old,previous_network,previous_bind,previous_port=existing()
    public=None
    cfg={k:'' for k in BROKER_KEYS}
    if args.root:
        imported,network,default_bind,public=automatic(args.root)
        cfg.update(imported)
        external=True
    elif args.manual:
        imported,network,default_bind,public=manual()
        cfg.update(imported)
        external=False
    elif old:
        network=previous_network['name']
        external=bool(previous_network.get('external'))
        default_bind=previous_bind
        cfg.update(old)
    else:
        network,default_bind,external=PROJECT+'_default','0.0.0.0',False
    port=check_port(args.port if args.port is not None else previous_port or 8596)
    bind=str(ipaddress.IPv4Address(args.bind or default_bind))
    if cfg.get('RABBITMQ_HOST'):
        check_port(cfg['RABBITMQ_PORT'])
        if not all(cfg.get(k) for k in BROKER_KEYS):
            raise Failure('Указаны не все параметры RabbitMQ.')
    if not re.fullmatch('[a-zA-Z0-9_.-]+',network):
        raise Failure('Неподдерживаемое имя сети Docker.')
    check_installation(bind,port)
    binary=None if args.build else offline_image()
    print(f'Сеть {network}, веб-интерфейс {bind}:{port}.',flush=True)
    if args.check:
        print('Проверки пройдены. Параметры RabbitMQ можно задать в веб-интерфейсе.')
        return
    if 'RUTOLL_ADMIN_USER' not in cfg:
        cfg.update({k:old[k] for k in ADMIN_KEYS} if old else administrator())
    if not re.fullmatch(r'pbkdf2_sha256\$600000\$[a-f0-9]{32}\$[a-f0-9]{64}',cfg['RUTOLL_ADMIN_PASSWORD_HASH']):
        raise Failure('Проверьте формат RUTOLL_ADMIN_PASSWORD_HASH.')
    key=old.get('VIEWER_KEY') or base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
    cfg['VIEWER_KEY']=key
    config=dict(cfg,VIEW_BIND=bind,VIEW_PORT=str(port),VIEW_NETWORK=network,VIEW_EXTERNAL=str(external).lower())
    load_image(binary)
    write_env(config,cfg)
    cmd=compose(HERE,'compose.yaml',HERE/'.env')
    print('Запуск веб-журнала…',flush=True)
    docker([*cmd,'up','-d','--pull','never','--no-build','--wait','--wait-timeout','70'],
           'Контейнер не запущен или не готов. Проверьте sudo docker compose logs --tail 40 journal.',timeout=130)
    host=bind if bind!='0.0.0.0' else (public if public and public not in ('127.0.0.1','localhost','0.0.0.0') else '<IP-сервера>')
    print(f'Откройте http://{host}:{port}/  Логин {cfg["RUTOLL_ADMIN_USER"]}.')
    for _ in range(3):
        value=docker([*cmd,'exec','-T','journal','python3','-c',
                      "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/healthz',timeout=3).read().decode())"],
                     'Откройте веб-журнал и проверьте состояние RabbitMQ.')
        state=json.loads(value).get('reader')
        if state=='unconfigured':
            print('Войдите в журнал и укажите параметры RabbitMQ на странице подключения.')
            return
        if state=='connected':
            print('RabbitMQ подключён. Журнал принимает новые сообщения.')
            return
        time.sleep(1)
    print('Веб-журнал работает. Подключение к RabbitMQ пока не установлено. Проверьте статус в правом верхнем углу.')
    print('Параметры можно исправить на странице «Настройки».')


if __name__=='__main__':
    try:
        os.umask(0o077)
        main()
    except Failure as exc:
        sys.exit('Остановлено. '+str(exc))
    except (ValueError, KeyError, TypeError, IndexError):
        sys.exit('Проверьте параметры мониторинга, профиля Docker и IPv4-адрес.')
    except (OSError, subprocess.SubprocessError, EOFError) as exc:
        sys.exit('Ошибка доступа к файлам или Docker ('+type(exc).__name__+'). Проверьте права, свободное место и наличие Docker.')
    except KeyboardInterrupt:
        sys.exit('Отменено.')
