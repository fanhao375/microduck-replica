from pathlib import Path
import tempfile
import unittest

import build_image
import media_inputs


class MediaInputsTests(unittest.TestCase):
    def test_legacy_sync_and_repeat_stage_same_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            old = [{'path': '/' + media_inputs.ECHO_INSTALL, 'kind': 'file',
                    'sha256': media_inputs.PREVIEW6_ECHO_SHA}]
            first = media_inputs.synced_entries(build_image, old, work, 'kissqy')
            second = media_inputs.synced_entries(build_image, first, work / 'repeat', 'kissqy')
            for values in (first, second):
                files = {v['path']: v for v in values if v['kind'] == 'file'}
                for name, digest in media_inputs.TOOLS.items():
                    self.assertEqual(files['/usr/bin/' + name]['sha256'], digest)
                    self.assertEqual(files['/usr/bin/' + name]['mode'], 0o755)
                self.assertEqual(files['/etc/default/a7z-hat-audio']['source'].read_text(),
                                 'A7Z_HAT_PROFILE=kissqy\n')

    def test_unknown_program_in_overlay_requires_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = [{'path': '/' + media_inputs.ECHO_INSTALL, 'kind': 'file', 'sha256': 'changed'}]
            with self.assertRaisesRegex(ValueError, 'conflicting media overlay'):
                media_inputs.synced_entries(build_image, old, Path(tmp), 'auto')
