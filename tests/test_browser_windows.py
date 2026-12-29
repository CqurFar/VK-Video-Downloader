"""Регрессии окна плеера и извлечения плейлиста без реального Firefox."""

import asyncio

from vk_downloader.browser.media_browser import VKMediaBrowser
from vk_downloader.browser.webdriver_client import FirefoxRemoteSession
from vk_downloader.settings import Config
from vk_downloader.ui.console import Console


class FakeBrowser:
    def __init__(self):
        self.handles = ["parent"]
        self.current = "parent"
        self.calls = []

    def window_handles(self):
        return list(self.handles)

    def current_window(self):
        return self.current

    def switch_window(self, handle):
        self.current = handle
        self.calls.append(("switch", handle))

    def set_script_timeout(self, seconds):
        self.calls.append(("timeout", seconds))

    def execute(self, script, args=None):
        self.calls.append(("execute", script))
        return {}

    def navigate(self, url):
        self.calls.append(("navigate", self.current, url))

    def open_new_window(self, **kwargs):
        self.calls.append(("open_new_window", kwargs))
        self.handles.append("player")
        self.current = "player"
        return "player"

    def open_new_tab(self):
        self.calls.append(("open_new_tab",))
        self.handles.append("tab")
        self.current = "tab"
        return "tab"


def _helper():
    cfg = Config()
    cfg.browser.player_start_delay = 0
    return VKMediaBrowser(cfg, Console(cfg)), cfg


def test_remote_open_new_tab_uses_webdriver_endpoint():
    session = FirefoxRemoteSession("http://127.0.0.1:4444", "sid")
    calls = []

    def fake_request(method, path, data=None):
        calls.append((method, path, data))
        if path.endswith("/window/new"):
            return {"handle": "new-tab", "type": "tab"}
        return None

    session._request = fake_request
    assert session.open_new_tab() == "new-tab"
    assert ("POST", "/session/sid/window/new", {"type": "tab"}) in calls
    assert ("POST", "/session/sid/window", {"handle": "new-tab"}) in calls


def test_remote_open_new_window_switches_and_sets_normal_rect():
    session = FirefoxRemoteSession("http://127.0.0.1:4444", "sid")
    calls = []

    def fake_request(method, path, data=None):
        calls.append((method, path, data))
        if path.endswith("/window/new"):
            return {"handle": "win", "type": "window"}
        return None

    session._request = fake_request
    handle = session.open_new_window(width=960, height=600, x=80, y=80)
    assert handle == "win"
    assert ("POST", "/session/sid/window", {"handle": "win"}) in calls
    assert (
        "POST",
        "/session/sid/window/rect",
        {"width": 960, "height": 600, "x": 80, "y": 80},
    ) in calls


def test_open_player_uses_visible_normal_window_and_mutes():
    helper, cfg = _helper()
    browser = FakeBrowser()
    handle = asyncio.run(helper._open_player_tab(browser, "https://vkvideo.ru/video_ext.php"))

    assert handle == "player"
    kwargs = next(c[1] for c in browser.calls if c[0] == "open_new_window")
    assert kwargs == {
        "width": cfg.browser.player_window_width,
        "height": cfg.browser.player_window_height,
        "x": cfg.browser.player_window_x,
        "y": cfg.browser.player_window_y,
    }
    assert ("navigate", "player", "https://vkvideo.ru/video_ext.php") in browser.calls
    executed = [c[1] for c in browser.calls if c[0] == "execute"]
    assert helper.MUTE_JS in executed
