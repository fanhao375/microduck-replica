"""Offline 1104 only. No network, device, signing key or mount needed."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import build


class FactoryPolicies(unittest.TestCase):
    def test_four_verified_weights_and_no_ground_pick_or_spin(self):
        self.assertTrue(hasattr(build, 'factory_policies'), 'model preload is missing')
        policies = build.factory_policies
        files = policies.weights()
        self.assertEqual(set(files), {'sitstand', 'swizzle', 'crouch', 'standup'})
        for name, raw in files.items():
            self.assertEqual(hashlib.sha256(raw).hexdigest(), policies.SHA[name])

    def test_manual_recovery_is_not_converted_into_an_automatic_policy(self):
        policies = build.factory_policies
        contract = {'command_contract': {'encoding': 'constant', 'idle': [0, 0, 0],
                                          'twist': 'zeros', 'head': 'zeros', 'body': 'zeros'},
                    'runtime_compatibility': {'native_runtime': {'route': 'manual_skill'}}}
        files = {'manifest.json': b'{}', 'deployment-contract.json': json.dumps(contract).encode()}
        policies.adapt('standup', files, policies.metadata()['standup'], policies.weights()['standup'])
        result = json.loads(files['deployment-contract.json'])
        self.assertEqual(result['command_contract'], contract['command_contract'])
        self.assertEqual(result.get('runtime_compatibility', {}).get('native_runtime', {}).get('route'),
                         'manual_skill')

    def test_modified_card_is_never_a_build_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            config = root / 'etc/robot/feetech-ft5/robotd.toml'
            config.parent.mkdir(parents=True)
            config.write_bytes(b'custom')
            self.assertTrue(hasattr(build, 'factory_policies'))
            with self.assertRaises(ValueError):
                build.factory_policies.install(root)
            self.assertEqual(config.read_bytes(), b'custom')
