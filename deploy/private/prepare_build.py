"""Prépare des contextes Docker publics, séparés des données et des secrets."""
from pathlib import Path
import shutil

PUBLIC=['index.html','app.js','ocr.js','tcx.js','duration.js','fit.js','session.js','video.js','camera-recorder.js','video-scenes.js','regions.js','image-processing.js','lcd.js','vision-client.js','vision-contract.js','vision-results.js','vision-diagnostics.js','vision-config.js','garmin-client.js','accounts-client.js','garmin-config.js']


def copy_sources(destination,sources):
    if destination.is_symlink():raise ValueError('Le dossier de construction ne doit pas être un lien symbolique.')
    expected={relative for relative in sources}
    directories={parent.as_posix() for name in expected for parent in Path(name).parents if parent.as_posix()!='.'}
    def check(folder):
        for path in folder.iterdir():
            relative=path.relative_to(destination).as_posix()
            if path.is_symlink():raise ValueError('Lien inattendu dans le contexte généré.')
            if path.is_dir() and relative in directories:check(path)
            elif not path.is_file() or relative not in expected:
                raise ValueError('Fichier ou dossier inattendu dans le contexte généré : aucune suppression effectuée.')
    if destination.exists():check(destination)
    destination.mkdir(parents=True,exist_ok=True)
    for relative,source in sources.items():
        if source.is_symlink() or not source.is_file():raise ValueError('Source de construction absente ou non régulière : '+source.name)
        target=destination/relative;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,target);target.chmod(0o644)


def prepare(root):
    private=root/'deploy/private';build=private/'build'
    if build.is_symlink():raise ValueError('Le dossier build ne doit pas être un lien symbolique.')
    copy_sources(build/'web',{**{name:root/name for name in PUBLIC},'Caddyfile':private/'Caddyfile'})
    copy_sources(build/'ocr',{name:private/'ocr'/name for name in ['app.py','engine.py','schema.json','requirements.txt']})
    worker={name:private/'vision-runtime'/name for name in ['package.json','package-lock.json']}
    worker.update({'vision.mjs':private/'vision.mjs','vision-contract.js':root/'vision-contract.js'})
    worker.update({'backend/src/'+name:root/'backend/src'/name for name in ['worker.mjs','auth.mjs','input.mjs','prompt.mjs','quota.mjs']})
    copy_sources(build/'vision',worker)


if __name__=='__main__':
    prepare(Path(__file__).resolve().parents[2])
    print('Contextes Docker préparés : code public uniquement, aucun jeton ni fichier .env copié.')
