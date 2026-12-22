"""Entry point Asisten Suara Windows (Bahasa Indonesia, Hybrid Local + SumoPod AI)."""

from __future__ import annotations

import ctypes
import datetime
import json
import logging
import sys
from pathlib import Path

from assistant.config import LOGS_DIR, load_config
from assistant.engine import AssistantState, VoiceAssistantEngine
from assistant.logger import setup_logging
from assistant.overlay import StatusOverlay
from assistant.tray import TrayApp

MUTEX_NAME = "Global\\AsistenSuaraWindowsID_SingleInstance"
STATUS_FILE: Path = LOGS_DIR / "status.json"


def _write_status(running: bool, state: str = "", detail: str = "", model: str = "", llm_active: bool = False) -> None:
    try:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        payload = {
            "running": running,
            "pid": __import__("os").getpid() if running else None,
            "state": state,
            "detail": detail,
            "model": model,
            "llm_active": llm_active,
            "updated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        STATUS_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def _show_already_running_popup() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.user32.MessageBoxW(
            0,
            "Asisten Suara sudah aktif berjalan di latar belakang.\n\n"
            "Cek ikon mikrofon di pojok kanan bawah taskbar (system tray), "
            "atau jalankan status.bat untuk melihat detail status.",
            "Asisten Suara - Sudah Aktif",
            0x40,  # MB_ICONINFORMATION
        )
    except Exception:
        pass


def acquire_single_instance_lock() -> int | None:
    """Mencegah asisten berjalan ganda di Windows."""
    if sys.platform != "win32":
        return 1
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    ERROR_ALREADY_EXISTS = 183
    if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        return None
    return handle


def main() -> int:
    setup_logging()
    logger = logging.getLogger("main")

    mutex = acquire_single_instance_lock()
    if mutex is None:
        logger.info("Asisten suara sudah berjalan di latar belakang.")
        _show_already_running_popup()
        return 0

    config = load_config()
    llm_active = config.llm.enabled and bool(config.llm.api_key)
    logger.info(
        "Memulai %s (wake_words=%s, llm_aktif=%s, model=%s)",
        config.assistant_name,
        config.wake_words,
        llm_active,
        config.llm.model,
    )
    _write_status(True, "starting", "Memulai asisten...", config.llm.model, llm_active)

    overlay = StatusOverlay(enabled=config.ui.show_overlay)
    tray_holder: dict[str, TrayApp] = {}

    def on_state_change(state: AssistantState, detail: str) -> None:
        _write_status(True, state.value, detail, config.llm.model, llm_active)
        overlay.update(state, detail)
        tray = tray_holder.get("app")
        if tray is not None:
            tray.update_state(state, detail)

    def on_quit_request() -> None:
        tray = tray_holder.get("app")
        if tray is not None:
            tray.request_quit()

    engine = VoiceAssistantEngine(
        config=config,
        on_state_change=on_state_change,
        on_quit_request=on_quit_request,
    )
    tray = TrayApp(engine)
    tray_holder["app"] = tray

    overlay.start()
    engine.start()

    try:
        # pystray berjalan di main thread
        tray.run()
    except KeyboardInterrupt:
        logger.info("Dihentikan oleh pengguna.")
    finally:
        engine.stop()
        overlay.stop()
        _write_status(False, "stopped", "Asisten tidak aktif", config.llm.model, llm_active)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
