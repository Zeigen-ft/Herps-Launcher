import unittest
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent/'desktop'))
from herps_launcher import world_picker as picker, core
import test_host401


class Worlds(unittest.TestCase):
    def setUp(self):
        fixture = test_host401.HostTest()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.app = fixture.app
        self.server = fixture.world.resolve()
        self.a = self.app.game/'saves'/'Survival'
        self.b = self.app.support/'External'/'Survival'
        for path, data in [(self.a,b'one'),(self.b,b'two')]:
            core.atomic(path/'level.dat', data)

    def test_switch_and_resume(self):
        original = self.app.config['performance_server'].copy()
        self.assertIn(self.server,list(picker.choices(self.app)))
        self.assertIn(self.a,list(picker.choices(self.app)))
        first, second = [picker.target(self.app,p) for p in (self.a,self.b)]
        self.assertNotEqual(first[1],second[1])
        with patch.object(core.platform,'system',return_value='Windows'), \
             patch.object(core,'tailscale',return_value={'connected':True,'ips':['100.80.1.2']}), \
             patch.object(core.socket,'socket'), patch.object(core.subprocess,'Popen') as popen, \
             patch.object(core.perf_server,'supports_private_bind',return_value=True), \
             patch('herps_launcher.preview_runtime.launch_runtime',return_value=(Path('engine'),Path('models'))):
            for path, option, data in [(self.a,first,b'one'),(self.b,second,b'two'),(self.a,first,b'progress')]:
                picker.launch(self.app,path,25565,option,True)
                self.assertEqual(popen.call_args.kwargs['cwd'],option[1].parent)
                self.assertEqual((option[1]/'level.dat').read_bytes(),data)
                (option[1]/'level.dat').write_bytes(b'progress')
            popen.return_value.poll.return_value=None
            with self.assertRaisesRegex(ValueError,'stop'):
                picker.launch(self.app,self.b,25565,second,True)
        self.assertEqual(original,self.app.config['performance_server'])
        self.assertEqual((self.a/'level.dat').read_bytes(),b'one')

    def test_clean_profile_isolation_and_consent(self):
        modded = picker.target(self.app,self.a)
        self.app.config['profile']='default'
        clean=picker.target(self.app,self.a)
        self.assertNotEqual(modded[1],clean[1])
        with self.assertRaisesRegex(ValueError,'EULA'):
            picker.import_save(self.app,self.a,clean[1],False)
        self.assertFalse(clean[1].parent.exists())
        picker.import_save(self.app,self.a,clean[1],True)
        self.assertEqual((clean[1]/'level.dat').read_bytes(),b'one')
        self.assertFalse((clean[1].parent/'horizon-mods').exists())
        self.assertEqual(picker.target(self.app,self.server)[1],self.server)

    def test_cancelled_copy(self):
        dest=picker.target(self.app,self.a)[1]
        with patch.object(picker.shutil,'copytree',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                picker.import_save(self.app,self.a,dest,True)
        self.assertFalse(dest.parent.exists())
