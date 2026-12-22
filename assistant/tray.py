"""Ikon system tray Windows (pystray + Pillow) dengan warna indikator status."""

from __future__ import annotations

import logging
import os
import threading
from typing import Dict

import pystray
from PIL import Image, ImageDraw

from assistant.config import CONFIG_PATH, ENV_PATH, LOG_FILE
from assistant.engine import AssistantState, VoiceAssistantEngine

logger = logging.getLogger(__name__)

STATE_COLORS: Dict[AssistantState, str] = {
    AssistantState.IDLE: "#22c55e",       # Hijau: siaga wake word
    AssistantState.LISTENING: "#3b82f6",  # Biru: mendengarkan perintah
    AssistantState.PROCESSING: "#f59e0b", # Oranye: memproses
    AssistantState.DICTATION: "#a855f7",  # Ungu: mode dikte
    AssistantState.CONFIRM: "#ef4444",    # Merah: menunggu konfirmasi
    AssistantState.PAUSED: "#64748b",     # Abu-abu: dijeda
}

STATE_LABELS: Dict[AssistantState, str] = {
    AssistantState.IDLE: "Siaga (Wake Word)",
    AssistantState.LISTENING: "Mendengarkan...",
    AssistantState.PROCESSING: "Memproses...",
    AssistantState.DICTATION: "Mode Dikte Aktif",
    AssistantState.CONFIRM: "Menunggu Konfirmasi",
    AssistantState.PAUSED: "Dijeda",
}


def create_tray_icon_image(color_hex: str) -> Image.Image:
    """Membuat ikon mikrofon sederhana dengan lingkaran indikator warna."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Latar lingkaran
    draw.ellipse((2, 2, size - 2, size - 2), fill=color_hex, outline="#ffffff", width=3)

    # Bentuk mikrofon putih di tengah
    draw.rounded_rectangle((24, 14, 40, 36), radius=8, fill="#ffffff")
    draw.arc((18, 22, 46, 44), start=0, end=180, fill="#ffffff", width=4)
    draw.line((32, 44, 32, 51), fill="#ffffff", width=4)
    draw.line((24, 51, 40, 51), fill="#ffffff", width=4)
    return img


class TrayApp:
    """Mengelola ikon dan menu klik kanan di area notifikasi Windows."""

    def __init__(self, engine: VoiceAssistantEngine) -> None:
        self.engine = engine
        self._icons = {state: create_tray_icon_image(color) for state, color in STATE_COLORS.items()}
        self._icon: pystray.Icon | None = None
        self._current_state = engine.state
        self._current_detail = "Memulai..."

    def _status_text(self, _item=None) -> str:
        label = STATE_LABELS.get(self._current_state, "Siaga")
        return f"Status: {label}"

    def _pause_text(self, _item=None) -> str:
        return "Lanjutkan Wake Word" if self._current_state == AssistantState.PAUSED else "Jeda Wake Word"

    def _dictation_text(self, _item=None) -> str:
        return "Matikan Mode Dikte" if self._current_state == AssistantState.DICTATION else "Aktifkan Mode Dikte"

    def _on_listen_now(self, _icon, _item) -> None:
        self.engine.trigger_listen_now()

    def _on_toggle_dictation(self, _icon, _item) -> None:
        self.engine.toggle_dictation()

    def _on_toggle_pause(self, _icon, _item) -> None:
        self.engine.toggle_pause()

    def _make_lang_handler(self, lang_code: str):
        def _handler(_icon, _item) -> None:
            threading.Thread(
                target=self.engine.set_language,
                args=(lang_code, True, True),
                daemon=True,
            ).start()
        return _handler

    def _on_auto_multilingual(self, _icon, _item) -> None:
        threading.Thread(target=self.engine.enable_auto_multilingual, args=(True,), daemon=True).start()

    def _is_lang(self, lang_code: str):
        return lambda _item: (not self.engine.cfg.auto_multilingual) and (self.engine.cfg.language == lang_code)

    def _is_auto_lang(self, _item) -> bool:
        return bool(self.engine.cfg.auto_multilingual)

    def _open_file(self, path) -> None:
        try:
            if path.exists():
                os.startfile(str(path))  # type: ignore[attr-defined]
        except Exception as exc:
            logger.warning("Gagal membuka %s: %s", path, exc)

    def _on_quit(self, icon, _item) -> None:
        logger.info("Keluar diminta dari system tray.")
        threading.Thread(target=self.engine.stop, daemon=True).start()
        icon.stop()

    def request_quit(self) -> None:
        if self._icon is not None:
            threading.Thread(target=self._stop_icon, daemon=True).start()

    def _stop_icon(self) -> None:
        self.engine.stop()
        if self._icon is not None:
            self._icon.stop()

    def update_state(self, state: AssistantState, detail: str = "") -> None:
        self._current_state = state
        self._current_detail = detail
        if self._icon is None:
            return
        try:
            self._icon.icon = self._icons.get(state, self._icons[AssistantState.IDLE])
            label = STATE_LABELS.get(state, "Siaga")
            tooltip = f"Asisten Suara - {label}"
            if detail:
                tooltip = f"{tooltip}: {detail[:50]}"
            self._icon.title = tooltip[:120]
            self._icon.update_menu()
        except Exception:
            pass

    def run(self) -> None:
        lang_menu = pystray.Menu(
            pystray.MenuItem(
                "Otomatis (ID / EN / JP)",
                self._on_auto_multilingual,
                checked=self._is_auto_lang,
                radio=True,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Bahasa Indonesia (id-ID)",
                self._make_lang_handler("id-ID"),
                checked=self._is_lang("id-ID"),
                radio=True,
            ),
            pystray.MenuItem(
                "English (en-US)",
                self._make_lang_handler("en-US"),
                checked=self._is_lang("en-US"),
                radio=True,
            ),
            pystray.MenuItem(
                "日本語 / Japanese (ja-JP)",
                self._make_lang_handler("ja-JP"),
                checked=self._is_lang("ja-JP"),
                radio=True,
            ),
        )

        menu = pystray.Menu(
            pystray.MenuItem(self._status_text, None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Dengarkan Sekarang", self._on_listen_now, default=True),
            pystray.MenuItem(self._dictation_text, self._on_toggle_dictation),
            pystray.MenuItem(self._pause_text, self._on_toggle_pause),
            pystray.MenuItem("Bahasa", lang_menu),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Buka Pengaturan (config.json)", lambda icon, item: self._open_file(CONFIG_PATH)),
            pystray.MenuItem("Buka API Key (.env)", lambda icon, item: self._open_file(ENV_PATH)),
            pystray.MenuItem("Buka Log Aktivitas", lambda icon, item: self._open_file(LOG_FILE)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Keluar", self._on_quit),
        )

        self._icon = pystray.Icon(
            "asisten_suara_id",
            self._icons[self._current_state],
            "Asisten Suara Bahasa Indonesia",
            menu,
        )
        self._icon.run()
