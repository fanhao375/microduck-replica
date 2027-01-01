"""Frozen HD-1910 interfaces shared by 1104 image creation and old-card migration."""
import hashlib
import json


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


REVISION = '9a27b7ae49d1d1fadfaeb8e0a4a783514319d8dc'
SOURCE = 'https://huggingface.co/pollen-robotics/microduck-policies/tree/' + REVISION
META_SHA = 'b00297bdc52244de002261ac58954f687e9e28b97a87a6b94601a9f4de0fa001'
SHA = {
    'sitstand': 'a6f102d9fd655782ba85bfffe18175c34621da719cffcdd673be7982a06fc254',
    'swizzle': '7b581097a9bc4782a695fd7654edb0c565649ad593ae439563ddf4b2b2e8a8c7',
    'crouch': 'a1a084be240469c76ac9d3fa44d4792f16d4b1da60398b3ecd3cfc5e2244d990',
    'standup': 'ce894d30b3343036d499bfac1102bdaa58d59a21c1b58401ecb70fb6a2f63e0a',
}
ORIGINAL = {
    'sitstand': '1c94934c6421ec72ed48079cea74966868a7a59f7d732e0207d0f7bdaeed3c50',
    'swizzle': '14195135fcaa60cc45c36181d31542e76f07d873261ecae41dca72c0b795fcc8',
    'crouch': '82be20b115d925ab5adfd20c12188364dd841a2c533eba3bfd64fb9212fe4aa4',
    'standup': '2575b5894bcd8e3fdbe005b1a7b90d9491085726df32000c26cf5b92b7a10ebb',
}
BASE = '/opt/robot/feetech-ft5-r5'
DOC = '/usr/share/doc/microduck'
CONFIGS = ['/etc/robot/feetech-ft5/' + f for f in ('robotd.toml', 'robotd.saved.toml')]
OLD = 'models/' + ORIGINAL['sitstand'][:32]
NEW = 'models/' + SHA['sitstand'][:32]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False) + '\n').encode()


def adapt(key, files, entry, onnx):
    """Use only the 1104 HD-1910 runtime interface, never old training/calibration records."""
    contract = json.loads(files['deployment-contract.json'])
    manifest = json.loads(files['manifest.json'])
    policy = entry['policy']
    for obj in (contract, manifest):
        for field in ('training', 'training_snapshot_sha256', 'model_origin', 'export_source_revision',
                      'checkpoint', 'training_snapshot', 'training_source', 'training_adapter_revision',
                      'evaluation_source_revision', 'training_physics', 'configuration_audit', 'command_note',
                      'hardware_calibration', 'training_hardware_calibration', 'action_filter_note',
                      'runtime_only_settings', 'runtime_execution_preset'):
            obj.pop(field, None)
        if 'runtime_compatibility' in obj:
            # control.69 reads this route before it will load a manual recovery model.
            native = obj['runtime_compatibility']['native_runtime']
            obj['runtime_compatibility'] = {'native_runtime': {'route': native['route']},
                                            'requires_passive_roller_hardware': True,
                                            'automatic_deployment': False}
        obj.update(deployment_verified=False, source_revision=REVISION, source_model=policy['file'])
    manifest.update(onnx_sha256=SHA[key], schema_version=2, model_api=1, obs_len=61, action_len=14,
                    robot={'model': 'microduck', 'hw_rev': 1, 'servos': 'hd1910', 'control_hz': 50},
                    description='Pollen Robotics v12 / ' + policy['file'] + ' / HD-1910',
                    action_scale=policy.get('action_scale', 1.0))
    if 'training' in policy:
        manifest['training'] = policy['training']
    contract.update(onnx_metadata=entry['metadata'], note='Pollen Robotics v12 ONNX, 1104 HD-1910 interface')
    if key == 'sitstand':
        for k in ('name', 'kind', 'command', 'ramp_s', 'unwind_s'):
            manifest[k] = policy[k]
        manifest.update(entry_pose='standing', task=contract['task'])
        runtime = json.loads(files['deployment-runtime.json'])
        files['deployment-runtime.json'] = encode({'schema': runtime['schema'], 'model_sha256': SHA[key],
                                                    'commands': runtime['commands'], 'source': '1104 HD-1910'})
    elif key == 'swizzle':
        # The original swizzle used 1.0 with no filter. The v12 gait needs 0.8 and 0.5/0.7.
        for obj in (contract, manifest):
            obj['action_filter'].update(enabled=True, head_alpha=0.5, legs_alpha=0.7)
            obj['required_policy_settings'].update(action_scale=0.8, head_lowpass=0.5, legs_lowpass=0.7)
        contract['actions']['joint_pos'].update(scale=0.8, head_alpha=0.5, legs_alpha=0.7)
        contract.update(runtime_action_scale=0.8, action_mapping='q_target = home + 0.8 * raw_policy_output, then per-joint lowpass')
    elif key == 'standup':
        require(contract['runtime_compatibility']['native_runtime']['route'] == 'manual_skill'
                and contract['command_contract'] == {'encoding': 'constant', 'idle': [0, 0, 0],
                                                     'twist': 'zeros', 'head': 'zeros', 'body': 'zeros'},
                'expected manual zero-command recovery')
        files['deployment-profile.toml'] = (b'# HD-1910 manual roller recovery, zero command, 5 s maximum\n'
                                             b'[policy]\nhead_lowpass = 1.0\nlegs_lowpass = 1.0\n')
    files.update({'policy.onnx': onnx, 'manifest.json': encode(manifest), 'deployment-contract.json': encode(contract)})
