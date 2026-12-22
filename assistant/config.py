"""Pemuat konfigurasi dari config.json dan .env."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config.json"
ENV_PATH = BASE_DIR / ".env"
LOGS_DIR = BASE_DIR / "logs"
LOG_FILE = LOGS_DIR / "assistant.log"


@dataclass
class AudioConfig:
    sample_rate: int = 16000
    chunk_ms: int = 100
    min_energy_threshold: float = 280.0
    energy_multiplier: float = 2.4
    pre_roll_ms: int = 400
    silence_timeout_idle: float = 0.75
    silence_timeout_command: float = 1.15
    silence_timeout_dictation: float = 1.4
    max_phrase_seconds: float = 12.0
    input_device: Optional[int] = None
    play_chimes: bool = True


@dataclass
class TTSConfig:
    engine: str = "edge"
    edge_voice: str = "id-ID-GadisNeural"
    edge_rate: str = "+5%"
    fallback_rate: int = 175


@dataclass
class LLMConfig:
    enabled: bool = True
    provider: str = "sumopod"
    base_url: str = "https://ai.sumopod.com/v1"
    model: str = "gpt-4o-mini"
    api_key: str = ""
    max_history_turns: int = 6


@dataclass
class UIConfig:
    show_overlay: bool = True
    start_paused: bool = False


@dataclass
class AppConfig:
    assistant_name: str = "Asisten"
    language: str = "id-ID"
    auto_multilingual: bool = True
    supported_languages: List[str] = field(default_factory=lambda: ["id-ID", "en-US", "ja-JP"])
    require_wake_word: bool = False
    wake_words: List[str] = field(
        default_factory=lambda: [
            "halo asisten",
            "hai asisten",
            "hey asisten",
            "oke asisten",
            "asisten",
        ]
    )
    follow_up_window_seconds: float = 8.0
    confirmation_timeout_seconds: float = 15.0
    audio: AudioConfig = field(default_factory=AudioConfig)
    tts: TTSConfig = field(default_factory=TTSConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    ui: UIConfig = field(default_factory=UIConfig)
    custom_apps: Dict[str, str] = field(default_factory=dict)
    custom_websites: Dict[str, str] = field(default_factory=dict)


def _merge_dataclass(cls, data: Dict[str, Any]):
    valid_fields = cls.__dataclass_fields__.keys()
    filtered = {k: v for k, v in data.items() if k in valid_fields}
    return cls(**filtered)


def load_config(config_path: Path = CONFIG_PATH, env_path: Path = ENV_PATH) -> AppConfig:
    if env_path.exists():
        load_dotenv(env_path, override=False)

    raw: Dict[str, Any] = {}
    if config_path.exists():
        with config_path.open("r", encoding="utf-8") as f:
            raw = json.load(f)

    audio = _merge_dataclass(AudioConfig, raw.get("audio", {}))
    tts = _merge_dataclass(TTSConfig, raw.get("tts", {}))
    llm_raw = dict(raw.get("llm", {}))
    llm_raw["api_key"] = os.environ.get("SUMOPOD_API_KEY", "").strip()
    env_base_url = os.environ.get("SUMOPOD_BASE_URL", "").strip()
    if env_base_url:
        llm_raw["base_url"] = env_base_url
    env_model = os.environ.get("SUMOPOD_MODEL", "").strip()
    if env_model:
        llm_raw["model"] = env_model
    llm = _merge_dataclass(LLMConfig, llm_raw)
    ui = _merge_dataclass(UIConfig, raw.get("ui", {}))

    return AppConfig(
        assistant_name=str(raw.get("assistant_name", "Asisten")),
        language=str(raw.get("language", "id-ID")),
        auto_multilingual=bool(raw.get("auto_multilingual", True)),
        supported_languages=[
            str(l).strip() for l in raw.get("supported_languages", ["id-ID", "en-US", "ja-JP"]) if str(l).strip()
        ],
        require_wake_word=bool(raw.get("require_wake_word", False)),
        wake_words=[w.lower().strip() for w in raw.get("wake_words", AppConfig().wake_words) if w.strip()],
        follow_up_window_seconds=float(raw.get("follow_up_window_seconds", 8.0)),
        confirmation_timeout_seconds=float(raw.get("confirmation_timeout_seconds", 15.0)),
        audio=audio,
        tts=tts,
        llm=llm,
        ui=ui,
        custom_apps=dict(raw.get("custom_apps", {})),
        custom_websites=dict(raw.get("custom_websites", {})),
    )
