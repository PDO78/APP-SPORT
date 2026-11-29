"""Configuration interactive privée. Aucun secret affiché ni appel OpenAI."""
from base64 import urlsafe_b64encode
from getpass import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import tempfile


def configuration(username, password, key):
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}', username):
        raise ValueError('Identifiant : lettres sans accents, chiffres, tirets ou underscores.')
    if not 12 <= len(password) <= 256:
        raise ValueError('Choisir une phrase secrète de 12 à 256 caractères.')
    if not key.startswith('sk-') or len(key) < 20 or any(c.isspace() for c in key):
        raise ValueError('Clé API OpenAI invalide.')
    salt = secrets.token_bytes(16)
    b64 = lambda raw: urlsafe_b64encode(raw).decode().rstrip('=')
    users = {'users': [{'id': username, 'salt': b64(salt), 'hash': b64(hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 100000)), 'iterations': 100000, 'version': 1}]}
    return {'OPENAI_API_KEY': key, 'OPENAI_MODEL': 'gpt-4.1', 'AUTH_USERS_JSON': json.dumps(users), 'SESSION_HMAC_KEY': secrets.token_urlsafe(48)}


def save(path, values):
    descriptor, temporary = tempfile.mkstemp(prefix='.vision-tmp-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'w') as stream:
            os.chmod(temporary, 0o600)
            stream.write(''.join(k+'='+json.dumps(v, ensure_ascii=False).replace('$', '$$')+'\n' for k,v in values.items()))
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


if __name__ == '__main__':
    try:
        target = Path(__file__).resolve().parent / '.vision.env'
        print('Configuration OpenAI locale. Rien ne sera envoyé ni affiché.')
        username = input('Identifiant APP-SPORT IA [pdo] : ').strip() or 'pdo'
        password = getpass('Choisir une phrase secrète APP-SPORT IA (12 caractères minimum) : ')
        if getpass('Confirmer cette phrase : ') != password:
            raise ValueError('Les deux phrases ne correspondent pas.')
        key = getpass('Clé API OpenAI (saisie masquée) : ').strip()
        save(target, configuration(username, password, key))
        print('Configuration enregistrée. Les anciennes sessions IA seront invalidées au redémarrage.')
        print('Identifiant IA : '+username+'. Dans le navigateur, utiliser la phrase choisie, jamais la clé OpenAI.')
    except ValueError as error:
        raise SystemExit(str(error)) from None
    except (KeyboardInterrupt, EOFError):
        raise SystemExit('Configuration annulée.') from None
