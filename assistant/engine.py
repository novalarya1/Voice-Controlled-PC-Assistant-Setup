"""Mesin utama (state machine) asisten suara hybrid Bahasa Indonesia."""

from __future__ import annotations

import logging
import re
import threading
import time
from enum import Enum
from typing import Callable, Optional

from actions.apps import AppLauncher
from actions.files import FileManager
from assistant.audio import SpeechOutput
from assistant.config import AppConfig
from assistant.languages import get_language_profile
from assistant.listener import VoiceListener, extract_wake_word, normalize_text
from assistant.llm_brain import SumoPodBrain
from assistant.local_router import LocalCommandRouter, PendingConfirmation

logger = logging.getLogger(__name__)


class AssistantState(str, Enum):
    IDLE = "idle"          # Siaga menunggu wake word
    LISTENING = "listening"  # Mendengarkan perintah langsung
    PROCESSING = "processing"  # Memproses / menjalankan aksi
    DICTATION = "dictation"    # Mode dikte teks berkelanjutan
    CONFIRM = "confirm"        # Menunggu konfirmasi ya / batal
    PAUSED = "paused"          # Dijeda oleh pengguna


_YES_PATTERN = re.compile(
    r"^(?:ya|iya|yup|oke|ok|lanjut|lanjutkan|benar|betul|setuju|konfirmasi|silakan|"
    r"yes|yeah|sure|proceed|confirm|"
    r"はい|ええ|オッケー|ok)(?:\s+.*)?$",
    re.IGNORECASE,
)
_NO_PATTERN = re.compile(
    r"^(?:tidak|nggak|enggak|batal|batalkan|jangan|stop|berhenti|cancel|"
    r"no|nope|abort|"
    r"いいえ|キャンセル|やめて)(?:\s+.*)?$",
    re.IGNORECASE,
)


