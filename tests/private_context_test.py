"""Les contextes publics ne doivent jamais inclure les données privées."""
import importlib.util
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('build_contexts',ROOT/'deploy/private/prepare_build.py')
contexts=importlib.util.module_from_spec(spec);spec.loader.exec_module(contexts)


class DockerContextTests(unittest.TestCase):
    def test_all_builds_work_with_unreadable_credentials_outside_context(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/'source';root.mkdir();private=root/'deploy/private'
            sources=set(contexts.PUBLIC)|{'deploy/private/Caddyfile','deploy/private/vision.mjs','deploy/private/vision-runtime/package.json','deploy/private/vision-runtime/package-lock.json'}
            sources|={'deploy/private/ocr/'+name for name in ['app.py','engine.py','schema.json','requirements.txt']}
            sources|={'backend/src/'+name for name in ['worker.mjs','auth.mjs','input.mjs','prompt.mjs','quota.mjs']}
            for relative in sources:
                path=root/relative;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('public-source')
            locked=[]
            for name in ['.env','.vision.env']:
                path=private/name;path.write_text('test-only-secret');path.chmod(0);locked.append(path)
            data=private/'data';data.mkdir();(data/'token').write_text('test-only-private-token');data.chmod(0);locked.append(data)
            try:
                contexts.prepare(root)
                for stage,recipe in [('web','Dockerfile'),('ocr','ocr.Dockerfile'),('vision','vision.Dockerfile')]:
                    with self.subTest(stage=stage):
                        file=private/recipe;file.write_text('FROM scratch\nCOPY . /context/\n')
                        shutil.copy(ROOT/'deploy/private'/(recipe+'.dockerignore'),private/(recipe+'.dockerignore'))
                        expected={p.relative_to(private/'build'/stage).as_posix() for p in (private/'build'/stage).rglob('*') if p.is_file()}
                        output=Path(folder)/('output-'+stage)
                        result=subprocess.run(['docker','build','-f',str(file),'--output','type=local,dest='+str(output),str(private/'build'/stage)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                        self.assertEqual(result.returncode,0,result.stderr.decode())
                        actual={p.relative_to(output/'context').as_posix() for p in (output/'context').rglob('*') if p.is_file()}
                        self.assertEqual(actual,expected)
                        for name in actual:self.assertEqual((output/'context'/name).read_text(),'public-source')
                self.assertEqual(data.stat().st_mode & 0o777,0)
            finally:
                for path in locked:path.chmod(0o700 if path.is_dir() else 0o600)

    def test_unexpected_files_are_not_read_or_removed(self):
        with tempfile.TemporaryDirectory() as folder:
            destination=Path(folder)/'generated';destination.mkdir()
            private=destination/'private';private.mkdir();private.chmod(0)
            try:
                with self.assertRaises(ValueError):contexts.copy_sources(destination,{'index.html':ROOT/'index.html'})
                self.assertTrue(private.exists())
                self.assertEqual(private.stat().st_mode & 0o777,0)
            finally:private.chmod(0o700)


if __name__=='__main__':unittest.main()
