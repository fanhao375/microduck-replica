"""Exercise publication against an in-memory release, including retries after a rename."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import publish as pub

VERSION = "2026.11.22"
PACKAGE = "a" * 64
HEALTH = "c818c91380c81f4a1abb2c8c03c49eb09a561af21b86ffffedf73a97a43d528f"
REVIEWED_BUNDLE = b"""
PENDING_SOURCE='0'*40
ROBOTD_BUILD='replica-0232-feetech-control.69'
ROBOTD_SOURCE='79e1cb804a18683d3c34d9648b591c65b9d5aa72'
PADD_SOURCE='79e1cb804a18683d3c34d9648b591c65b9d5aa72'
MEDIAD_SOURCE='79e1cb804a18683d3c34d9648b591c65b9d5aa72'
AUTOD_SOURCE='7eb719bde9520b80b6d58bcd35ba103717db5986'
MAPD_SOURCE='7eb719bde9520b80b6d58bcd35ba103717db5986'
TOFD_SOURCE='7eb719bde9520b80b6d58bcd35ba103717db5986'
BTD_SOURCE='7eb719bde9520b80b6d58bcd35ba103717db5986'
raise AssertionError('controller_bundle.py must never execute')
"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Publication(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "out"
        self.out.mkdir()
        image = b"new factory image"
        self.sdio = {f"usr/lib/modules/6.1.115-vendor-rk35xx/updates/dkms/aic8800_{name}_sdio.ko": digest(name.encode())
                     for name in ("bsp", "btlpm", "fdrv")}
        self.sdio["usr/lib/firmware/aic8800_fw/SDIO/aic8800D80/fmacfw_8800d80_u02.bin"] = digest(b"fw")
        record = dict(schema=1, base_version="1104", software_version=VERSION,
                      factory_policies={"revision": pub.factory_policies.REVISION, "sha256": pub.factory_policies.SHA},
                      factory_controller={"build": "replica-0232-feetech-control.69", "targets": 58,
                                          "marker_sha256": "c" * 64},
                      radxa_sdio_sha256=self.sdio, updater_health_sha256=HEALTH,
                      base_sha256=pub.BASE_HASH, prepare_sha256=pub.PREP_HASH, package_sha256=PACKAGE,
                      source_revision="e" * 40, image_sha256=digest(image), image_bytes=len(image),
                      verified_runtime_files=37, compressed_image_readback=True, ext4_checked=True,
                      arm_studio_http=True, stale_browser_revalidation=True, hardware_boot_verified=False)
        (self.out / pub.IMAGE).write_bytes(image)
        (self.out / pub.SIDECAR).write_text(f"{digest(image)}  {pub.IMAGE}\n")
        (self.out / pub.BUILD).write_bytes(json.dumps(record).encode())
        self.release = {"id": 1, "body": "", "name": "1104"}
        self.files = {}
        self.serial = 20
        self.upload(pub.IMAGE, b"original factory image")
        self.upload("licenses.txt", b"factory licenses")
        self.fail_on = None
        self.bundle = REVIEWED_BUNDLE
        self.bundle_reads = []
        self.built_sha = PACKAGE
        self.release_version = VERSION
        for name, func in {"api": self.api, "gh": self.gh, "target": self.target, "pages": self.catalog}.items():
            patched = patch.object(pub, name, func)
            patched.start()
            self.addCleanup(patched.stop)

    def upload(self, name, content):
        self.serial += 1
        self.files[self.serial] = (name, content)

    def catalog(self, endpoint):
        name = self.release_version + ".software-update.tar"
        return [{"draft": False, "prerelease": False, "published_at": "today",
                 "tag_name": pub.PREFIX + self.release_version,
                 "assets": [{"name": name, "state": "uploaded", "size": 10, "digest": "sha256:" + self.built_sha}]}]

    def target(self):
        return self.release.copy(), {
            name: dict(id=i, name=name, size=len(data), state="uploaded", digest="sha256:" + digest(data))
            for i, (name, data) in self.files.items()}

    def gh(self, *args):
        if args[0] == "api":
            if "/contents/" in args[-1]:
                self.bundle_reads.append(args[-1])
                if self.bundle is None:
                    raise OSError("missing bundle")
                return self.bundle
            return self.files[int(args[-1].split("/")[-1])][1]
        self.assertEqual(args[:3], ("release", "upload", pub.IMAGE_TAG))
        path = Path(args[3])
        self.upload(path.name, path.read_bytes())
        return b""

    def api(self, path, method, fields=None):
        i = int(path.split("/")[-1])
        if method == "DELETE":
            del self.files[i]
        elif "/assets/" not in path:
            self.release.update(fields)
        else:
            name = fields["name"]
            if self.fail_on == name:
                self.fail_on = None
                raise OSError("interrupted asset rename")
            self.assertNotIn(name, self.target()[1])
            self.files[i] = (name, self.files[i][1])
            return self.target()[1][name]

    def promote(self):
        with redirect_stdout(io.StringIO()):
            pub.promote(self.out, VERSION)

    def test_missing_or_invalid_sdio_proof_blocks_promotion_before_upload(self):
        original = self.files.copy()
        path = self.out / pub.BUILD
        record = json.loads(path.read_bytes())
        first, *others = self.sdio
        for value in (None, {p: self.sdio[p] for p in others}, self.sdio | {first: "bad"},
                      self.sdio | {first: None}, self.sdio | {"unexpected": digest(b"other")}):
            with self.subTest(value=value):
                record["radxa_sdio_sha256"] = value
                path.write_bytes(json.dumps(record).encode())
                with self.assertRaisesRegex(ValueError, "SDIO"):
                    self.promote()
                self.assertEqual(self.files, original)

    def test_missing_or_wrong_health_proof_blocks_promotion_before_upload(self):
        original = self.files.copy()
        path = self.out / pub.BUILD
        record = json.loads(path.read_bytes())
        del record["updater_health_sha256"]
        for value in (None, "d2c08e3a74db6d658dfeb86e161f923513e1764dd5247ea706832c06c2378f97", "b" * 64):
            with self.subTest(value=value):
                if value is not None:
                    record["updater_health_sha256"] = value
                path.write_bytes(json.dumps(record).encode())
                with self.assertRaisesRegex(ValueError, "updater_health_sha256"):
                    self.promote()
                self.assertEqual(self.files, original)

    def test_require_policy_evidence_before_promotion(self):
        path = self.out / pub.BUILD
        record = json.loads(path.read_bytes())
        for value in (None, {'revision': 'a' * 40, 'sha256': {}}):
            path.write_text(json.dumps(dict(record, factory_policies=value)))
            with self.assertRaisesRegex(ValueError, 'polic'):
                pub.verify(self.out, VERSION, PACKAGE)

    def test_requires_preloaded_controller_evidence_before_upload(self):
        path = self.out / pub.BUILD
        record = json.loads(path.read_bytes())
        original = record.pop("factory_controller")
        for value in (None, dict(original, targets=57), dict(original, build="control.48"),
                      dict(original, marker_sha256="missing")):
            path.write_text(json.dumps(dict(record, factory_controller=value)))
            with self.assertRaisesRegex(ValueError, "controller"):
                pub.verify(self.out, VERSION, PACKAGE)

    def test_fanduck_download_and_credit_survive_refresh(self):
        intro = "## fanduck\n[APK](fanduck-v1.0.46) @Liangjin5437\n\n"
        self.release["body"] = intro + "**新卡烧录** old notes"
        self.promote()
        self.assertTrue(self.release["body"].startswith(intro + "**新卡烧录**"))
        self.assertNotIn("old notes", self.release["body"])
        with self.assertRaisesRegex(ValueError, "fanduck"):
            pub.preserve_app("unknown fanduck download", "new")

    def test_notes_link_the_image_hook_at_the_workflow_revision(self):
        revision = "b" * 40
        with patch.dict(pub.os.environ, {"GITHUB_SHA": revision}):
            self.promote()
        self.assertIn(f"/tree/{revision}/software/image/radxa-zero3w", self.release["body"])
        self.assertIn(f"/blob/{revision}/software/updater/health.py", self.release["body"])
        self.assertIn("旧卡", self.release["body"])
        self.assertIn("radxa-pkg/aic8800/releases/tag/5.0%2Bgit20260123.5f7be68d-11", self.release["body"])

    def test_driver_sources_follow_the_packaged_software_revision(self):
        with patch.dict(pub.os.environ, {"GITHUB_SHA": "b" * 40}):
            self.promote()
        self.assertEqual(self.bundle_reads,
                         [f"repos/{pub.REPO}/contents/software/studio/deploy/controller_bundle.py?ref={'e' * 40}"])
        body = self.release["body"]
        self.assertIn("预装配套驱动", body)
        self.assertIn("control.69", body)
        self.assertIn("J6", body)
        base = "https://github.com/fanhao375/microduck"
        for tag, commit, programs in (
                ("69", "4d60c300c6d271feaafe75aa9b342cae42b4b9fe", ("robotd", "padd-feetech", "padd", "mediad")),
                ("62", "f7ff66ad83be8d29156f8e468d05d3857cb06c77", ("autod", "mapd", "tofd", "btd"))):
            line, = (line for line in body.splitlines() if f"{base}/tree/replica-control.{tag}" in line)
            self.assertIn(f"{base}/tree/{commit}", line)
            for name in programs:
                self.assertIn(f"`{name}`", line)
        self.assertIn(f"{base}/blob/534ae3c60e5c99e555118f84c4f90ec71ff108f5/docs/replica-builds.md", body)
        self.assertNotIn("源码待公开", body)
        self.promote()
        self.assertEqual(len(self.bundle_reads), 1)

    def test_unknown_driver_combination_does_not_inherit_source_links(self):
        for name in ("ROBOTD", "PADD", "MEDIAD", "AUTOD", "MAPD", "TOFD", "BTD"):
            with self.subTest(name=name):
                changed = self.bundle.replace(f"{name}_SOURCE='7".encode(), f"{name}_SOURCE='8".encode())
                self.assertNotEqual(changed, self.bundle)
                notes = pub.controller_notes(changed)
                self.assertIn("源码待公开", notes)
                self.assertNotIn("replica-control.", notes)
        for changed in (self.bundle.replace(b"control.69", b"control.70"),
                        self.bundle + b"NEW_SOURCE = 'unknown'\n", self.bundle + b"BTD_SOURCE = PENDING_SOURCE\n",
                        self.bundle + b"BTD_SOURCE: str = 'unknown'\n", b"not valid Python!"):
            self.assertIn("源码待公开", pub.controller_notes(changed))

    def test_missing_or_unreviewed_controller_source_stops_before_upload(self):
        original = self.files.copy()
        for bundle in (None, REVIEWED_BUNDLE.replace(b'control.69', b'control.70')):
            with self.subTest(bundle=bundle is None):
                self.bundle = bundle
                with self.assertRaisesRegex(ValueError, "源码待公开"):
                    self.promote()
                self.assertEqual(self.files, original)
                self.assertFalse(self.release["body"])

    def test_same_version_missing_remote_proof_requires_review_not_auto_replacement(self):
        self.promote()
        remote = self.target()[1][pub.BUILD]["id"]
        record = json.loads(self.files[remote][1])
        del record["updater_health_sha256"]
        self.files[remote] = (pub.BUILD, json.dumps(record).encode())
        original = self.files.copy()
        with self.assertRaisesRegex(ValueError, "updater_health_sha256"):
            pub.complete(*self.target(), VERSION, PACKAGE)
        with self.assertRaisesRegex(ValueError, "updater_health_sha256"):
            self.promote()
        self.assertEqual(self.files, original)

    def test_newest_uses_numeric_versions_and_only_published_stable_tags(self):
        release, = self.catalog("")
        cases = [release | {"tag_name": pub.PREFIX + "2026.11.4"},
                 release | {"tag_name": pub.PREFIX + "2026.11.23-rc.1"},
                 release | {"tag_name": pub.PREFIX + "2026.11.23", "draft": True},
                 release | {"tag_name": pub.PREFIX + "2026.11.24", "prerelease": True},
                 release | {"tag_name": pub.PREFIX + "2026.11.25", "published_at": None},
                 release | {"tag_name": pub.IMAGE_TAG}]
        self.assertEqual(pub.newest([release, *cases]), release)

    def test_interrupted_swap_restores_old_download_and_retry_completes(self):
        self.fail_on = pub.IMAGE
        with self.assertRaisesRegex(OSError, "interrupted"):
            self.promote()
        _, assets = self.target()
        self.assertEqual(pub.asset_hash(assets[pub.IMAGE]), digest(b"original factory image"))
        self.assertEqual(sum(pub.owned_temporary(n) for n in assets), 4)
        self.promote()
        release, assets = self.target()
        self.assertTrue(pub.complete(release, assets, VERSION, PACKAGE))
        self.assertEqual(set(assets), {*pub.NAMES, "licenses.txt"})
        expected = pub.checksum_file({n: pub.asset_hash(a) for n, a in assets.items() if n != pub.SUMS})
        self.assertEqual(self.files[assets[pub.SUMS]["id"]][1], expected)
        snapshot = self.files.copy()
        self.promote()
        self.assertEqual(self.files, snapshot)

    def test_older_software_and_changed_package_never_start_uploads(self):
        original = self.files.copy()
        self.release_version = "2026.11.23"
        with self.assertRaisesRegex(ValueError, "Newest public stable software"):
            self.promote()
        self.release_version = VERSION
        self.built_sha = "b" * 64
        with self.assertRaisesRegex(ValueError, "package_sha256"):
            self.promote()
        self.assertEqual(self.files, original)

    def test_published_version_cannot_be_replaced_by_retagging(self):
        self.promote()
        release, assets = self.target()
        with self.assertRaisesRegex(ValueError, "back from"):
            pub.marker_and_floor(release, assets, "2026.11.20", PACKAGE)
        with self.assertRaisesRegex(ValueError, "package changed"):
            pub.marker_and_floor(release, assets, VERSION, "b" * 64)


if __name__ == "__main__":
    unittest.main()
