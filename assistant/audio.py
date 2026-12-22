"""Output audio: nada chime (winsound) dan TTS Bahasa Indonesia (edge-tts + pyttsx3)."""

from __future__ import annotations

import asyncio
import logging
import os
import tempfile
import threading
import time
import winsound
from typing import Optional

from assistant.config import TTSConfig

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

logger = logging.getLogger(__name__)


class SpeechOutput:
    """Mengelola suara balasan asisten (bisa dihentikan kapan saja)."""

    def __init__(self, tts_config: TTSConfig, play_chimes: bool = True, language: str = "id-ID") -> None:
        self.cfg = tts_config
        self.play_chimes = play_chimes
        self.language = language
        self._speaking_event = threading.Event()
        self._stop_requested = threading.Event()
        self._lock = threading.Lock()
        self._mixer_ready = False
        self._pygame = None

    def set_language(self, language: str, edge_voice: str) -> None:
        self.language = language
        self.cfg.edge_voice = edge_voice

    @property
    def is_speaking(self) -> bool:
        return self._speaking_event.is_set()

    def _ensure_mixer(self) -> bool:
        if self._mixer_ready:
            return True
        try:
            import pygame

            pygame.mixer.init()
            self._pygame = pygame
            self._mixer_ready = True
            return True
        except Exception as exc:
            logger.warning("Gagal inisialisasi pygame mixer: %s", exc)
            return False

    def chime(self, kind: str = "wake") -> None:
        """Memainkan bunyi notifikasi singkat di thread terpisah."""
        if not self.play_chimes:
            return

        def _play() -> None:
            try:
                if kind == "wake":
                    winsound.Beep(880, 90)
                    winsound.Beep(1175, 110)
                elif kind == "done":
                    winsound.Beep(988, 70)
                elif kind == "error":
                    winsound.Beep(360, 160)
                elif kind == "pause":
                    winsound.Beep(587, 90)
                    winsound.Beep(440, 110)
            except Exception:
                pass

        threading.Thread(target=_play, daemon=True).start()

    def stop(self) -> None:
        """Menghentikan suara TTS yang sedang diputar."""
        self._stop_requested.set()
        try:
            if self._mixer_ready and self._pygame is not None:
                self._pygame.mixer.music.stop()
        except Exception:
            pass

    def speak(
        self,
        text: str,
        block: bool = True,
        voice: Optional[str] = None,
        language: Optional[str] = None,
    ) -> None:
        """Membacakan teks (bisa override suara/bahasa untuk satu giliran)."""
        clean = (text or "").strip()
        if not clean:
            return

        if not block:
            threading.Thread(
                target=self.speak,
                args=(clean, True, voice, language),
                daemon=True,
            ).start()
            return

        with self._lock:
            self._stop_requested.clear()
            self._speaking_event.set()
            try:
                spoken = False
                if self.cfg.engine.lower() == "edge":
                    spoken = self._speak_edge(clean, voice=voice)
                if not spoken and not self._stop_requested.is_set():
                    self._speak_pyttsx3(clean, language=language)
            finally:
                # Beri jeda tipis agar mic tidak langsung menangkap gema akhir kalimat
                time.sleep(0.18)
                self._speaking_event.clear()

    def _speak_edge(self, text: str, voice: Optional[str] = None) -> bool:
        tmp_path: Optional[str] = None
        try:
            import edge_tts

            if not self._ensure_mixer():
                return False

            fd, tmp_path = tempfile.mkstemp(suffix=".mp3", prefix="asisten_tts_")
            os.close(fd)
            target_voice = voice or self.cfg.edge_voice

            async def _generate() -> None:
                communicate = edge_tts.Communicate(
                    text=text,
                    voice=target_voice,
                    rate=self.cfg.edge_rate,
                )
                await communicate.save(tmp_path)

            asyncio.run(_generate())

            if self._stop_requested.is_set():
                return True

            self._pygame.mixer.music.load(tmp_path)
            self._pygame.mixer.music.play()
            while self._pygame.mixer.music.get_busy():
                if self._stop_requested.is_set():
                    self._pygame.mixer.music.stop()
                    break
                time.sleep(0.05)
            # Lepas file handle supaya bisa dihapus bersih di Windows
            try:
                self._pygame.mixer.music.unload()
            except Exception:
                pass
            return True
        except Exception as exc:
            logger.warning("edge-tts gagal, beralih ke suara offline: %s", exc)
            return False
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def _speak_pyttsx3(self, text: str, language: Optional[str] = None) -> None:
        try:
            import comtypes
            import pyttsx3

            comtypes.CoInitialize()
            engine = pyttsx3.init()
            engine.setProperty("rate", self.cfg.fallback_rate)
            from assistant.languages import get_language_profile

            hints = get_language_profile(language or self.language).fallback_hints
            # Pilih suara sesuai bahasa aktif jika tersedia di Windows
            for voice in engine.getProperty("voices") or []:
                vid = (voice.id or "").lower()
                vname = (voice.name or "").lower()
                if any(h in vid or h in vname for h in hints):
                    engine.setProperty("voice", voice.id)
                    break
            engine.say(text)
            engine.runAndWait()
            engine.stop()
        except Exception as exc:
            logger.warning("pyttsx3 fallback gagal: %s", exc)
