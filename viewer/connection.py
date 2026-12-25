import ipaddress
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator


class ConnectionForm(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, hide_input_in_errors=True)
    host: str = Field(min_length=1, max_length=253)
    port: int = Field(ge=1, le=65535)
    login: str = Field(min_length=1, max_length=255)
    password: SecretStr = Field(default_factory=lambda: SecretStr(''), max_length=1024)
    vhost: str = Field(min_length=1, max_length=255)
    exchange: str = Field(min_length=1, max_length=255)
    tls: bool = False

    @field_validator('host','login','vhost','exchange')
    @classmethod
    def clean(cls, value):
        value = value.strip()
        if not value or len(value.encode())>255 or not value.isprintable():
            raise ValueError('Недопустимая длина или управляющие символы.')
        return value

    @field_validator('host')
    @classmethod
    def address(cls, value):
        try:
            ip = ipaddress.ip_address(value)
        except ValueError:
            if re.fullmatch(r'[\d.]+', value) or any(
                not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?', item)
                for item in value.split('.')
            ):
                raise ValueError('Нужен адрес без протокола и порта.') from None
            if value.lower().endswith(('.localhost','.localdomain')) or value.lower()=='localhost':
                raise ValueError('Укажите адрес доступного из контейнера брокера.')
            return value.lower()
        check = getattr(ip, 'ipv4_mapped', None) or ip
        if '%' in value or check.is_loopback or check.is_unspecified or check.is_multicast or check.is_link_local:
            raise ValueError('Укажите сетевой адрес брокера.')
        return str(ip)

    @field_validator('password')
    @classmethod
    def password_text(cls, value):
        password = value.get_secret_value()
        if any(c in password for c in '\x00\r\n'):
            raise ValueError('Пароль содержит управляющие символы.')
        password.encode()
        return value

    def public(self):
        return self.model_dump(exclude={'password'})

    def credentials(self):
        return dict(self.public(), password=self.password.get_secret_value())

    def identity(self):
        return self.host, self.port, self.login, self.tls

    def source(self):
        scheme = 'amqps' if self.tls else 'amqp'
        host = f'[{self.host}]' if ':' in self.host else self.host
        return f'{scheme}://{host}:{self.port}/{quote(self.vhost,safe="")}/{quote(self.exchange,safe="")}'


class SettingsStore:
    def __init__(self, path, key):
        self.path = Path(path)
        self.cipher = Fernet(key)

    def read(self):
        if not self.path.exists():
            return None
        try:
            doc = self.cipher.decrypt(self.path.read_bytes())
            target = ConnectionForm.model_validate_json(doc)
            if not target.password.get_secret_value():
                raise ValueError
            return target
        except (InvalidToken, ValueError):
            raise RuntimeError('Не удалось открыть настройки RabbitMQ. Восстановите ключ VIEWER_KEY из .env.') from None

    def save(self, target):
        data = self.cipher.encrypt(json.dumps(target.credentials(),ensure_ascii=False).encode())
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.path.parent,delete=False) as file:
                temp = Path(file.name)
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp,self.path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
