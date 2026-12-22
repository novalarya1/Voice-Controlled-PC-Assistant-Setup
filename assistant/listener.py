"""Pendengar mikrofon berbasis sounddevice + deteksi suara (VAD) + STT Bahasa Indonesia."""

from __future__ import annotations

import logging
import queue
import re
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Deque, List, Optional, Tuple

import numpy as np
import sounddevice as sd
import speech_recognition as sr

from assistant.config import AudioConfig

logger = logging.getLogger(__name__)


def normalize_text(text: str) -> str:
    cleaned = re.sub(r"[^\w\s]", " ", text.lower(), flags=re.UNICODE)
    return re.sub(r"\s+", " ", cleaned).strip()


def extract_wake_word(transcript: str, wake_words: List[str]) -> Tuple[bool, str]:
    """
    Memeriksa apakah transkrip mengandung wake word.
    Mengembalikan (ditemukan, sisa_perintah_setelah_wake_word).
    """
    norm = normalize_text(transcript)
    if not norm:
        return False, ""

    # Urutkan dari frasa terpanjang agar "halo asisten" cocok sebelum "asisten"
    sorted_words = sorted(
        (normalize_text(w) for w in wake_words if w.strip()),
        key=len,
        reverse=True,
    )
    for wake in sorted_words:
        pattern = rf"(?:^|\b){re.escape(wake)}(?:\b|$)"
        match = re.search(pattern, norm)
        if match:
            after = norm[match.end() :].strip()
            # Buang kata pengisi singkat di depan perintah seperti "tolong", "ya"
            return True, after
    return False, ""


