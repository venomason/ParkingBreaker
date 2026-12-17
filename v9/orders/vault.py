import hashlib
import hmac
import json
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings

from .models import Artifact
from .policy import digest


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def fingerprint(value):
    return hmac.new(settings.SECRET_DATA_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


def cipher():
    return AESGCM(hashlib.sha256(b"order-data-v1:" + settings.SECRET_DATA_KEY.encode()).digest())


def seal(data, context):
    nonce = secrets.token_bytes(12)
    return nonce + cipher().encrypt(nonce, data, str(context).encode())


def unseal(data, context):
    b = bytes(data)
    return cipher().decrypt(b[:12], b[12:], str(context).encode())


def read(order):
    return json.loads(unseal(order.data, order.id)) if order.data else {}


def write(order, data):
    order.data = seal(canonical(data), order.id)


def store(order, role, raw, mime, pos=0):
    item = Artifact(order=order, role=role, mime=mime, position=pos, digest=digest(raw))
    item.content = seal(raw, f"{order.id}/{item.id}/{role}")
    item.save(force_insert=True)
    return item


def contents(item):
    raw = unseal(item.content, f"{item.order_id}/{item.id}/{item.role}")
    if digest(raw) != item.digest:
        raise ValueError("Changed file")
    return raw