class VoiceAssistantEngine:
    """Mengorkestrasi mikrofon, wake word, TTS, router lokal, dan Gemini AI."""

    def __init__(
        self,
        config: AppConfig,
        on_state_change: Optional[Callable[[AssistantState, str], None]] = None,
        on_quit_request: Optional[Callable[[], None]] = None,
    ) -> None:
        self.cfg = config
        self.on_state_change = on_state_change or (lambda state, detail: None)
        self.on_quit_request = on_quit_request or (lambda: None)

        self.apps = AppLauncher(config.custom_apps, config.custom_websites)
        self.files = FileManager()
        self.router = LocalCommandRouter(self.apps, self.files)
        self.llm = SumoPodBrain(config.llm, self.apps, self.files, language=config.language)
        self.speaker = SpeechOutput(config.tts, play_chimes=config.audio.play_chimes, language=config.language)
        self.listener = VoiceListener(
            config.audio,
            language=config.language,
            is_muted_fn=self._is_mic_muted,
        )

        self.state: AssistantState = (
            AssistantState.PAUSED if config.ui.start_paused else AssistantState.IDLE
        )
        self._state_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._pending_confirmation: Optional[PendingConfirmation] = None
        self._pending_quit = False
        self._confirm_deadline = 0.0
        self._follow_up_deadline = 0.0
        self._manual_trigger_event = threading.Event()

    def _is_mic_muted(self) -> bool:
        return self.state == AssistantState.PAUSED or self.speaker.is_speaking

    def _set_state(self, new_state: AssistantState, detail: str = "") -> None:
        with self._state_lock:
            self.state = new_state
        try:
            self.on_state_change(new_state, detail)
        except Exception:
            pass

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="VoiceEngineLoop", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self.speaker.stop()
        self.listener.stop()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def toggle_pause(self) -> bool:
        """Mengubah status jeda / aktif. Mengembalikan True jika sekarang dijeda."""
        if self.state == AssistantState.PAUSED:
            self._set_state(AssistantState.IDLE, "Siaga - katakan 'Halo Asisten'")
            self.listener.flush()
            self.speaker.chime("wake")
            return False
        self._pending_confirmation = None
        self._pending_quit = False
        self._follow_up_deadline = 0.0
        self.speaker.stop()
        self._set_state(AssistantState.PAUSED, "Dijeda")
        self.speaker.chime("pause")
        return True

    def trigger_listen_now(self) -> None:
        """Memicu mode mendengarkan perintah secara manual dari system tray."""
        self.speaker.stop()
        if self.state == AssistantState.PAUSED:
            self._set_state(AssistantState.IDLE, "")
        self._follow_up_deadline = time.monotonic() + max(10.0, self.cfg.follow_up_window_seconds)
        self._manual_trigger_event.set()
        self.speaker.chime("wake")
        self._set_state(AssistantState.LISTENING, "Mendengarkan perintah...")

    def toggle_dictation(self) -> bool:
        """Mengaktifkan / menonaktifkan mode dikte dari menu tray."""
        self.speaker.stop()
        if self.state == AssistantState.DICTATION:
            self._set_state(AssistantState.IDLE, "Mode dikte selesai")
            self.speaker.speak("Mode dikte selesai.", block=False)
            return False
        self._set_state(AssistantState.DICTATION, "Mode Dikte aktif")
        self.speaker.chime("wake")
        self.speaker.speak("Mode dikte aktif.", block=False)
        return True

    def set_language(self, lang_code: str, announce: bool = True, lock_single: bool = True) -> None:
        """Mengganti bahasa aktif (id-ID / en-US / ja-JP) secara langsung."""
        profile = get_language_profile(lang_code)
        self.cfg.language = profile.code
        if lock_single:
            self.cfg.auto_multilingual = False
        self.listener.language = profile.code
        self.speaker.set_language(profile.code, profile.edge_voice)
        self.llm.set_language(profile.code)
        mode_tag = "Auto ID/EN/JP" if self.cfg.auto_multilingual else profile.label
        logger.info("Bahasa diganti ke %s (voice=%s, auto=%s)", profile.label, profile.edge_voice, self.cfg.auto_multilingual)
        self._set_state(AssistantState.IDLE, mode_tag)
        if announce:
            self.speaker.speak(profile.switched_reply, block=True, voice=profile.edge_voice, language=profile.code)
            self.listener.flush()

    def enable_auto_multilingual(self, announce: bool = True) -> None:
        """Mengaktifkan mode multi-bahasa otomatis (ID / EN / JP) tanpa ganti manual."""
        self.cfg.auto_multilingual = True
        profile = get_language_profile(self.cfg.language)
        logger.info("Mode multi-bahasa otomatis aktif (%s)", ", ".join(self.cfg.supported_languages))
        self._set_state(AssistantState.IDLE, "Auto (ID / EN / JP)")
        if announce:
            self.speaker.speak(
                "Mode multi bahasa aktif. Anda bisa langsung bicara Bahasa Indonesia, Inggris, atau Jepang.",
                block=True,
                voice=profile.edge_voice,
                language=profile.code,
            )
            self.listener.flush()

    def _run_loop(self) -> None:
        # Pra-indeks pintasan Start Menu di latar belakang supaya buka aplikasi cepat
        threading.Thread(target=self.apps._scan_start_menu, daemon=True).start()

        try:
            self.listener.start()
        except Exception as exc:
            logger.error("Gagal membuka mikrofon: %s", exc)
            self._set_state(AssistantState.PAUSED, f"Mikrofon gagal: {exc}")
            return

        if self.state == AssistantState.PAUSED:
            self._set_state(AssistantState.PAUSED, "Dijeda")
        else:
            idle_label = (
                f"Siaga ({self.cfg.wake_words[0]})"
                if self.cfg.require_wake_word
                else "Siaga (langsung ucapkan perintah)"
            )
            self._set_state(AssistantState.IDLE, idle_label)
            ai_note = f"dengan AI SumoPod ({self.cfg.llm.model}) aktif" if self.llm.is_available else "mode perintah cepat lokal"
            self.speaker.speak(f"Asisten suara siap, {ai_note}.", block=False)

        while not self._stop_event.is_set():
            try:
                self._tick()
            except Exception as exc:
                logger.exception("Error di loop asisten: %s", exc)
                time.sleep(0.3)

    def _tick(self) -> None:
        now = time.monotonic()

        if self.state == AssistantState.PAUSED:
            time.sleep(0.15)
            return

        if self._manual_trigger_event.is_set():
            self._manual_trigger_event.clear()
            self.listener.flush()

        # Kedaluwarsa konfirmasi
        if self.state == AssistantState.CONFIRM and now > self._confirm_deadline:
            self._pending_confirmation = None
            self._pending_quit = False
            self._set_state(AssistantState.IDLE, "Konfirmasi dibatalkan (habis waktu)")
            self.speaker.speak("Konfirmasi dibatalkan.", block=True)
            return

        # Kedaluwarsa follow-up window -> kembali siaga wake word
        if self.state == AssistantState.LISTENING and now > self._follow_up_deadline:
            self._set_state(AssistantState.IDLE, f"Siaga ({self.cfg.wake_words[0]})")
            return

        # Pilih timeout hening sesuai mode
        if self.state == AssistantState.DICTATION:
            silence_timeout = self.cfg.audio.silence_timeout_dictation
            wait_timeout = 1.0
        elif self.state in (AssistantState.LISTENING, AssistantState.CONFIRM):
            silence_timeout = self.cfg.audio.silence_timeout_command
            wait_timeout = 0.8
        else:
            silence_timeout = self.cfg.audio.silence_timeout_idle
            wait_timeout = 1.0

        pcm = self.listener.record_utterance(
            silence_timeout=silence_timeout,
            wait_timeout=wait_timeout,
        )
        if pcm is None or self._stop_event.is_set():
            return

        # Hindari memproses gema selama TTS berbicara
        if self.speaker.is_speaking:
            return

        if self.cfg.auto_multilingual and self.state != AssistantState.DICTATION:
            candidates = self.listener.transcribe_multilingual(
                pcm,
                languages=self.cfg.supported_languages,
                primary_lang=self.cfg.language,
            )
            if not candidates:
                return
            detected_lang, transcript, _ = candidates[0]
            logger.info(
                "Transkrip [%s/%s]: %s (kandidat: %d)",
                self.state.value,
                detected_lang,
                transcript,
                len(candidates),
            )
        else:
            single = self.listener.transcribe(pcm, language=self.cfg.language)
            if not single:
                return
            detected_lang = self.cfg.language
            transcript = single
            candidates = [(detected_lang, transcript, 1.0)]
            logger.info("Transkrip [%s/%s]: %s", self.state.value, detected_lang, transcript)

        # ---- Mode Dikte ----
        if self.state == AssistantState.DICTATION:
            self._set_state(AssistantState.PROCESSING, transcript)
            result = self.router.route_dictation(transcript)
            if result.exit_dictation:
                self._set_state(AssistantState.IDLE, "Siaga")
                self.speaker.chime("done")
                self.speaker.speak(result.reply, block=True)
            else:
                if result.reply:
                    self.speaker.speak(result.reply, block=False)
                self._set_state(AssistantState.DICTATION, f"Dikte: {transcript[:40]}")
            return

        # ---- Mode Konfirmasi ----
        if self.state == AssistantState.CONFIRM and self._pending_confirmation is not None:
            for cand_lang, cand_text, _ in candidates:
                norm = normalize_text(cand_text)
                if _YES_PATTERN.match(norm):
                    prof = get_language_profile(cand_lang)
                    action = self._pending_confirmation
                    should_quit = self._pending_quit
                    self._pending_confirmation = None
                    self._pending_quit = False
                    self._set_state(AssistantState.PROCESSING, "Menjalankan...")
                    ok, msg = action.execute()
                    self.speaker.chime("done" if ok else "error")
                    self._set_state(AssistantState.IDLE, msg)
                    self.speaker.speak(msg, block=True, voice=prof.edge_voice, language=prof.code)
                    if should_quit:
                        self.on_quit_request()
                    return
                if _NO_PATTERN.match(norm):
                    prof = get_language_profile(cand_lang)
                    self._pending_confirmation = None
                    self._pending_quit = False
                    self._set_state(AssistantState.IDLE, prof.cancel_reply)
                    self.speaker.speak(prof.cancel_reply, block=True, voice=prof.edge_voice, language=prof.code)
                    return
            # Belum jelas -> ulangi sekali
            prof = get_language_profile(detected_lang)
            self.speaker.speak(prof.confirm_retry_reply, block=True, voice=prof.edge_voice, language=prof.code)
            self._confirm_deadline = time.monotonic() + 10.0
            return

        # ---- Mode Mendengarkan Perintah Langsung / Follow-up ----
        if self.state == AssistantState.LISTENING:
            # Cek semua kandidat bahasa agar perintah lokal di bahasa mana pun langsung cocok
            for cand_lang, cand_text, _ in candidates:
                found_wake, after_wake = extract_wake_word(cand_text, self.cfg.wake_words)
                command = after_wake if (found_wake and after_wake) else cand_text
                route_res = self.router.route(command)
                if route_res.handled:
                    self._apply_route_result(route_res, command, reply_lang=cand_lang)
                    return
            # Tidak cocok lokal -> kirim kandidat terbaik ke SumoPod AI sesuai bahasa terdeteksi
            found_wake, after_wake = extract_wake_word(transcript, self.cfg.wake_words)
            command = after_wake if (found_wake and after_wake) else transcript
            self._execute_command(command, reply_lang=detected_lang)
            return

        # ---- Mode Siaga (langsung perintah lokal multi-bahasa ATAU dengan wake word) ----
        for cand_lang, cand_text, _ in candidates:
            found_wake, command_after = extract_wake_word(cand_text, self.cfg.wake_words)
            if found_wake:
                prof = get_language_profile(cand_lang)
                self.speaker.chime("wake")
                if command_after:
                    self._execute_command(command_after, reply_lang=cand_lang)
                else:
                    self._follow_up_deadline = time.monotonic() + self.cfg.follow_up_window_seconds
                    self._set_state(AssistantState.LISTENING, f"{prof.listening_reply} ({cand_lang})")
                    self.speaker.speak(prof.listening_reply, block=True, voice=prof.edge_voice, language=prof.code)
                    self.listener.flush()
                return

        if not self.cfg.require_wake_word:
            # Cocokkan langsung di semua kandidat bahasa (ID / EN / JA) tanpa perlu ganti bahasa manual!
            for cand_lang, cand_text, _ in candidates:
                direct_result = self.router.route(cand_text)
                if direct_result.handled:
                    self._apply_route_result(direct_result, cand_text, reply_lang=cand_lang)
                    return

    def _apply_route_result(self, result, command: str, reply_lang: Optional[str] = None) -> None:
        lang = reply_lang or self.cfg.language
        prof = get_language_profile(lang)
        logger.info("Aksi [%s/%s] untuk '%s': %s", result.success, lang, command, result.reply)
        if result.switch_language:
            self.set_language(result.switch_language, announce=True, lock_single=True)
            return
        if result.stop_speaking:
            self.speaker.stop()
            self._set_state(AssistantState.IDLE, "Siaga")
            return

        if result.pending_confirmation is not None:
            self._pending_confirmation = result.pending_confirmation
            self._pending_quit = result.quit_assistant
            self._confirm_deadline = time.monotonic() + self.cfg.confirmation_timeout_seconds
            self._set_state(AssistantState.CONFIRM, result.pending_confirmation.prompt)
            self.speaker.speak(result.pending_confirmation.prompt, block=True, voice=prof.edge_voice, language=prof.code)
            self.listener.flush()
            return

        if result.enter_dictation:
            self._set_state(AssistantState.DICTATION, "Mode Dikte aktif")
            self.speaker.speak(result.reply, block=True, voice=prof.edge_voice, language=prof.code)
            self.listener.flush()
            return

        if result.pause_assistant:
            self._set_state(AssistantState.PAUSED, "Dijeda")
            self.speaker.speak(result.reply, block=True, voice=prof.edge_voice, language=prof.code)
            return

        if not result.skip_chime:
            self.speaker.chime("done" if result.success else "error")

        self._set_state(AssistantState.IDLE, result.reply or "Selesai")
        if result.reply:
            self.speaker.speak(result.reply, block=True, voice=prof.edge_voice, language=prof.code)
        self.listener.flush()

    def _execute_command(self, command: str, reply_lang: Optional[str] = None) -> None:
        lang = reply_lang or self.cfg.language
        prof = get_language_profile(lang)
        self._set_state(AssistantState.PROCESSING, f'"{command}"')

        # 1. Jalur cepat lokal (regex/keyword ID / EN / JA)
        result = self.router.route(command)
        if result.handled:
            self._apply_route_result(result, command, reply_lang=lang)
            return

        # 2. Jalur AI Hybrid (SumoPod API dengan tool calling dalam bahasa terdeteksi)
        logger.info("Tidak cocok lokal [%s], meneruskan ke SumoPod AI: %s", lang, command)
        prev_lang = self.llm.language
        if lang != prev_lang:
            self.llm.language = lang
        ok, reply = self.llm.ask(command)
        if not self.cfg.auto_multilingual:
            self.llm.language = prev_lang
        self.speaker.chime("done" if ok else "error")
        self._set_state(AssistantState.IDLE, reply[:80])
        self.speaker.speak(reply, block=True, voice=prof.edge_voice, language=prof.code)
        self.listener.flush()
