"""Kontrol keyboard, mouse, scroll, dan dikte teks (voice typing)."""

from __future__ import annotations

import logging
import re
import time
from typing import Tuple

import pyautogui
import pyperclip

logger = logging.getLogger(__name__)

# Nonaktifkan delay default yang lambat namun jaga FAILSAFE tetap aktif
pyautogui.PAUSE = 0.05
pyautogui.FAILSAFE = True

# Pemetaan kata tanda baca untuk mode dikte Bahasa Indonesia
DICTATION_REPLACEMENTS = [
    (r"\bbaris baru\b", "\n"),
    (r"\bparagraf baru\b", "\n\n"),
    (r"\btanda tanya\b", "?"),
    (r"\btanda seru\b", "!"),
    (r"\btitik dua\b", ":"),
    (r"\btitik koma\b", ";"),
    (r"\btitik\b", "."),
    (r"\bkoma\b", ","),
    (r"\bstrip\b", "-"),
]


def format_dictation_text(text: str) -> str:
    """Mengubah kata tanda baca lisan menjadi simbol yang rapi."""
    result = text.strip()
    for pattern, repl in DICTATION_REPLACEMENTS:
        result = re.sub(pattern, repl, result, flags=re.IGNORECASE)
    # Rapikan spasi sebelum tanda baca
    result = re.sub(r"\s+([.,!?;:])", r"\1", result)
    # Rapikan spasi di sekitar newline
    result = re.sub(r" *\n *", "\n", result)
    return result


def type_text(text: str, add_trailing_space: bool = False) -> Tuple[bool, str]:
    """Mengetik teks Unicode/Bahasa Indonesia via clipboard secara aman."""
    if not text:
        return False, "Tidak ada teks untuk diketik."
    payload = text + (" " if add_trailing_space and not text.endswith(("\n", " ")) else "")
    previous_clip = ""
    try:
        previous_clip = pyperclip.paste()
    except Exception:
        previous_clip = ""

    try:
        pyperclip.copy(payload)
        time.sleep(0.05)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.08)
        return True, f"Mengetik: {text[:60]}"
    except Exception as exc:
        logger.warning("Gagal mengetik teks: %s", exc)
        return False, "Maaf, gagal mengetik teks."
    finally:
        try:
            time.sleep(0.08)
            pyperclip.copy(previous_clip)
        except Exception:
            pass


def mouse_click(button: str = "left", clicks: int = 1) -> Tuple[bool, str]:
    try:
        btn = button.lower()
        if btn not in ("left", "right", "middle"):
            btn = "left"
        pyautogui.click(button=btn, clicks=max(1, min(3, clicks)))
        if clicks == 2:
            return True, "Klik ganda dilakukan."
        if btn == "right":
            return True, "Klik kanan dilakukan."
        if btn == "middle":
            return True, "Klik tengah dilakukan."
        return True, "Klik dilakukan."
    except Exception as exc:
        logger.warning("Gagal klik mouse: %s", exc)
        return False, "Maaf, gagal melakukan klik."


def mouse_scroll(direction: str = "down", amount: int = 550) -> Tuple[bool, str]:
    try:
        d = direction.lower()
        step = abs(int(amount))
        if d in ("up", "atas", "ke atas"):
            pyautogui.scroll(step)
            return True, "Menggulir ke atas."
        pyautogui.scroll(-step)
        return True, "Menggulir ke bawah."
    except Exception as exc:
        logger.warning("Gagal scroll: %s", exc)
        return False, "Maaf, gagal menggulir layar."


def press_key(key: str) -> Tuple[bool, str]:
    try:
        pyautogui.press(key)
        return True, f"Tombol {key} ditekan."
    except Exception as exc:
        logger.warning("Gagal menekan tombol %s: %s", key, exc)
        return False, f"Maaf, gagal menekan tombol {key}."


def press_hotkey(*keys: str) -> Tuple[bool, str]:
    try:
        pyautogui.hotkey(*keys)
        return True, "Pintasan keyboard dijalankan."
    except Exception as exc:
        logger.warning("Gagal hotkey %s: %s", keys, exc)
        return False, "Maaf, gagal menjalankan pintasan keyboard."


WINDOW_ACTIONS = {
    "switch": (("alt", "tab"), "Berpindah jendela."),
    "minimize": (("win", "down"), "Jendela diminimalkan."),
    "maximize": (("win", "up"), "Jendela dimaksimalkan."),
    "show_desktop": (("win", "d"), "Menampilkan desktop."),
    "close_window": (("alt", "f4"), "Menutup jendela aktif."),
    "new_tab": (("ctrl", "t"), "Membuka tab baru."),
    "close_tab": (("ctrl", "w"), "Menutup tab aktif."),
    "next_tab": (("ctrl", "tab"), "Berpindah ke tab berikutnya."),
    "prev_tab": (("ctrl", "shift", "tab"), "Berpindah ke tab sebelumnya."),
    "reopen_tab": (("ctrl", "shift", "t"), "Membuka kembali tab terakhir."),
    "refresh": (("f5",), "Memuat ulang halaman."),
    "copy": (("ctrl", "c"), "Teks disalin."),
    "paste": (("ctrl", "v"), "Teks ditempel."),
    "cut": (("ctrl", "x"), "Teks dipotong."),
    "select_all": (("ctrl", "a"), "Semua dipilih."),
    "undo": (("ctrl", "z"), "Tindakan dibatalkan."),
    "redo": (("ctrl", "y"), "Tindakan diulangi."),
    "save": (("ctrl", "s"), "Menyimpan."),
    "find": (("ctrl", "f"), "Membuka pencarian."),
    "zoom_in": (("ctrl", "+"), "Memperbesar tampilan."),
    "zoom_out": (("ctrl", "-"), "Memperkecil tampilan."),
    "zoom_reset": (("ctrl", "0"), "Ukuran tampilan dikembalikan."),
    "enter": (("enter",), "Enter."),
    "space": (("space",), "Spasi."),
    "backspace": (("backspace",), "Menghapus."),
    "delete": (("delete",), "Menghapus."),
    "escape": (("esc",), "Escape."),
    "up": (("up",), "Panah atas."),
    "down": (("down",), "Panah bawah."),
    "left": (("left",), "Panah kiri."),
    "right": (("right",), "Panah kanan."),
    "delete_word": (("ctrl", "backspace"), "Menghapus satu kata."),
    "page_down": (("pagedown",), "Halaman berikutnya."),
    "page_up": (("pageup",), "Halaman sebelumnya."),
}


def run_window_action(action: str) -> Tuple[bool, str]:
    entry = WINDOW_ACTIONS.get(action)
    if not entry:
        return False, f"Aksi jendela {action} tidak dikenal."
    keys, msg = entry
    try:
        if len(keys) == 1:
            pyautogui.press(keys[0])
        else:
            pyautogui.hotkey(*keys)
        return True, msg
    except Exception as exc:
        logger.warning("Gagal aksi %s: %s", action, exc)
        return False, f"Maaf, gagal menjalankan aksi."
