"""Overlay mini non-intrusif di pojok kanan bawah untuk status suara."""

from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Tuple

from assistant.engine import AssistantState

logger = logging.getLogger(__name__)

STATE_STYLE = {
    AssistantState.IDLE: ("#22c55e", "Siaga"),
    AssistantState.LISTENING: ("#3b82f6", "Mendengarkan..."),
    AssistantState.PROCESSING: ("#f59e0b", "Memproses..."),
    AssistantState.DICTATION: ("#a855f7", "Mode Dikte"),
    AssistantState.CONFIRM: ("#ef4444", "Konfirmasi"),
    AssistantState.PAUSED: ("#64748b", "Dijeda"),
}


class StatusOverlay:
    """Jendela pil kecil tanpa fokus yang otomatis muncul saat asisten bekerja."""

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self._queue: "queue.Queue[Tuple[AssistantState, str] | None]" = queue.Queue()
        self._thread: threading.Thread | None = None
        self._hide_after = 0.0

    def start(self) -> None:
        if not self.enabled or (self._thread and self._thread.is_alive()):
            return
        self._thread = threading.Thread(target=self._run_tk, name="StatusOverlay", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._queue.put(None)

    def update(self, state: AssistantState, detail: str = "") -> None:
        if not self.enabled:
            return
        self._queue.put((state, detail))

    def _run_tk(self) -> None:
        try:
            import tkinter as tk

            root = tk.Tk()
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            root.attributes("-alpha", 0.92)
            root.configure(bg="#111827")

            container = tk.Frame(root, bg="#111827", padx=12, pady=8, highlightthickness=1, highlightbackground="#334155")
            container.pack(fill="both", expand=True)

            dot = tk.Canvas(container, width=12, height=12, bg="#111827", highlightthickness=0)
            dot.pack(side="left", padx=(0, 8))
            oval = dot.create_oval(1, 1, 11, 11, fill="#22c55e", outline="")

            text_frame = tk.Frame(container, bg="#111827")
            text_frame.pack(side="left", fill="x")

            title_var = tk.StringVar(value="Siaga")
            detail_var = tk.StringVar(value="")

            title_lbl = tk.Label(
                text_frame,
                textvariable=title_var,
                fg="#f8fafc",
                bg="#111827",
                font=("Segoe UI", 9, "bold"),
                anchor="w",
            )
            title_lbl.pack(fill="x")

            detail_lbl = tk.Label(
                text_frame,
                textvariable=detail_var,
                fg="#cbd5e1",
                bg="#111827",
                font=("Segoe UI", 8),
                anchor="w",
                wraplength=280,
                justify="left",
            )
            detail_lbl.pack(fill="x")

            visible = False

            def position_window() -> None:
                root.update_idletasks()
                w = max(170, root.winfo_reqwidth())
                h = max(44, root.winfo_reqheight())
                sw = root.winfo_screenwidth()
                sh = root.winfo_screenheight()
                x = sw - w - 20
                y = sh - h - 60
                root.geometry(f"{w}x{h}+{x}+{y}")

            root.withdraw()

            def poll() -> None:
                nonlocal visible
                try:
                    while True:
                        item = self._queue.get_nowait()
                        if item is None:
                            root.destroy()
                            return
                        state, detail = item
                        color, label = STATE_STYLE.get(state, ("#22c55e", "Siaga"))
                        dot.itemconfig(oval, fill=color)
                        title_var.set(f"Asisten • {label}")
                        short_detail = (detail or "").strip()
                        if len(short_detail) > 90:
                            short_detail = short_detail[:87] + "..."
                        detail_var.set(short_detail)
                        if short_detail:
                            detail_lbl.pack(fill="x")
                        else:
                            detail_lbl.pack_forget()

                        root.deiconify()
                        position_window()
                        visible = True

                        if state in (AssistantState.LISTENING, AssistantState.PROCESSING, AssistantState.DICTATION, AssistantState.CONFIRM):
                            # Tetap tampil selama aktif
                            self._hide_after = 0.0
                        else:
                            # Sembunyikan otomatis setelah beberapa detik
                            self._hide_after = time.monotonic() + 3.2
                except queue.Empty:
                    pass

                if visible and self._hide_after > 0 and time.monotonic() >= self._hide_after:
                    root.withdraw()
                    visible = False
                    self._hide_after = 0.0

                root.after(90, poll)

            root.after(90, poll)
            root.mainloop()
        except Exception as exc:
            logger.debug("Overlay status dinonaktifkan: %s", exc)