class VoiceListener:
    """Menangkap ucapan dari mikrofon dengan pre-roll buffer & dynamic energy gate."""

    def __init__(
        self,
        audio_cfg: AudioConfig,
        language: str = "id-ID",
        is_muted_fn: Optional[Callable[[], bool]] = None,
    ) -> None:
        self.cfg = audio_cfg
        self.language = language
        self.is_muted_fn = is_muted_fn or (lambda: False)
        self.recognizer = sr.Recognizer()
        self.sample_rate = audio_cfg.sample_rate
        self.chunk_samples = max(160, int(self.sample_rate * audio_cfg.chunk_ms / 1000))
        self.pre_roll_chunks = max(2, int(audio_cfg.pre_roll_ms / audio_cfg.chunk_ms))
        self._ambient_rms = float(audio_cfg.min_energy_threshold) * 0.45
        self._calibrated = False
        self._chunk_queue: "queue.Queue[bytes]" = queue.Queue(maxsize=120)
        self._stream: Optional[sd.RawInputStream] = None
        self._stop_event = threading.Event()
        self._running = False

    def start(self) -> None:
        if self._running:
            return
        self._stop_event.clear()

        def _callback(indata, frames, time_info, status) -> None:
            if status:
                logger.debug("Audio input status: %s", status)
            try:
                self._chunk_queue.put_nowait(bytes(indata))
            except queue.Full:
                try:
                    self._chunk_queue.get_nowait()
                    self._chunk_queue.put_nowait(bytes(indata))
                except queue.Empty:
                    pass

        self._stream = sd.RawInputStream(
            samplerate=self.sample_rate,
            blocksize=self.chunk_samples,
            dtype="int16",
            channels=1,
            device=self.cfg.input_device,
            callback=_callback,
        )
        self._stream.start()
        self._running = True
        logger.info("Mikrofon aktif (rate=%dHz, chunk=%dms).", self.sample_rate, self.cfg.chunk_ms)

    def stop(self) -> None:
        self._stop_event.set()
        self._running = False
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

    def flush(self) -> None:
        """Membuang sisa audio lama (mis. gema TTS) dari antrean."""
        while True:
            try:
                self._chunk_queue.get_nowait()
            except queue.Empty:
                break

    @staticmethod
    def _rms(pcm_bytes: bytes) -> float:
        samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
        if samples.size == 0:
            return 0.0
        return float(np.sqrt(np.mean(samples * samples)))

    def calibrate_ambient(self, duration_seconds: float = 0.8) -> None:
        samples_rms: List[float] = []
        deadline = time.monotonic() + duration_seconds
        while time.monotonic() < deadline and not self._stop_event.is_set():
            try:
                chunk = self._chunk_queue.get(timeout=0.2)
                samples_rms.append(self._rms(chunk))
            except queue.Empty:
                continue
        if samples_rms:
            median = float(np.median(samples_rms))
            self._ambient_rms = max(60.0, median)
            self._calibrated = True
            logger.info(
                "Kalibrasi noise selesai: ambient=%.1f, threshold=%.1f",
                self._ambient_rms,
                self._current_threshold(),
            )

    def _current_threshold(self) -> float:
        return max(
            self.cfg.min_energy_threshold,
            self._ambient_rms * self.cfg.energy_multiplier,
        )

    def record_utterance(
        self,
        silence_timeout: float,
        wait_timeout: Optional[float] = None,
    ) -> Optional[bytes]:
        """Menunggu ucapan dan mengembalikan PCM int16 bytes ketika jeda hening terdeteksi."""
        if not self._calibrated:
            self.calibrate_ambient()

        pre_roll: Deque[bytes] = deque(maxlen=self.pre_roll_chunks)
        frames: List[bytes] = []
        speaking = False
        consecutive_loud = 0
        last_voice_time = 0.0
        speech_start_time = 0.0
        wait_start = time.monotonic()

        while not self._stop_event.is_set():
            if self.is_muted_fn():
                pre_roll.clear()
                frames.clear()
                speaking = False
                consecutive_loud = 0
                self.flush()
                time.sleep(0.08)
                wait_start = time.monotonic()
                continue

            if not speaking and wait_timeout is not None and (time.monotonic() - wait_start) >= wait_timeout:
                return None

            try:
                chunk = self._chunk_queue.get(timeout=0.15)
            except queue.Empty:
                continue

            energy = self._rms(chunk)
            threshold = self._current_threshold()
            now = time.monotonic()

            if not speaking:
                pre_roll.append(chunk)
                if energy >= threshold:
                    consecutive_loud += 1
                    if consecutive_loud >= 2:
                        speaking = True
                        speech_start_time = now
                        last_voice_time = now
                        frames.extend(pre_roll)
                        frames.append(chunk)
                else:
                    consecutive_loud = 0
                    # Adaptasi halus terhadap perubahan kebisingan ruangan
                    self._ambient_rms = 0.96 * self._ambient_rms + 0.04 * min(energy, threshold * 0.9)
            else:
                frames.append(chunk)
                if energy >= threshold * 0.72:
                    last_voice_time = now

                elapsed = now - speech_start_time
                silence_elapsed = now - last_voice_time
                if silence_elapsed >= silence_timeout or elapsed >= self.cfg.max_phrase_seconds:
                    # Abaikan suara terlalu pendek (< 0.45 detik, kemungkinan klik/batuk)
                    if elapsed < 0.35:
                        pre_roll.clear()
                        frames.clear()
                        speaking = False
                        consecutive_loud = 0
                        continue
                    return b"".join(frames)

        return None

    def transcribe(self, pcm_bytes: bytes, language: Optional[str] = None) -> Optional[str]:
        """Mengubah audio PCM menjadi teks menggunakan Google STT."""
        lang = language or self.language
        audio_data = sr.AudioData(pcm_bytes, self.sample_rate, 2)
        try:
            text = self.recognizer.recognize_google(audio_data, language=lang)
            cleaned = (text or "").strip()
            return cleaned if cleaned else None
        except sr.UnknownValueError:
            return None
        except sr.RequestError as exc:
            logger.warning("Layanan STT bermasalah / tidak terhubung (%s): %s", lang, exc)
            return None
        except Exception as exc:
            logger.warning("Error saat transkripsi audio (%s): %s", lang, exc)
            return None

    def _transcribe_with_confidence(self, audio_data: sr.AudioData, lang: str) -> Optional[Tuple[str, str, float]]:
        try:
            raw = self.recognizer.recognize_google(audio_data, language=lang, show_all=True)
            if not raw or not isinstance(raw, dict):
                return None
            alternatives = raw.get("alternative") or []
            if not alternatives:
                return None
            best = alternatives[0]
            text = (best.get("transcript") or "").strip()
            if not text:
                return None
            conf = float(best.get("confidence", 0.0) or 0.0)
            return (lang, text, conf)
        except sr.UnknownValueError:
            return None
        except sr.RequestError as exc:
            logger.debug("STT gagal untuk %s: %s", lang, exc)
            return None
        except Exception as exc:
            logger.debug("Error STT untuk %s: %s", lang, exc)
            return None

    def transcribe_multilingual(
        self,
        pcm_bytes: bytes,
        languages: List[str],
        primary_lang: str = "id-ID",
    ) -> List[Tuple[str, str, float]]:
        """
        Transkripsi paralel ke beberapa bahasa (mis. id-ID, en-US, ja-JP).
        Mengembalikan list (lang_code, transcript, score) terurut dari skor tertinggi.
        """
        unique_langs: List[str] = []
        for l in languages:
            if l and l not in unique_langs:
                unique_langs.append(l)
        if not unique_langs:
            unique_langs = [primary_lang]

        audio_data = sr.AudioData(pcm_bytes, self.sample_rate, 2)
        results: List[Tuple[str, str, float]] = []

        with ThreadPoolExecutor(max_workers=len(unique_langs)) as pool:
            futures = [pool.submit(self._transcribe_with_confidence, audio_data, l) for l in unique_langs]
            for fut in as_completed(futures):
                item = fut.result()
                if item is not None:
                    results.append(item)

        def _score(item: Tuple[str, str, float]) -> float:
            lang, text, conf = item
            score = conf if conf > 0 else 0.72
            if lang == primary_lang:
                score += 0.03
            # Bonus jika ja-JP benar-benar mengandung karakter Jepang (hiragana/katakana/kanji)
            if lang.startswith("ja") and re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", text):
                score += 0.06
            return score

        results.sort(key=_score, reverse=True)
        return results
