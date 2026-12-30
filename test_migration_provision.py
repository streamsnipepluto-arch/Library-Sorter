import base64
from hashlib import sha256
import json
from pathlib import Path
from threading import Event
import unittest
from unittest.mock import patch
import zipfile

from duplicates import Cancelled
import migration_provision as engine
import test_migration_environment as fixtures


def wheel(folder,dependency=''):
    path = folder/'demo_tool-1.2.3-py3-none-any.whl'
    info = 'demo_tool-1.2.3.dist-info/'
    files = {'demo_tool.py':b'raise RuntimeError("do not import")\n',
             info+'WHEEL':b'Wheel-Version: 1.0\nGenerator: fixture\nRoot-Is-Purelib: true\nTag: py3-none-any\n',
             info+'METADATA':('Metadata-Version: 2.1\nName: demo-tool\nVersion: 1.2.3\n'+dependency+'\n').encode()}
    with zipfile.ZipFile(path,'w') as out:
        record = ''
        for name,data in files.items():
            out.writestr(name,data)
            digest = base64.urlsafe_b64encode(sha256(data).digest()).decode().rstrip('=')
            record += f'{name},sha256={digest},{len(data)}\n'
        out.writestr(info+'RECORD',record+info+'RECORD,,\n')
    return path


class Provision(unittest.TestCase):
    build = fixtures.Environment.build
    project = fixtures.Environment.project
    validate = fixtures.Environment.validate

    def setUp(self):
        fixtures.Environment.setUp(self)
        report = self.project({'requirements.txt':'demo-tool==1.2.3\n'})
        self.plan = engine.setup.build(report)
        self.folder = self.workspace/'wheels'
        self.folder.mkdir()
        self.file = wheel(self.folder)
        self.req = engine.request(self.plan,'requirements.txt',self.workspace)
        self.preview = engine.preview(self.req,self.folder)

    def test_real_install_and_no_overwrite(self):
        exe = engine.install(self.preview,approved=True)
        self.assertTrue(exe.is_file())
        receipt = self.preview.target/'provision.json'
        self.assertEqual(json.loads(receipt.read_bytes())['packages'],{'demo-tool':'1.2.3'})
        with self.assertRaises(FileExistsError):
            engine.install(self.preview,approved=True)
        self.assertTrue(receipt.is_file())
        self.assertFalse(self.validate().issues)

    def test_missing_transitive_removes_new_environment(self):
        wheel(self.folder,'Requires-Dist: missing-xyz==2.0\n')
        plan = engine.preview(self.req,self.folder)
        with self.assertRaises(ValueError):
            engine.install(plan,approved=True)
        self.assertFalse(plan.target.exists())

    def test_reject_unsupported(self):
        for value in ['foo>=1','--index-url https://example.invalid','-r other.txt',
                      'foo @ file:///tmp/a','foo==1\nFoo==2','pip==20','foo==1; os_name=="nt"']:
            with self.assertRaises(ValueError):
                engine.pins(value)

    def test_approval(self):
        with patch.object(engine,'run') as run:
            with self.assertRaises(ValueError):
                engine.install(self.preview)
            with self.assertRaises(ValueError):
                engine.download(self.req)
            run.assert_not_called()

    def test_download_preview_only(self):
        def fake(args,cwd,cancel):
            self.assertIn('--no-deps',args)
            self.assertIn('--only-binary=:all:',args)
            self.assertEqual((Path(cwd)/'pins.txt').read_text(),'demo-tool==1.2.3')
            wheel(Path(cwd)/'wheels')
        with patch.object(engine,'run',fake):
            plan = engine.download(self.req,approved=True)
        self.assertTrue((plan.folder/self.file.name).exists())
        self.assertFalse(plan.target.exists())

    def test_stale_content(self):
        self.file.write_bytes(b'edited')
        with self.assertRaises(ValueError):
            engine.install(self.preview,approved=True)
        (self.root/'requirements.txt').write_text('different==1')
        with self.assertRaises(ValueError):
            engine.download(self.req,approved=True)
        self.assertFalse(self.preview.target.exists())

    def test_cancel_after_creation(self):
        stop = Event()
        def progress(message):
            if message.startswith('Creating'):
                stop.set()
        with self.assertRaises(Cancelled):
            engine.install(self.preview,progress,stop,approved=True)
        self.assertFalse(self.preview.target.exists())

    def test_missing_ambiguous_or_inside_copy(self):
        with self.assertRaises(ValueError):
            engine.request(self.plan,'requirements.txt',self.root)
        other = self.folder/'demo_tool-1.2.3-py2-none-any.whl'
        other.write_bytes(b'')
        with self.assertRaises(ValueError):
            engine.preview(self.req,self.folder)
        other.unlink()
        self.file.unlink()
        with self.assertRaises(ValueError):
            engine.preview(self.req,self.folder)

    def test_proxy_settings_only_reach_download(self):
        with patch.dict(engine.os.environ,{'HTTPS_PROXY':'proxy','PIP_INDEX_URL':'ignored',
                                           'REQUESTS_CA_BUNDLE':'certificates'}), \
                patch.object(engine.subprocess,'Popen') as spawn:
            child = spawn.return_value.__enter__.return_value
            child.wait.return_value = 0
            for action in ('download','install'):
                engine.run(engine.pip(engine.sys.executable)+[action],self.workspace,None)
                env = spawn.call_args.kwargs['env']
                self.assertNotIn('PIP_INDEX_URL',env)
                self.assertEqual('HTTPS_PROXY' in env,action=='download')
                self.assertEqual('REQUESTS_CA_BUNDLE' in env,action=='download')
