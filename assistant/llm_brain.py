"""Otak AI Hybrid berbasis SumoPod (OpenAI-compatible API) dengan tool calling."""

from __future__ import annotations

import json
import logging
from typing import Any, Callable, Dict, List, Tuple

from actions import input_ctrl, system as sys_act
from actions.apps import AppLauncher
from actions.files import FileManager
from assistant.config import LLMConfig
from assistant.languages import get_language_profile

logger = logging.getLogger(__name__)


def _tool_spec(
    name: str,
    description: str,
    properties: Dict[str, Any],
    required: List[str] | None = None,
) -> Dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required or [],
            },
        },
    }


class SumoPodBrain:
    """Wrapper API OpenAI-compatible SumoPod dengan tool-calling ke aksi komputer."""

    def __init__(
        self,
        llm_cfg: LLMConfig,
        apps: AppLauncher,
        files: FileManager,
        on_pending_power_or_delete=None,
        language: str = "id-ID",
    ) -> None:
        self.cfg = llm_cfg
        self.apps = apps
        self.files = files
        self.on_pending_confirmation = on_pending_power_or_delete
        self.language = language
        self._client = None
        self._history: List[Dict[str, Any]] = []
        self._tool_schemas, self._tool_handlers = self._build_tools()

    def set_language(self, language: str) -> None:
        self.language = language
        self.reset_history()

    @property
    def is_available(self) -> bool:
        return bool(self.cfg.enabled and self.cfg.api_key and self.cfg.base_url and self.cfg.model)

    def _build_tools(self) -> Tuple[List[Dict[str, Any]], Dict[str, Callable[..., str]]]:
        apps = self.apps
        files = self.files

        handlers: Dict[str, Callable[..., str]] = {
            "open_app": lambda app_name: apps.open_app(app_name)[1],
            "open_apps": lambda app_names: apps.open_apps(list(app_names))[1],
            "close_app": lambda app_name: apps.close_app(app_name)[1],
            "close_apps": lambda app_names: apps.close_apps(list(app_names))[1],
            "open_website": lambda site: apps.open_website(site)[1],
            "search_google": lambda query: apps.search_google(query)[1],
            "search_youtube": lambda query: apps.search_youtube(query)[1],
            "set_volume": lambda percent: sys_act.set_volume(int(percent))[1],
            "change_volume": lambda delta: sys_act.change_volume(int(delta))[1],
            "set_mute": lambda muted: sys_act.set_mute(bool(muted))[1],
            "set_brightness": lambda percent: sys_act.set_brightness(int(percent))[1],
            "take_screenshot": lambda: sys_act.take_screenshot()[1],
            "lock_screen": lambda: sys_act.lock_screen()[1],
            "get_system_info": lambda: (
                f"{sys_act.get_time_string()} {sys_act.get_date_string()} {sys_act.get_system_status()}"
            ),
            "type_text": lambda text: input_ctrl.type_text(str(text))[1],
            "scroll_screen": lambda direction, amount=500: input_ctrl.mouse_scroll(str(direction), int(amount))[1],
            "mouse_click": lambda button="left", clicks=1: input_ctrl.mouse_click(str(button), int(clicks))[1],
            "window_action": lambda action: input_ctrl.run_window_action(str(action))[1],
            "open_folder": lambda location: files.open_folder(str(location))[1],
            "search_files": lambda query, location="": files.search_files(str(query), location or None)[1],
            "create_folder": lambda name, location="desktop": files.create_folder(str(name), str(location))[1],
            "rename_item": lambda old_name, new_name: files.rename_item(str(old_name), str(new_name))[1],
            "move_item": lambda item_name, dest_location: files.move_item(str(item_name), str(dest_location))[1],
        }

        schemas = [
            _tool_spec(
                "open_app",
                "Membuka satu aplikasi desktop Windows berdasarkan nama.",
                {"app_name": {"type": "string", "description": "Nama aplikasi, mis. chrome, notepad, kalkulator."}},
                ["app_name"],
            ),
            _tool_spec(
                "open_apps",
                "Membuka banyak aplikasi atau website sekaligus dalam satu panggilan.",
                {
                    "app_names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Daftar nama aplikasi atau situs, mis. ['chrome', 'vscode', 'spotify'].",
                    }
                },
                ["app_names"],
            ),
            _tool_spec(
                "close_app",
                "Menutup satu aplikasi desktop Windows yang sedang berjalan.",
                {"app_name": {"type": "string", "description": "Nama aplikasi yang ingin ditutup."}},
                ["app_name"],
            ),
            _tool_spec(
                "close_apps",
                "Menutup banyak aplikasi desktop Windows sekaligus.",
                {
                    "app_names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Daftar nama aplikasi yang ingin ditutup.",
                    }
                },
                ["app_names"],
            ),
            _tool_spec(
                "open_website",
                "Membuka situs web atau URL di browser default.",
                {"site": {"type": "string", "description": "Nama situs atau URL."}},
                ["site"],
            ),
            _tool_spec(
                "search_google",
                "Mencari informasi di Google melalui browser.",
                {"query": {"type": "string", "description": "Kata kunci pencarian."}},
                ["query"],
            ),
            _tool_spec(
                "search_youtube",
                "Mencari video atau musik di YouTube melalui browser.",
                {"query": {"type": "string", "description": "Kata kunci pencarian YouTube."}},
                ["query"],
            ),
            _tool_spec(
                "set_volume",
                "Mengatur volume utama komputer (0 sampai 100).",
                {"percent": {"type": "integer", "description": "Nilai volume 0-100."}},
                ["percent"],
            ),
            _tool_spec(
                "change_volume",
                "Menambah (positif) atau mengurangi (negatif) volume komputer.",
                {"delta": {"type": "integer", "description": "Perubahan volume, mis. 15 atau -15."}},
                ["delta"],
            ),
            _tool_spec(
                "set_mute",
                "Membisukan (true) atau mengaktifkan kembali (false) suara komputer.",
                {"muted": {"type": "boolean"}},
                ["muted"],
            ),
            _tool_spec(
                "set_brightness",
                "Mengatur kecerahan layar (0 sampai 100).",
                {"percent": {"type": "integer", "description": "Nilai kecerahan 0-100."}},
                ["percent"],
            ),
            _tool_spec(
                "take_screenshot",
                "Mengambil tangkapan layar dan menyimpannya ke folder Pictures/Screenshots.",
                {},
            ),
            _tool_spec(
                "lock_screen",
                "Mengunci layar komputer.",
                {},
            ),
            _tool_spec(
                "get_system_info",
                "Mendapatkan informasi waktu, tanggal, baterai, CPU, RAM, dan penyimpanan.",
                {},
            ),
            _tool_spec(
                "type_text",
                "Mengetik teks ke jendela yang sedang aktif.",
                {"text": {"type": "string"}},
                ["text"],
            ),
            _tool_spec(
                "scroll_screen",
                "Menggulir layar ke 'up' (atas) atau 'down' (bawah).",
                {
                    "direction": {"type": "string", "enum": ["up", "down"]},
                    "amount": {"type": "integer", "default": 500},
                },
                ["direction"],
            ),
            _tool_spec(
                "mouse_click",
                "Melakukan klik mouse.",
                {
                    "button": {"type": "string", "enum": ["left", "right", "middle"], "default": "left"},
                    "clicks": {"type": "integer", "default": 1},
                },
            ),
            _tool_spec(
                "window_action",
                "Menjalankan pintasan jendela atau edit.",
                {
                    "action": {
                        "type": "string",
                        "enum": [
                            "switch", "minimize", "maximize", "show_desktop", "close_window",
                            "new_tab", "close_tab", "next_tab", "prev_tab", "refresh",
                            "copy", "paste", "cut", "select_all", "undo", "redo",
                            "save", "find", "enter", "escape",
                        ],
                    }
                },
                ["action"],
            ),
            _tool_spec(
                "open_folder",
                "Membuka folder umum seperti Desktop, Downloads, Documents, Pictures, Music, Videos.",
                {"location": {"type": "string"}},
                ["location"],
            ),
            _tool_spec(
                "search_files",
                "Mencari file atau folder di direktori pengguna.",
                {
                    "query": {"type": "string"},
                    "location": {"type": "string", "default": ""},
                },
                ["query"],
            ),
            _tool_spec(
                "create_folder",
                "Membuat folder baru di lokasi tertentu (default: desktop).",
                {
                    "name": {"type": "string"},
                    "location": {"type": "string", "default": "desktop"},
                },
                ["name"],
            ),
            _tool_spec(
                "rename_item",
                "Mengganti nama file atau folder.",
                {
                    "old_name": {"type": "string"},
                    "new_name": {"type": "string"},
                },
                ["old_name", "new_name"],
            ),
            _tool_spec(
                "move_item",
                "Memindahkan file atau folder ke folder tujuan.",
                {
                    "item_name": {"type": "string"},
                    "dest_location": {"type": "string"},
                },
                ["item_name", "dest_location"],
            ),
        ]

        return schemas, handlers

    def _ensure_client(self):
        if self._client is not None:
            return self._client
        from openai import OpenAI

        self._client = OpenAI(
            api_key=self.cfg.api_key,
            base_url=self.cfg.base_url,
            timeout=25.0,
        )
        return self._client

    def reset_history(self) -> None:
        self._history.clear()

    def _trim_history(self) -> None:
        max_msgs = max(2, int(self.cfg.max_history_turns) * 2)
        if len(self._history) > max_msgs:
            self._history = self._history[-max_msgs:]

    def _execute_tool(self, name: str, raw_args: str) -> str:
        handler = self._tool_handlers.get(name)
        if handler is None:
            return f"Tool {name} tidak tersedia."
        try:
            args = json.loads(raw_args) if raw_args else {}
            if not isinstance(args, dict):
                args = {}
            logger.info("Menjalankan tool SumoPod: %s(%s)", name, args)
            return str(handler(**args))
        except Exception as exc:
            logger.warning("Gagal menjalankan tool %s: %s", name, exc)
            return f"Gagal menjalankan {name}: {exc}"

    def _clean_reply(self, text: str) -> str:
        cleaned = (text or "").replace("**", "").replace("*", "").replace("#", "").strip()
        return cleaned if cleaned else "Perintah sudah dijalankan."

    def ask(self, user_text: str) -> Tuple[bool, str]:
        """Mengirim perintah bebas atau pertanyaan ke API SumoPod."""
        if not self.is_available:
            return (
                False,
                "Maaf, perintah itu belum saya kenali. Isi SUMOPOD_API_KEY di file dot env agar saya bisa memahami kalimat bebas.",
            )

        try:
            client = self._ensure_client()
            system_prompt = get_language_profile(self.language).system_instruction
            messages: List[Dict[str, Any]] = [
                {"role": "system", "content": system_prompt},
                *self._history,
                {"role": "user", "content": user_text},
            ]

            use_tools = True
            final_text = ""

            for _ in range(4):
                kwargs: Dict[str, Any] = {
                    "model": self.cfg.model,
                    "messages": messages,
                    "temperature": 0.4,
                }
                if use_tools:
                    kwargs["tools"] = self._tool_schemas
                    kwargs["tool_choice"] = "auto"

                try:
                    response = client.chat.completions.create(**kwargs)
                except Exception as exc:
                    err_lower = str(exc).lower()
                    # Sebagian model di SumoPod mungkin tidak mendukung parameter tools
                    if use_tools and ("tool" in err_lower or "function" in err_lower or "unsupported" in err_lower):
                        logger.info("Model %s tidak mendukung tools, retry tanpa tools.", self.cfg.model)
                        use_tools = False
                        continue
                    raise

                message = response.choices[0].message
                tool_calls = getattr(message, "tool_calls", None) or []

                if not tool_calls:
                    final_text = self._clean_reply(message.content or "")
                    break

                messages.append(
                    {
                        "role": "assistant",
                        "content": message.content or "",
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.function.name,
                                    "arguments": tc.function.arguments or "{}",
                                },
                            }
                            for tc in tool_calls
                        ],
                    }
                )

                for tc in tool_calls:
                    result = self._execute_tool(tc.function.name, tc.function.arguments or "{}")
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": result,
                        }
                    )

            if not final_text:
                final_text = "Perintah sudah dijalankan."

            self._history.append({"role": "user", "content": user_text})
            self._history.append({"role": "assistant", "content": final_text})
            self._trim_history()
            return True, final_text

        except Exception as exc:
            logger.warning("SumoPod API error (%s): %s", self.cfg.model, exc)
            return False, "Maaf, saya sedang kesulitan terhubung ke layanan AI SumoPod."


# Alias agar kode lama tetap kompatibel bila diimpor
GeminiBrain = SumoPodBrain
