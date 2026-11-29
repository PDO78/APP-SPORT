"""Configure uniquement les identifiants OAuth APP-SPORT, jamais un mot de passe Strava."""
from getpass import getpass
import json
import os
from pathlib import Path
import tempfile


def configure(path,client_id,client_secret):
    if not client_id.isdigit() or len(client_id)>30 or not 16<=len(client_secret)<=256 or any(c in client_secret for c in '\r\n\x00'):
        raise ValueError('Identifiant client ou secret OAuth invalide.')
    if not path.is_file() or path.is_symlink():raise ValueError('Installation privée absente ou fichier .env invalide.')
    current=path.read_text()
    lines=[line for line in current.splitlines() if not line.startswith(('STRAVA_CLIENT_ID=','STRAVA_CLIENT_SECRET='))]
    values={'STRAVA_CLIENT_ID':client_id,'STRAVA_CLIENT_SECRET':client_secret}
    content='\n'.join(lines)+'\n'+''.join(name+'='+json.dumps(value).replace('$','$$')+'\n' for name,value in values.items())
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',dir=path.parent,prefix='.strava-',delete=False) as stream:
            temporary=Path(stream.name);os.chmod(temporary,0o600);stream.write(content)
        os.replace(temporary,path)
    finally:
        if temporary is not None:temporary.unlink(missing_ok=True)


if __name__=='__main__':
    try:
        target=Path(__file__).with_name('.env')
        client_id=input('Client ID de l’application APP-SPORT sur Strava : ').strip()
        secret=getpass('Client Secret OAuth Strava (saisie masquée, pas le mot de passe utilisateur) : ')
        configure(target,client_id,secret)
        print('OAuth Strava configuré dans le fichier privé .env. Recréer le service avec : docker compose up -d --build garmin web')
    except (ValueError,OSError):raise SystemExit('Configuration non enregistrée. Vérifier les identifiants OAuth et le fichier .env privé.') from None
