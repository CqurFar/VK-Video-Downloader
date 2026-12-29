"""Тесты форматирования normal-вывода консоли."""

from vk_downloader.settings import Config
from vk_downloader.ui.console import Console


def _console() -> Console:
    cfg = Config()
    cfg.ui.mode = "normal"
    return Console(cfg)


def _render(text: str) -> list[str]:
    """Простая эмуляция терминала: \\r возвращает каретку в начало строки."""
    lines: list[str] = []
    buf: list[str] = []
    col = 0
    for ch in text:
        if ch == "\r":
            col = 0
        elif ch == "\n":
            lines.append("".join(buf))
            buf, col = [], 0
        else:
            if col < len(buf):
                buf[col] = ch
            else:
                buf.append(ch)
            col += 1
    if buf:
        lines.append("".join(buf))
    return lines


def test_begin_playlist_prints_blank_line_before_first_video(capsys):
    console = _console()
    console.begin_playlist("Playlist", 2)

    assert capsys.readouterr().out == "\nPlaylist: Playlist (2 videos)\n\n"


def test_footer_updates_progress_line_in_place(capsys):
    console = _console()
    console.begin_playlist("Playlist", 2)
    for index in (1, 2):
        console.begin_video(index, f"Video {index}")
        console.video_done()
        console.footer(index, 2)

    lines = _render(capsys.readouterr().out)
    progress = [line for line in lines if "PROGRESS:" in line]
    assert progress == ["──── PROGRESS: 002/002 VIDEOS ────────"]
    assert any("[01] Video 1" in line and "[DONE]" in line for line in lines)
    assert any("[02] Video 2" in line and "[DONE]" in line for line in lines)


def test_footer_overwrites_previous_progress_without_leftovers(capsys):
    console = _console()
    console.footer(1, 10)
    console.footer(10, 10)

    lines = _render(capsys.readouterr().out)
    assert lines == ["──── PROGRESS: 010/010 VIDEOS ────────"]
