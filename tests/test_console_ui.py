"""Тесты форматирования normal-вывода консоли."""

from vk_downloader.settings import Config
from vk_downloader.ui.console import Console


def _console() -> Console:
    cfg = Config()
    cfg.ui.mode = "normal"
    return Console(cfg)


def test_begin_playlist_prints_blank_line_before_first_video(capsys):
    console = _console()
    console.begin_playlist("Playlist", 2)

    assert capsys.readouterr().out == "\nPlaylist: Playlist (2 videos)\n\n"
