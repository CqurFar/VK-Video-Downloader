"""Регрессии окна плеера и извлечения плейлиста без реального Firefox."""

import asyncio

import pytest

from vk_downloader.browser.media_browser import VKMediaBrowser
from vk_downloader.browser.webdriver_client import FirefoxRemoteSession
from vk_downloader.core.errors import MarionetteDisabledError, PlaylistExtractionError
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

    def execute_async(self, script, args=None):
        self.calls.append(("execute_async", self.current))
        return self.execute_async_result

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

    def close_window(self):
        self.calls.append(("close_window", self.current))
        self.handles.remove(self.current)
        self.current = self.handles[-1] if self.handles else None
        return self.handles


def _helper():
    cfg = Config()
    cfg.browser.player_start_delay = 0
    return VKMediaBrowser(cfg, Console(cfg)), cfg


def test_launch_fails_fast_when_marionette_port_is_closed(monkeypatch):
    helper, cfg = _helper()
    monkeypatch.setattr(
        FirefoxRemoteSession,
        "from_existing",
        classmethod(lambda cls, endpoint, preferred_id=None: None),
    )
    monkeypatch.setattr(VKMediaBrowser, "_port_open", staticmethod(lambda port: False))
    started = []
    monkeypatch.setattr(
        "vk_downloader.browser.media_browser.subprocess.Popen",
        lambda *args, **kwargs: started.append(args),
    )

    with pytest.raises(MarionetteDisabledError, match=str(cfg.browser.marionette_port)):
        asyncio.run(helper.launch())
    assert started == []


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


def test_mute_script_uses_native_media_setters():
    # Подмена только JS-геттеров оставляла реальный элемент со звуком,
    # из-за чего браузер блокировал автовоспроизведение.
    script = VKMediaBrowser.MUTE_JS
    assert "Object.getOwnPropertyDescriptor(proto, 'muted')" in script
    assert "mutedDesc.set.call" in script
    assert "volumeDesc.set.call" in script


def test_read_title_waits_for_real_title_after_vk_placeholder(monkeypatch):
    helper, _ = _helper()
    titles = ["ВКонтакте", "ВКонтакте", "6_Основы глубокого обучения_04.12.2026"]

    class TitleBrowser:
        def execute(self, script, args=None):
            return titles.pop(0)

    async def no_sleep(_):
        return None

    monkeypatch.setattr("vk_downloader.browser.media_browser.asyncio.sleep", no_sleep)
    title = asyncio.run(helper._read_title(TitleBrowser()))
    assert title == "6_Основы глубокого обучения_04.12.2026"


def test_capture_traffic_keeps_pressing_play_when_mpd_already_cached(monkeypatch):
    helper, cfg = _helper()
    cfg.browser.traffic_capture_seconds = 0
    browser = FakeBrowser()
    browser.player_calls = 0
    browser.resources = []

    def execute(script, args=None):
        browser.calls.append(("execute", script))
        if script is VKMediaBrowser.PLAYER_JS:
            browser.player_calls += 1
            if browser.player_calls >= 2:
                browser.resources = [
                    "https://vkvd1.okcdn.ru/ondemand/track.v.m4s",
                    "https://vkvd1.okcdn.ru/ondemand/track.a.m4s",
                ]
            return {"players": 1, "playing": 1 if browser.player_calls >= 2 else 0}
        if script is VKMediaBrowser.RESOURCES_JS:
            return [{"url": url} for url in browser.resources]
        return {}

    browser.execute = execute

    async def no_sleep(_):
        return None

    monkeypatch.setattr("vk_downloader.browser.media_browser.asyncio.sleep", no_sleep)
    data = asyncio.run(helper._capture_traffic(browser))

    assert browser.player_calls >= 2
    assert VKMediaBrowser.MUTE_JS in [c[1] for c in browser.calls if c[0] == "execute"]
    assert helper._playback_started is True
    assert data["video_segment_url"].endswith("track.v.m4s")
    assert data["audio_segment_url"].endswith("track.a.m4s")


