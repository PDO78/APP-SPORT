"""Installation sur le serveur privé. Aucun secret n'est écrit sur stdout.

Lit uniquement les variables nécessaires du conteneur existant. Ne l'arrête
pas, ne le modifie pas et n'appelle pas Garmin. N'utilise pas de shell pour les secrets.
"""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys


def run(*args, capture=False):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE if capture else None,
                          stderr=subprocess.PIPE if capture else None, text=True).stdout


def validate_host(host):
    address = ipaddress.IPv4Address(host)
    if not any(address in network for network in map(ipaddress.IPv4Network, ['10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'])):
        raise ValueError('Utiliser une adresse IPv4 privée RFC1918.')
    return str(address)


def dotenv(values):
    # JSON protège les guillemets, retours à la ligne et antislashs ; $$
    # empêche Compose d'interpoler les dollars des identifiants.
    return ''.join(k + '=' + json.dumps(v, ensure_ascii=False).replace('$', '$$') + '\n' for k, v in values.items())



def prepare(folder, host, source):
    envfile = folder / '.env'
    if envfile.exists():
        raise ValueError('Installation déjà préparée. Utiliser docker compose up -d ; aucun secret ni jeton existant n’a été remplacé.')
    metadata = json.loads(run('docker', 'inspect', source, capture=True))[0]
    env = dict(item.split('=', 1) for item in metadata['Config']['Env'] if '=' in item)
    values = {'APP_SPORT_LAN_HOST': validate_host(host), 'APP_SPORT_API_KEY': secrets.token_urlsafe(32)}
    for name in ['GARMIN_EMAIL', 'GARMIN_PASSWORD']:
        if not env.get(name):
            raise ValueError('Configuration Garmin manquante dans le conteneur source : ' + name)
        values[name] = env[name]
    tokenpath = env.get('GARMINTOKENS', '/data/tokens')
    if not tokenpath.startswith('/') or ':' in tokenpath or '\n' in tokenpath:
        raise ValueError('Le dossier de jetons source doit être un chemin absolu dans le conteneur.')
    data = folder / 'data'
    if data.exists():
        raise ValueError('Un dossier data existe déjà : aucune copie ni modification automatique.')
    data.mkdir(mode=0o700)
    (data / 'tokens').mkdir(mode=0o700)
    run('docker', 'cp', source + ':' + tokenpath + '/.', str(data / 'tokens'))
    # Ne pas suivre de lien provenant de la copie lors du changement de droits.
    if any(p.is_symlink() for p in data.rglob('*')):
        raise ValueError('Lien symbolique inattendu dans les jetons copiés. Installation arrêtée.')
    with envfile.open('x', encoding='utf-8') as stream:
        os.chmod(envfile, 0o600)
        stream.write(dotenv(values))


def main():
    from prepare_build import prepare as prepare_build
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='192.168.1.110')
    parser.add_argument('--source-container', default='rowing-fit-merge')
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent
    prepare(folder, args.host, args.source_container)
    prepare_build(folder.parents[1])
    os.chdir(folder)
    run('docker', 'compose', 'config', '-q')
    run('docker', 'compose', 'build')
    # Uniquement le nouveau dossier dédié. Aucun chemin d'origine n'est monté.
    fix = "import os; from pathlib import Path; p=Path('/new-data'); os.chown(p,10001,10001); os.chmod(p,0o700); [(os.chown(x,10001,10001),os.chmod(x,0o700 if x.is_dir() else 0o600)) for x in p.rglob('*')]"
    run('docker', 'compose', 'run', '--rm', '--no-deps', '--user', '0', '--cap-add', 'CHOWN', '--cap-add', 'FOWNER', '--cap-add', 'DAC_OVERRIDE', '--volume', str(folder / 'data') + ':/new-data', '--entrypoint', 'python', 'garmin', '-c', fix)
    run('docker', 'compose', 'up', '-d')
    print('Passerelle privée démarrée : https://' + args.host + ':8443')
    print('Le certificat de confiance doit maintenant être installé sur vos appareils. Voir deploy/private/README.md.')
    print('La clé privée APP-SPORT reste dans deploy/private/.env ; ne pas transmettre ce fichier dans le chat.')


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        # Ni stderr Docker inspect, ni configuration complète, ni exception avec secrets.
        if isinstance(error, ValueError):
            print(str(error), file=sys.stderr)
        else:
            print('Installation arrêtée. Aucun service existant n’a été modifié. Vérifier la dernière étape Docker affichée ; ne pas partager de fichier .env.', file=sys.stderr)
        sys.exit(1)
