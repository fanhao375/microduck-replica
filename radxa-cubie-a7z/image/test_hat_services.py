import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import prepare_audio

spec = importlib.util.spec_from_file_location('pad_status', prepare_audio.SOURCE.parent/'control/pad_status.py')
pad = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pad)


class HatServices(unittest.TestCase):
    def test_unknown_and_connected_inputs_are_not_reported_as_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); adapter={'a':{'org.bluez.Adapter1':{}}}
            self.assertEqual(pad.collect(adapter,root),[])
            with self.assertRaises(RuntimeError): pad.collect({},root)
            bt=dict(adapter,b={'org.bluez.Device1':{'Name':'Gamepad','Connected':True}})
            self.assertTrue(pad.collect(bt,root)[0]['connected'])
            d=root/'event0/device'; (d/'capabilities').mkdir(parents=True)
            (d/'name').write_text('USB controller')
            (d/'capabilities/key').write_text('10000 0 0 0 0')
            self.assertTrue(pad.collect(adapter,root)[0]['connected'])
            (d/'capabilities/key').write_text('broken')
            with self.assertRaises(ValueError): pad.collect(adapter,root)

    def test_image_has_boot_services_and_pinned_schema_compatibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch.object(Path,'symlink_to'):
                prepare_audio.stage(root,{})
            for name in ('a7z-hat-mic','duck-echo','a7z-pad-status'):
                self.assertTrue((root/f'etc/systemd/system/{name}.service').is_file())
            echo=(root/'etc/systemd/system/duck-echo.service').read_text(encoding='utf-8')
            self.assertNotIn('1000',echo)
            self.assertIn('ECHO_VOICE_MODE=off',echo)
            self.assertIn('ProtectHome=read-only',echo)
            source=(root/'opt/duck-echo/audio_control.py').read_text(encoding='utf-8')
            self.assertNotIn("'last': last",source)
            compile(source,'audio_control.py','exec')
            self.assertEqual((root/'etc/default/a7z-hat-audio').read_text().strip(), 'A7Z_HAT_PROFILE=auto')
            self.assertIn('EnvironmentFile=-/etc/default/a7z-hat-audio', (root/'etc/systemd/system/a7z-hat-mic.service').read_text())
            self.assertIn('alternate-sample-rate = 48000',(root/'etc/pulse/daemon.conf.d/90-a7z-rate.conf').read_text(encoding='utf-8'))

if __name__=='__main__': unittest.main()
