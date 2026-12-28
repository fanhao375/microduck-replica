"""Use the real desktop Studio with a fake socket peer, including on a narrow screen."""
import asyncio
import os
import unittest
from unittest import mock

from tests import test_ai_http as http
from deploy.j6.protocol import EFFECTS


@unittest.skipUnless(os.environ.get("STUDIO_E2E") == "1", "set STUDIO_E2E=1 for browser checks")
class LightBrowser(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = http.AiHttp.asyncSetUp
    asyncTearDown = http.AiHttp.asyncTearDown
    call = http.AiHttp.call

    async def test_light_and_camera(self):
        calls = []
        current = {}
        attached = False

        def enable(verb, payload, timeout):
            nonlocal attached
            self.assertEqual((verb, payload), ("j6-enable", {"confirmed": True}))
            attached = True
            return True, "j6_enabled", {}

        async def peer(command):
            if not attached:
                raise FileNotFoundError
            if command["action"] != "status":
                calls.append(command)
                current.clear()
                if command["action"] != "off":
                    current.update(command)
            return {"ok": True, "active": bool(current), **current}

        def browse():
            nonlocal attached
            from playwright.sync_api import sync_playwright, expect

            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(args=["--disable-dev-shm-usage"])
                page = browser.new_page(viewport={"width": 1250, "height": 900}, locale="zh-CN")
                page.set_default_timeout(6000)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                key, value = self.headers["Cookie"].split("=", 1)
                page.context.add_cookies([{"name": key, "value": value, "url": self.origin}])
                page.goto(self.origin + "/#/light", wait_until="domcontentloaded")
                lamp = page.locator(".j6")
                expect(page.locator('.nav a[href="#/tof"] + a')).to_have_text("灯")
                expect(lamp.locator(".j6-state")).to_contain_text("仅可预览")
                expect(lamp.locator(".btn-dark")).to_be_disabled()
                expect(lamp.locator(".j6-effects button")).to_have_count(16)
                lamp.locator(".j6-effects button", has_text="七彩轮换").click()
                page.wait_for_function("""() => {
                    const tint = document.querySelector('.j6-preview').style.getPropertyValue('--tint');
                    const [r,g,b] = (tint.match(/[0-9]+/g) || []).map(Number);
                    return r === 255 && g > 0 && g < 104 && b === 0;
                }""")
                lamp.locator(".j6-effects button", has_text="常亮").click()
                consent = lamp.locator(".j6-setup input")
                activate = lamp.locator(".j6-setup button")
                expect(activate).to_be_disabled()
                self.assertFalse(attached)
                consent.check()
                activate.click()
                expect(lamp.locator(".j6-setup")).to_have_count(0)
                self.assertTrue(attached)
                self.assertFalse(calls)
                expect(lamp.locator(".btn-dark")).to_be_enabled()
                lamp.locator(".j6-palette button[title=绿]").click()
                lamp.locator(".j6-faves .btn-light").click()
                self.assertFalse(calls)
                lamp.locator(".btn-dark").click()
                expect(lamp.locator(".j6-state")).to_contain_text("已开启")
                self.assertEqual(current, {"action":"solid", "level":20, "rgb":[0,255,0]})
                for number in range(16):
                    lamp.locator(".j6-effects button").nth(number).click()
                    with page.expect_response(lambda r: r.url.endswith("/api/light") and r.request.method=="POST") as sent:
                        lamp.locator(".btn-dark").click()
                    self.assertTrue(sent.value.ok, sent.value.text())
                self.assertEqual({cmd["action"] for cmd in calls}, set(EFFECTS))
                lamp.locator(".j6-footer button").click()
                expect(lamp.locator(".j6-state")).to_contain_text("四色试灯")
                page.locator('.nav a[href="#/camera"]').click()
                fill = page.locator('.j6-fill:visible')
                expect(fill).to_contain_text("四色试灯")
                fill.locator(".btn-dark").click()
                expect(fill).to_contain_text("白光已开")
                self.assertEqual(current["rgb"], [255,255,255])
                page.locator('.nav a[href="#/pad"]').click()
                page.locator(".inline-camera").first.scroll_into_view_if_needed()
                expect(page.locator(".inline-camera .j6-fill")).to_contain_text("白光已开")
                self.assertFalse(any(cmd["action"] == "off" for cmd in calls))
                page.locator(".inline-camera .j6-fill .btn-stop").click()
                expect(page.locator(".inline-camera .j6-fill")).to_contain_text("已关")
                self.assertFalse(current)
                page.set_viewport_size({"width": 360, "height": 780})
                page.locator('.tabbar a[href="#/light"]').click()
                expect(lamp.locator(".j6-saved > div")).to_have_count(1)
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                for locale, label in (("en", "Light"), ("ru", "Свет")):
                    page.evaluate("locale => localStorage.setItem('microduck.locale', locale)", locale)
                    page.reload(wait_until="domcontentloaded")
                    expect(page.locator('.tabbar a[href="#/light"]')).to_have_text(label)
                    expect(lamp.locator(".j6-effects button")).to_have_count(16)
                    self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), locale)
                    self.assertFalse(any("\\u4e00" <= ch <= "\\u9fff" for ch in lamp.inner_text()), lamp.inner_text())
                attached = False
                page.locator('.tabbar a[href="#/camera"]').click()
                with page.expect_response(lambda r: r.url.endswith("/api/light") and r.status == 503):
                    page.reload(wait_until="domcontentloaded")
                expect(page.locator(".j6-fill")).to_have_count(0)
                self.assertFalse(errors, errors)
                browser.close()

        with mock.patch("studio.light.exchange", side_effect=peer), mock.patch("studio.light.supported", return_value=True), \
                mock.patch("studio.helper._call", side_effect=enable):
            await asyncio.to_thread(browse)