def test_get_mpd_reports_title_before_mpd_capture(monkeypatch):
    cfg = Config()
    cfg.ui.mode = "normal"
    cfg.browser.player_start_delay = 0
    helper = VKMediaBrowser(cfg, Console(cfg))
    browser = FakeBrowser()
    browser.get_cookies = lambda: []
    events = []

    async def fake_read_title(browser):
        return "6_Основы глубокого обучения_04.12.2026"

    async def fake_collect_mpd(browser, user_agent, referer):
        events.append("mpd")
        return "https://vkvd1.okcdn.ru/x.mpd", "<MPD>"

    async def fake_capture_traffic(browser):
        return {}

    monkeypatch.setattr(helper, "_read_title", fake_read_title)
    monkeypatch.setattr(helper, "_collect_mpd", fake_collect_mpd)
    monkeypatch.setattr(helper, "_capture_traffic", fake_capture_traffic)
    monkeypatch.setattr(
        helper.console,
        "video_title",
        lambda title: events.append(f"title:{title}"),
    )

    asyncio.run(helper.get_mpd(browser, "https://vkvideo.ru/video_ext.php?oid=-1&id=2"))

    assert events[:2] == ["title:6_Основы глубокого обучения_04.12.2026", "mpd"]


def test_extract_playlist_navigates_its_tab_and_restores_parent():
    helper, _ = _helper()
    browser = FakeBrowser()
    browser.execute_async_result = {
        "title": "Playlist",
        "urls": [
            "https://vkvideo.ru/video_ext.php?oid=-1&id=2",
            "https://vkvideo.ru/video_ext.php?oid=-1&id=2",
            "https://vkvideo.ru/video_ext.php?oid=-1&id=3",
        ],
    }

    title, links = asyncio.run(helper.extract_playlist(browser, "https://vkvideo.ru/playlist/-1_2"))

    assert title == "Playlist"
    # VK отдаёт новые видео первыми, качаем в обратном порядке
    assert links == [
        "https://vkvideo.ru/video_ext.php?oid=-1&id=3",
        "https://vkvideo.ru/video_ext.php?oid=-1&id=2",
    ]
    assert ("navigate", "tab", "https://vkvideo.ru/playlist/-1_2") in browser.calls
    assert ("execute_async", "tab") in browser.calls
    assert ("close_window", "tab") in browser.calls
    assert browser.current == "parent"


def test_close_player_window_closes_and_returns_to_parent():
    helper, _ = _helper()
    browser = FakeBrowser()
    browser.handles.append("player")
    helper._player_window = "player"

    helper.close_player_tab(browser)

    assert ("switch", "player") in browser.calls
    assert ("close_window", "player") in browser.calls
    assert helper._player_window is None
    assert browser.current == "parent"


def test_get_mpd_reuses_one_player_window_across_videos(monkeypatch):
    helper, _ = _helper()
    browser = FakeBrowser()
    browser.get_cookies = lambda: []

    async def fake_read_title(browser):
        return "13_Основы глубокого обучения_28.12.2026"

    async def fake_collect_mpd(browser, user_agent, referer):
        return "https://vkvd1.okcdn.ru/x.mpd", "<MPD>"

    async def fake_capture_traffic(browser):
        return {}

    monkeypatch.setattr(helper, "_read_title", fake_read_title)
    monkeypatch.setattr(helper, "_collect_mpd", fake_collect_mpd)
    monkeypatch.setattr(helper, "_capture_traffic", fake_capture_traffic)

    asyncio.run(helper.get_mpd(browser, "https://vkvideo.ru/video_ext.php?oid=-1&id=2"))
    asyncio.run(helper.get_mpd(browser, "https://vkvideo.ru/video_ext.php?oid=-1&id=3"))

    assert sum(1 for c in browser.calls if c[0] == "open_new_window") == 1
    assert not any(c[0] == "close_window" for c in browser.calls)
    assert ("navigate", "player", "https://vkvideo.ru/video_ext.php?oid=-1&id=3") in browser.calls
    assert VKMediaBrowser.PAUSE_JS in [c[1] for c in browser.calls if c[0] == "execute"]
    assert helper._player_window == "player"
    assert browser.current == "parent"

    helper.close_player_tab(browser)
    assert ("switch", "player") in browser.calls
    assert ("close_window", "player") in browser.calls
    assert helper._player_window is None
    assert browser.current == "parent"


def test_extract_playlist_empty_result_closes_tab_and_restores_parent():
    helper, _ = _helper()
    browser = FakeBrowser()
    browser.execute_async_result = {"title": "", "urls": []}

    with pytest.raises(PlaylistExtractionError, match="no video links found"):
        asyncio.run(helper.extract_playlist(browser, "https://vkvideo.ru/playlist/-1_2"))

    assert ("close_window", "tab") in browser.calls
    assert browser.current == "parent"
