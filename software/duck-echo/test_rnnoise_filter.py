"""Optional engine fallback and the native streaming/ctypes boundary."""
import array
import ctypes
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import build_rnnoise
import continuous_audio
import rnnoise_filter as neural


class SelectionTests(unittest.TestCase):
    def test_highest_uses_native_when_present_and_falls_back_when_missing(self):
        command = ['/resources/rnnoise-stream', '--channel', '0']
        with patch.object(neural, 'native_command', return_value=command) as select:
            self.assertEqual(continuous_audio.denoise_command(0, 'very-high'), command)
            select.assert_called_once_with(0)
        with patch.object(neural, 'native_command', return_value=None):
            fallback = continuous_audio.denoise_command(1, 'very-high')
            self.assertEqual(fallback[0], 'gst-launch-1.0')
            self.assertIn('noise-suppression-level=very-high', fallback)

    def test_other_levels_keep_existing_pipeline_without_loading_native_model(self):
        with patch.object(neural, 'native_command', side_effect=AssertionError('unexpected model load')):
            for level in ('off', 'low', 'moderate', 'high'):
                self.assertEqual(continuous_audio.denoise_command(1, level)[0], 'gst-launch-1.0')

    def test_missing_or_invalid_library_is_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            library = Path(directory) / 'librnnoise.so'
            self.assertFalse(neural.available(library))
            library.write_bytes(b'not a native library')
            self.assertFalse(neural.available(library))

    def test_native_command_trial_runs_the_program_instead_of_loading_the_library(self):
        with tempfile.TemporaryDirectory() as directory:
            library = Path(directory) / 'librnnoise.so'
            executable = Path(directory) / 'rnnoise-stream'
            command = [str(executable), '--channel', '1']
            with patch.dict(os.environ, {'ECHO_RNNOISE_LIBRARY': str(library)}), \
                    patch.object(neural, 'available', side_effect=AssertionError('library loaded in-process')), \
                    patch.object(neural.subprocess, 'run') as run:
                run.return_value = subprocess.CompletedProcess(command, 0)
                self.assertIsNone(neural.native_command(1))          # 程序不存在：不试跑
                run.assert_not_called()
                executable.write_bytes(b'#!/bin/sh\n'); executable.chmod(0o755)
                self.assertEqual(neural.native_command(1), command)
                args, kwargs = run.call_args
                self.assertEqual(args[0], command)
                self.assertIs(kwargs['stdin'], subprocess.DEVNULL)
                self.assertEqual(kwargs['timeout'], 5)
                for outcome in (subprocess.CompletedProcess(command, 1),
                                subprocess.TimeoutExpired(command, 5), FileNotFoundError(2, 'missing')):
                    if isinstance(outcome, BaseException):
                        run.return_value, run.side_effect = None, outcome
                    else:
                        run.return_value, run.side_effect = outcome, None
                    self.assertIsNone(neural.native_command(1), outcome)

    def test_builder_rejects_wrong_source_hash_before_extracting(self):
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / 'source.tar.gz'
            archive.write_bytes(b'wrong source')
            with self.assertRaisesRegex(ValueError, 'SHA256'):
                build_rnnoise.verified_source(archive)

    def test_builder_preserves_existing_resource_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / 'keep'
            marker.write_text('existing')
            with self.assertRaises(FileExistsError):
                build_rnnoise.build(directory)
            self.assertEqual(marker.read_text(), 'existing')


@unittest.skipUnless(os.name == 'posix' and shutil.which('gcc'), 'native C boundary needs Linux gcc')
class NativeBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        (cls.root / 'rnnoise.h').write_text("""
            typedef struct DenoiseState DenoiseState;
            int rnnoise_get_frame_size(void);
            DenoiseState *rnnoise_create(void *model);
            void rnnoise_destroy(DenoiseState *state);
            float rnnoise_process_frame(DenoiseState *state, float *out, const float *in);
        """)
        (cls.root / 'stub.c').write_text("""
            #include <stdlib.h>
            #include "rnnoise.h"
            struct DenoiseState { int unused; };
            int rnnoise_get_frame_size(void) { return 480; }
            DenoiseState *rnnoise_create(void *model) { return calloc(1, sizeof(DenoiseState)); }
            void rnnoise_destroy(DenoiseState *state) { free(state); }
            float rnnoise_process_frame(DenoiseState *state, float *out, const float *in) {
                for (int i = 0; i < 480; ++i) out[i] = in[i] * 8;
                return 0;
            }
        """)
        source = Path(__file__).with_name('rnnoise_stream.c')
        subprocess.run(['gcc', '-O2', '-I', str(cls.root), str(source), str(cls.root / 'stub.c'),
                        '-lm', '-o', str(cls.root / 'rnnoise-stream')], check=True)
        subprocess.run(['gcc', '-O2', '-shared', '-fPIC', '-I', str(cls.root),
                        str(cls.root / 'stub.c'), '-o', str(cls.root / 'librnnoise.so')], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def invoke(self, raw, channel=1):
        return subprocess.run([str(self.root / 'rnnoise-stream'), '--channel', str(channel)],
                              input=raw, capture_output=True, timeout=5)

    def test_selected_raw_channel_and_clamped_clean_output_survive_partial_final_block(self):
        samples = array.array('h', [v for i in range(517) for v in (5000, -5000)])
        for channel, raw, clean in ((0, 5000, 32767), (1, -5000, -32768)):
            result = self.invoke(samples.tobytes(), channel)
            self.assertEqual(result.returncode, 0, result.stderr)
            output = array.array('h'); output.frombytes(result.stdout)
            self.assertEqual(len(output), 1034)
            self.assertEqual(set(output[::2]), {raw})
            self.assertEqual(set(output[1::2]), {clean})

    def test_stream_emits_a_frame_before_input_is_closed(self):
        process = subprocess.Popen([str(self.root / 'rnnoise-stream'), '--channel', '1'],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            frame = array.array('h', [1, 2] * 480).tobytes()
            process.stdin.write(frame); process.stdin.flush()
            received = []
            reader = threading.Thread(target=lambda: received.append(process.stdout.read(len(frame))), daemon=True)
            reader.start(); reader.join(2)
            self.assertFalse(reader.is_alive(), 'filter waited for EOF instead of streaming')
            self.assertEqual(len(received[0]), len(frame))
            process.stdin.close()
            self.assertEqual(process.wait(timeout=2), 0)
        finally:
            if process.poll() is None: process.kill(); process.wait()
            for stream in (process.stdin, process.stdout, process.stderr): stream.close()

    def test_bad_channel_and_incomplete_pcm_fail(self):
        self.assertNotEqual(self.invoke(b'', 2).returncode, 0)
        self.assertNotEqual(self.invoke(b'abc').returncode, 0)
        self.assertEqual(self.invoke(b'').returncode, 0)

    def test_ctypes_abi_process_and_idempotent_close(self):
        library = self.root / 'librnnoise.so'
        self.assertTrue(neural.available(library))
        processor = neural.Denoiser(library)
        self.assertEqual(list(processor.process([7] * 480)), [56] * 480)
        processor.close(); processor.close()
        with self.assertRaises(ValueError): processor.process([7] * 480)
        with patch.dict(os.environ, {'ECHO_RNNOISE_LIBRARY': str(library)}):
            self.assertEqual(neural.native_command(1), [str(self.root / 'rnnoise-stream'), '--channel', '1'])


if __name__ == '__main__':
    unittest.main()
