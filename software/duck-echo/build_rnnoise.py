"""Build the optional, pinned RNNoise speech filter using a native C compiler."""
import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request

COMMIT = '904a876dce1f9ab8860c0a5000ed151f9f6eef58'
SOURCE_URL = 'https://codeload.github.com/xiph/rnnoise/tar.gz/' + COMMIT
SOURCE_SHA256 = '975488a6b6ed404b176f9e7a72b418470e50b1e7596f875eb7799f5b785e3ebf'
MODEL_URL = 'https://media.xiph.org/rnnoise/models/rnnoise_data-0b50c45.tar.gz'
MODEL_SHA256 = '4ac81c5c0884ec4bd5907026aaae16209b7b76cd9d7f71af582094a2f98f4b43'
DEFAULT_OUTPUT = '/opt/microduck/resources/denoise/rnnoise-0.2'
SOURCES = ('denoise', 'rnn', 'pitch', 'kiss_fft', 'celt_lpc', 'nnet',
           'nnet_default', 'parse_lpcnet_weights', 'rnnoise_data', 'rnnoise_tables')


def verified_source(path, expected=SOURCE_SHA256):
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError('RNNoise source/model SHA256 mismatch')
    return data


def fetch(path, url, expected, existing=None):
    if existing:
        path.write_bytes(verified_source(existing, expected))
    else:
        with urllib.request.urlopen(url, timeout=30) as response:
            path.write_bytes(response.read(32 * 1024 * 1024))
        verified_source(path, expected)


def build(output, source=None, model=None):
    output = Path(output)
    if output.exists():
        raise FileExistsError('RNNoise output already exists: ' + str(output))
    compiler = shutil.which('gcc')
    if not compiler:
        raise RuntimeError('native gcc is required to build RNNoise')
    machine = platform.machine().lower()
    native = (['-mcpu=native'] if machine in ('aarch64', 'arm64') else
              ['-march=native'] if machine in ('x86_64', 'amd64') else [])
    with tempfile.TemporaryDirectory(prefix='microduck-rnnoise-') as work:
        work = Path(work)
        archive, weights = work / 'source.tar.gz', work / 'model.tar.gz'
        fetch(archive, SOURCE_URL, SOURCE_SHA256, source)
        fetch(weights, MODEL_URL, MODEL_SHA256, model)
        with tarfile.open(archive) as bundle:
            bundle.extractall(work / 'source', filter='data')
        root = work / 'source' / ('rnnoise-' + COMMIT)
        with tarfile.open(weights) as bundle:
            members = [bundle.getmember(name) for name in ('src/rnnoise_data.c', 'src/rnnoise_data.h')]
            bundle.extractall(root, members=members, filter='data')
        # v0.2 ARM headers still reference the old Opus helper names.
        # Match the upstream fix: use RNNoise's common.h/RNN_CLEAR.
        for name in ('vec.h', 'vec_neon.h'):
            path = root / 'src' / name
            text = path.read_text().replace('"os_support.h"', '"common.h"').replace('OPUS_CLEAR', 'RNN_CLEAR')
            path.write_text(text)
        library = root / 'librnnoise.so'
        command = [compiler, '-O3', *native, '-fPIC', '-shared', '-DRNNOISE_BUILD', '-DHAVE_LRINTF',
                   '-Iinclude', '-Isrc', '-o', str(library)]
        command += ['src/' + name + '.c' for name in SOURCES] + ['-lm']
        subprocess.run(command, cwd=root, check=True, timeout=180)
        adapter = Path(__file__).with_name('rnnoise_stream.c').resolve()
        executable = root / 'rnnoise-stream'
        subprocess.run([compiler, '-O3', *native, '-Iinclude', str(adapter), '-L.', '-lrnnoise',
                        '-Wl,-rpath,$ORIGIN', '-lm', '-o', str(executable)],
                       cwd=root, check=True, timeout=30)
        from rnnoise_filter import Denoiser
        processor = Denoiser(library)
        try:
            processor.process([0] * 480)
        finally:
            processor.close()
        subprocess.run([str(executable), '--channel', '1'], input=b'', check=True, timeout=5)
        metadata = {'version': '0.2', 'commit': COMMIT, 'machine': machine, 'native_flags': native,
                    'source_url': SOURCE_URL, 'source_sha256': SOURCE_SHA256,
                    'model_url': MODEL_URL, 'model_sha256': MODEL_SHA256,
                    'library_sha256': hashlib.sha256(library.read_bytes()).hexdigest(),
                    'adapter_sha256': hashlib.sha256(adapter.read_bytes()).hexdigest(),
                    'executable_sha256': hashlib.sha256(executable.read_bytes()).hexdigest()}
        # Publish a complete directory. Refuse to overwrite an installed runtime.
        # Build to another --output and switch it while capture is stopped instead.
        if output.exists():
            raise FileExistsError('RNNoise output already exists: ' + str(output))
        output.parent.mkdir(parents=True, exist_ok=True)
        staged = Path(tempfile.mkdtemp(prefix='.rnnoise-', dir=output.parent))
        try:
            shutil.copyfile(library, staged / 'librnnoise.so')
            (staged / 'librnnoise.so').chmod(0o644)
            shutil.copyfile(executable, staged / 'rnnoise-stream')
            (staged / 'rnnoise-stream').chmod(0o755)
            for name in ('COPYING', 'AUTHORS'):
                shutil.copyfile(root / name, staged / name)
                (staged / name).chmod(0o644)
            (staged / 'build.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
            (staged / 'build.json').chmod(0o644)
            staged.chmod(0o755)
            os.rename(staged, output)
        finally:
            if staged.exists():
                shutil.rmtree(staged)
        return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default=DEFAULT_OUTPUT)
    parser.add_argument('--source', help='previously downloaded, checksum-verified source archive')
    parser.add_argument('--model', help='previously downloaded, checksum-verified model archive')
    args = parser.parse_args()
    print(json.dumps(build(args.output, args.source, args.model), indent=2))


if __name__ == '__main__':
    main()
