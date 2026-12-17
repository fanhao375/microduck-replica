import asyncio
import unittest
from unittest import mock

from studio import voice_bluetooth as vb


class LocalStatusTests(unittest.TestCase):
    def test_status_is_read_in_process_without_the_root_helper(self):
        backend = mock.Mock(); backend.status.return_value = {'available':True, 'configured':None}
        with mock.patch.object(vb, '_local_backend', return_value=backend), \
                mock.patch.object(vb, 'request') as helper:
            self.assertEqual(vb.status(), {'available':True, 'configured':None})
        helper.assert_not_called()

    def test_falls_back_to_the_root_helper_when_local_read_fails(self):
        with mock.patch.object(vb, '_local_backend', side_effect=PermissionError('denied')), \
                mock.patch.object(vb, 'request', return_value={'available':False}) as helper:
            self.assertEqual(vb.status(), {'available':False})
        helper.assert_called_once_with({'action':'status'})

    def test_root_script_path_points_at_the_deploy_copy(self):
        self.assertTrue(vb.ROOT_SCRIPT.is_file())
        self.assertEqual(vb.ROOT_SCRIPT.parent.name, 'deploy')


class ScanStopTests(unittest.TestCase):
    def test_stop_flag_is_the_file_the_root_helper_watches(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('voice_bt_root_for_stop', vb.ROOT_SCRIPT)
        root = importlib.util.module_from_spec(spec); spec.loader.exec_module(root)
        self.assertEqual(str(vb.SCAN_STOP), root.SCAN_STOP)

    def test_scan_goes_through_the_helper_and_clears_the_flag_before_and_after(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            flag = Path(directory) / 'voice-scan.stop'
            found = []
            def request(body, on_line=None):
                self.assertFalse(flag.exists())                    # 上次留下的旗子先清掉
                on_line({'step':'found','detail':{'address':'AA:BB:CC:DD:EE:01'}})
                on_line({'step':'other'})
                vb.stop_scan(); self.assertTrue(flag.exists())
                return {'devices':[]}
            flag.touch()
            with mock.patch.object(vb, 'SCAN_STOP', flag), mock.patch.object(vb, 'request', side_effect=request) as helper:
                vb.scan(found.append)
            helper.assert_called_once()
            self.assertEqual(helper.call_args.args[0], {'action':'scan'})
            self.assertEqual(found, [{'address':'AA:BB:CC:DD:EE:01'}])
            self.assertFalse(flag.exists())


class StatusCacheTests(unittest.IsolatedAsyncioTestCase):
    def make(self, ttl=3.0):
        self.now, self.calls = 100.0, 0
        def read():
            self.calls += 1
            return {'n':self.calls}
        return vb.StatusCache(read=read, ttl=ttl, clock=lambda: self.now)

    async def test_repeated_gets_within_ttl_read_once(self):
        cache = self.make()
        self.assertEqual(await cache.get(), {'n':1})
        self.now += 2.9
        self.assertEqual(await cache.get(), {'n':1})
        self.now += 0.2
        self.assertEqual(await cache.get(), {'n':2})

    async def test_concurrent_gets_share_one_read(self):
        gate = asyncio.Event(); calls = []
        async def slow_thread(fn): await gate.wait(); return fn()
        cache = vb.StatusCache(read=lambda: calls.append(1) or {'ok':True})
        with mock.patch.object(vb.asyncio, 'to_thread', side_effect=slow_thread):
            tasks = [asyncio.create_task(cache.get()) for _ in range(5)]
            await asyncio.sleep(0); gate.set()
            results = await asyncio.gather(*tasks)
        self.assertEqual(len(calls), 1); self.assertTrue(all(r == {'ok':True} for r in results))

    async def test_invalidate_forces_a_fresh_read_and_drops_in_flight_result(self):
        cache = self.make()
        await cache.get(); cache.invalidate()
        self.assertEqual(await cache.get(), {'n':2})
        gate = asyncio.Event()
        async def slow_thread(fn): await gate.wait(); return fn()
        with mock.patch.object(vb.asyncio, 'to_thread', side_effect=slow_thread):
            cache.invalidate()
            task = asyncio.create_task(cache.get()); await asyncio.sleep(0)
            cache.invalidate()                  # 一个蓝牙操作在查询途中结束
            gate.set(); self.assertEqual(await task, {'n':3})
        self.assertEqual(await cache.get(), {'n':4})   # 途中的旧结果没进缓存

    async def test_callers_cannot_mutate_the_cached_value(self):
        cache = self.make()
        first = await cache.get(); first['component'] = 'changed'
        self.assertEqual(await cache.get(), {'n':1})

    async def test_errors_are_not_cached(self):
        attempts = []
        def read():
            attempts.append(1)
            if len(attempts) == 1: raise RuntimeError('helper busy')
            return {'ok':True}
        cache = vb.StatusCache(read=read)
        with self.assertRaises(RuntimeError): await cache.get()
        self.assertEqual(await cache.get(), {'ok':True})


if __name__ == '__main__': unittest.main()
