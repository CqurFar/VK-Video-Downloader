"""Тесты форматирования normal-вывода консоли."""

import os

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


class _Terminal:
    """Минимальный ANSI-эмулятор для проверки динамического блока."""

    def __init__(self):
        self.rows: list[list[str]] = [[]]
        self.row = 0
        self.col = 0

    def feed(self, text: str) -> None:
        i = 0
        while i < len(text):
            ch = text[i]
            if ch == "\r":
                self.col = 0
                i += 1
            elif ch == "\n":
                self.row += 1
                if self.row == len(self.rows):
                    self.rows.append([])
                self.col = 0
                i += 1
            elif text.startswith("\x1b[", i):
                j = i + 2
                while j < len(text) and text[j].isdigit():
                    j += 1
                params = text[i + 2 : j] or "1"
                cmd = text[j]
                i = j + 1
                if cmd == "A":
                    self.row = max(0, self.row - int(params))
                elif cmd == "K":
                    self.rows[self.row] = []
                elif cmd == "J":
                    self.rows[self.row] = self.rows[self.row][: self.col]
                    del self.rows[self.row + 1 :]
            else:
                row = self.rows[self.row]
                while len(row) < self.col:
                    row.append(" ")
                if self.col < len(row):
                    row[self.col] = ch
                else:
                    row.append(ch)
                self.col += 1
                i += 1

    def lines(self) -> list[str]:
        return ["".join(row).rstrip() for row in self.rows]


def test_begin_playlist_prints_blank_line_before_first_video(capsys):
    console = _console()
    console.begin_playlist("Playlist", 2)

    assert capsys.readouterr().out == "\nPlaylist: Playlist (2 videos)\n\n"


def test_begin_playlist_shows_centered_progress_box_immediately(capsys, monkeypatch):
    monkeypatch.setattr(
        "vk_downloader.ui.console.shutil.get_terminal_size",
        lambda fallback=(80, 24): os.terminal_size((80, 24)),
    )
    console = _console()
    console._interactive = True
    console.begin_playlist("2026_Осень_Основы глубокого обучения", 13)

    screen = _Terminal()
    screen.feed(capsys.readouterr().out)
    lines = [line for line in screen.lines() if line]
    assert "Playlist: 2026_Осень_Основы глубокого обучения (13 videos)" in lines
    assert lines[-3].strip() == "╔" + "═" * 23 + "╗"
    assert lines[-2].strip() == "║" + "00 / 13".center(23) + "║"
    assert lines[-1].strip() == "╚" + "═" * 23 + "╝"
    # Рамка отцентрирована по ширине терминала
    assert lines[-2].startswith(" " * ((80 - 25) // 2))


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


def test_interactive_progress_box_is_visible_while_video_runs(capsys, monkeypatch):
    monkeypatch.setattr(
        "vk_downloader.ui.console.shutil.get_terminal_size",
        lambda fallback=(80, 24): os.terminal_size((80, 24)),
    )
    console = _console()
    console._interactive = True
    screen = _Terminal()

    console.begin_playlist("Playlist", 13)
    screen.feed(capsys.readouterr().out)

    console.begin_video(1, "1_Основы глубокого обучения_16.11.2026")
    console.scan_start()
    console.tick_stop()
    screen.feed(capsys.readouterr().out)
    assert any("00 / 13" in line for line in screen.lines())
    assert any("[01]" in line and "[MPD]" in line for line in screen.lines())

    console.loading_start(["video", "audio", "merge"])
    console.stage_update("video", 0.5)
    console.video_done()
    console.footer(1, 13)
    screen.feed(capsys.readouterr().out)
    lines = screen.lines()
    assert any("[01]" in line and "[DONE]" in line for line in lines)
    assert sum("01 / 13" in line for line in lines) == 1

    # Следующее видео: рамка прогресса остаётся видимой над live-строкой
    console.begin_video(2, "2_Основы глубокого обучения_20.11.2026")
    console.scan_start()
    console.tick_stop()
    screen.feed(capsys.readouterr().out)
    lines = screen.lines()
    assert sum("01 / 13" in line for line in lines) == 1
    assert any("[02]" in line and "[MPD]" in line for line in lines)

    console.video_done()
    console.footer(2, 13)
    screen.feed(capsys.readouterr().out)
    lines = screen.lines()
    assert sum("02 / 13" in line for line in lines) == 1
    assert not any("[02]" in line and "[DONE]" not in line for line in lines)

    console.end_progress()
    screen.feed(capsys.readouterr().out)
    lines = screen.lines()
    # После завершения рамка остаётся в выводе ровно один раз
    assert sum("╔" + "═" * 23 + "╗" in line for line in lines) == 1
    assert sum("02 / 13" in line for line in lines) == 1
