"""Parser perintah suara Bahasa Indonesia berbasis aturan cepat (zero-latency)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from actions import input_ctrl, system as sys_act
from actions.apps import AppLauncher
from actions.files import FileManager
from assistant.languages import normalize_japanese_app

# Kata angka Bahasa Indonesia untuk parsing persentase & nomor urut
_NUM_WORDS = {
    "nol": 0,
    "kosong": 0,
    "satu": 1,
    "pertama": 1,
    "kesatu": 1,
    "dua": 2,
    "kedua": 2,
    "tiga": 3,
    "ketiga": 3,
    "empat": 4,
    "keempat": 4,
    "lima": 5,
    "kelima": 5,
    "enam": 6,
    "keenam": 6,
    "tujuh": 7,
    "ketujuh": 7,
    "delapan": 8,
    "kedelapan": 8,
    "sembilan": 9,
    "kesembilan": 9,
    "sepuluh": 10,
    "sebelas": 11,
    "seratus": 100,
}


def parse_indonesian_number(text: str) -> Optional[int]:
    """Mengubah angka digit atau kata Bahasa Indonesia (0..100) menjadi int."""
    if not text:
        return None
    digit = re.search(r"\b(\d{1,3})\b", text)
    if digit:
        return int(digit.group(1))

    tokens = re.findall(r"[a-z]+", text.lower())
    if not tokens:
        return None

    for i, tok in enumerate(tokens):
        if tok == "seratus":
            return 100
        if tok == "sepuluh":
            return 10
        if tok == "sebelas":
            return 11
        if tok in _NUM_WORDS:
            val = _NUM_WORDS[tok]
            if i + 1 < len(tokens) and tokens[i + 1] == "belas":
                return 10 + val
            if i + 1 < len(tokens) and tokens[i + 1] == "puluh":
                tens = val * 10
                if i + 2 < len(tokens) and tokens[i + 2] in _NUM_WORDS:
                    return tens + _NUM_WORDS[tokens[i + 2]]
                return tens
            return val
    return None


def strip_polite_prefix(text: str) -> str:
    """Membuang kata pengisi santai/sopan di awal dan akhir kalimat."""
    s = text.strip()
    s = re.sub(r"[.,!?]+$", "", s).strip()
    # Buang sapaan/intent santai di awal kalimat
    lead_pattern = (
        r"^(?:"
        r"(?:saya|aku|gua|gue)\s+(?:mau|ingin|pengen|pingin)|"
        r"bisa\s+(?:gak|tidak|nggak|enggak)|"
        r"tolong|mohon|coba|bisa|bisakah|bantu|silakan|minta|boleh|"
        r"he[iy]|halo|hai|oke|ok|ya|eh|oh|nah"
        r")\s+"
    )
    prev = None
    while prev != s:
        prev = s
        s = re.sub(lead_pattern, "", s, flags=re.IGNORECASE).strip()
    # Buang partikel akhir santai
    tail_pattern = r"\s+(?:dong|ya|deh|saja|aja|dulu|sekarang|tolong|nih|sih|bang|bro|kak|bos)$"
    prev = None
    while prev != s:
        prev = s
        s = re.sub(tail_pattern, "", s, flags=re.IGNORECASE).strip()
    return s


@dataclass
class PendingConfirmation:
    prompt: str
    execute: Callable[[], Tuple[bool, str]]


@dataclass
class RouteResult:
    handled: bool
    reply: str = ""
    success: bool = True
    enter_dictation: bool = False
    exit_dictation: bool = False
    pause_assistant: bool = False
    stop_speaking: bool = False
    quit_assistant: bool = False
    skip_chime: bool = False
    switch_language: Optional[str] = None
    pending_confirmation: Optional[PendingConfirmation] = None


def split_app_targets(raw: str) -> List[str]:
    """Memecah daftar aplikasi/website dari kalimat lisan Bahasa Indonesia."""
    cleaned = raw.strip()
    if not cleaned:
        return []
    parts = re.split(
        r"\s*(?:,|\bdan\b|\bsama\b|\bserta\b|\blalu\b|\bkemudian\b|\bjuga\b|&"
        r"|\b(?:buka|bukakan|bukain|jalankan|jalanin|nyalakan|nyalain|tutup|tutupin)\b)\s*",
        cleaned,
        flags=re.IGNORECASE,
    )
    targets: List[str] = []
    seen = set()
    for p in parts:
        item = re.sub(r"^(?:aplikasi|situs|website|web)\s+", "", p.strip(), flags=re.IGNORECASE).strip()
        key = item.lower()
        if item and key not in ("dan", "sama", "serta", "lalu", "kemudian", "juga") and key not in seen:
            seen.add(key)
            targets.append(item)
    return targets


class LocalCommandRouter:
    """Memetakan ucapan Bahasa Indonesia langsung ke aksi komputer tanpa memanggil LLM."""

    def __init__(self, apps: AppLauncher, files: FileManager) -> None:
        self.apps = apps
        self.files = files

    def route_dictation(self, text: str) -> RouteResult:
        """Menangani ucapan saat mode dikte aktif."""
        norm = strip_polite_prefix(text).lower()

        if re.fullmatch(
            r"(?:berhenti|selesai|keluar|tutup|matikan|stop)\s+(?:mode\s+)?dikte(?:\s+teks)?|selesai\s+mengetik",
            norm,
        ):
            return RouteResult(
                handled=True,
                reply="Mode dikte selesai.",
                exit_dictation=True,
            )

        if norm in ("hapus kata", "hapus satu kata"):
            ok, _ = input_ctrl.run_window_action("delete_word")
            return RouteResult(handled=True, success=ok, skip_chime=True)

        if norm in ("hapus", "backspace"):
            ok, _ = input_ctrl.run_window_action("backspace")
            return RouteResult(handled=True, success=ok, skip_chime=True)

        if norm in ("enter", "kirim"):
            ok, _ = input_ctrl.run_window_action("enter")
            return RouteResult(handled=True, success=ok, skip_chime=True)

        if norm in ("batal", "undo"):
            ok, _ = input_ctrl.run_window_action("undo")
            return RouteResult(handled=True, success=ok, skip_chime=True)

        formatted = input_ctrl.format_dictation_text(text)
        ok, msg = input_ctrl.type_text(formatted, add_trailing_space=True)
        return RouteResult(handled=True, success=ok, reply="" if ok else msg, skip_chime=True)

    def route(self, raw_text: str) -> RouteResult:
        text = raw_text.strip()
        if not text:
            return RouteResult(handled=False)

        cmd = strip_polite_prefix(text)
        lower = cmd.lower()

        # ------------------------------------------------------------------
        # 0. Ganti bahasa (Indonesia / English / 日本語)
        # ------------------------------------------------------------------
        if re.search(
            r"(?:ganti|ubah|pindah|pakai|gunakan)\s+(?:ke\s+)?bahasa\s+indonesia|"
            r"^mode\s+(?:bahasa\s+)?indonesia$|"
            r"^(?:switch\s+to\s+|speak\s+)?indonesian(?:\s+mode)?$|"
            r"インドネシア語",
            lower,
        ):
            return RouteResult(handled=True, switch_language="id-ID", skip_chime=True)

        if re.search(
            r"(?:ganti|ubah|pindah|pakai|gunakan)\s+(?:ke\s+)?bahasa\s+inggris|"
            r"^mode\s+(?:bahasa\s+)?inggris$|"
            r"^(?:switch\s+to\s+|speak\s+)?english(?:\s+mode)?$|"
            r"英語",
            lower,
        ):
            return RouteResult(handled=True, switch_language="en-US", skip_chime=True)

        if re.search(
            r"(?:ganti|ubah|pindah|pakai|gunakan)\s+(?:ke\s+)?bahasa\s+jepang|"
            r"^mode\s+(?:bahasa\s+)?jepang$|"
            r"^(?:switch\s+to\s+|speak\s+)?japanese(?:\s+mode)?$|"
            r"日本語",
            lower,
        ):
            return RouteResult(handled=True, switch_language="ja-JP", skip_chime=True)

        # ------------------------------------------------------------------
        # 0b. Perintah cepat Bahasa Jepang (日本語)
        # ------------------------------------------------------------------
        ja_res = self._route_japanese(cmd)
        if ja_res.handled:
            return ja_res

        # ------------------------------------------------------------------
        # 0c. Perintah cepat Bahasa Inggris (English)
        # ------------------------------------------------------------------
        en_res = self._route_english(cmd)
        if en_res.handled:
            return en_res

        # ------------------------------------------------------------------
        # 1. Perintah meta asisten
        # ------------------------------------------------------------------
        if lower in ("diam", "berhenti bicara", "stop bicara", "cukup", "tenang"):
            return RouteResult(handled=True, stop_speaking=True, skip_chime=True)

        if re.fullmatch(r"(?:jeda|istirahat|tidur|nonaktifkan)\s+asisten|jeda\s+mendengarkan|mode\s+diam", lower):
            return RouteResult(
                handled=True,
                reply="Asisten dijeda. Klik kanan ikon di system tray untuk melanjutkan.",
                pause_assistant=True,
            )

        if re.fullmatch(r"(?:matikan|keluar|tutup|hentikan)\s+asisten", lower):
            return RouteResult(
                handled=True,
                pending_confirmation=PendingConfirmation(
                    prompt="Apakah Anda yakin ingin mematikan asisten suara? Katakan ya atau batal.",
                    execute=lambda: (True, "Asisten dimatikan. Sampai jumpa!"),
                ),
                quit_assistant=True,
            )

        if any(p in lower for p in ("apa yang bisa kamu lakukan", "bantuan", "daftar perintah", "fitur apa saja")):
            return RouteResult(
                handled=True,
                reply=(
                    "Saya bisa membuka dan menutup aplikasi, mencari di Google atau YouTube, "
                    "mengatur volume dan kecerahan, mengambil tangkapan layar, mengunci atau mematikan komputer, "
                    "mengetik dengan mode dikte, klik dan gulir layar, serta mencari dan mengelola file sederhana."
                ),
            )

        if lower in ("terima kasih", "makasih", "thanks"):
            return RouteResult(handled=True, reply="Sama-sama! Senang bisa membantu.")

        if lower in ("halo", "hai", "selamat pagi", "selamat siang", "selamat sore", "selamat malam"):
            return RouteResult(handled=True, reply="Halo! Ada yang bisa saya bantu?")

        # ------------------------------------------------------------------
        # 2. Mode dikte & pengetikan satu kalimat
        # ------------------------------------------------------------------
        if re.search(r"\b(?:mulai|aktifkan|nyalakan|buka|masuk)\s+(?:mode\s+)?dikte(?:\s+teks)?\b", lower) or lower == "mode dikte":
            return RouteResult(
                handled=True,
                reply="Mode dikte aktif. Silakan bicara untuk mengetik, katakan selesai dikte untuk berhenti.",
                enter_dictation=True,
            )

        m = re.match(r"^(?:ketikkan|ketik|tuliskan|tulis)\s+(.+)$", cmd, flags=re.IGNORECASE)
        if m:
            payload = input_ctrl.format_dictation_text(m.group(1))
            ok, msg = input_ctrl.type_text(payload)
            return RouteResult(handled=True, success=ok, reply="Sudah diketik." if ok else msg)

        # ------------------------------------------------------------------
        # 3. Waktu, tanggal, baterai & status sistem
        # ------------------------------------------------------------------
        if any(p in lower for p in ("jam berapa", "pukul berapa", "waktu sekarang")):
            return RouteResult(handled=True, reply=sys_act.get_time_string())

        if any(p in lower for p in ("tanggal berapa", "hari apa", "tanggal hari ini")):
            return RouteResult(handled=True, reply=sys_act.get_date_string())

        if "baterai" in lower or "daya baterai" in lower:
            return RouteResult(handled=True, reply=sys_act.get_battery_status())

        if any(p in lower for p in ("status sistem", "status komputer", "status laptop", "cek cpu", "cek ram")):
            return RouteResult(handled=True, reply=sys_act.get_system_status())

        # ------------------------------------------------------------------
        # 4. Volume & suara
        # ------------------------------------------------------------------
        if any(p in lower for p in ("bisukan", "mute", "senyapkan", "matikan suara", "suara mati")):
            ok, msg = sys_act.set_mute(True)
            return RouteResult(handled=True, success=ok, reply=msg)

        if any(p in lower for p in ("aktifkan suara", "unmute", "bunyikan", "nyalakan suara", "suara nyala")):
            ok, msg = sys_act.set_mute(False)
            return RouteResult(handled=True, success=ok, reply=msg)

        if any(k in lower for k in ("volume", "volum", "suara")):
            m_set = re.search(
                r"(?:(?:atur|set|ubah|jadikan|kasih)\s+)?(?:volume|volum|suara)(?:nya)?\s*(?:ke\s*)?([a-z0-9\s]+?)(?:\s*persen|%)?$",
                lower,
            )
            if m_set:
                num = parse_indonesian_number(m_set.group(1))
                if num is not None and 0 <= num <= 100:
                    ok, msg = sys_act.set_volume(num)
                    return RouteResult(handled=True, success=ok, reply=msg)

            if any(k in lower for k in ("naik", "besar", "keras", "tambah", "tinggi", "kencang", "gede")):
                ok, msg = sys_act.change_volume(15)
                return RouteResult(handled=True, success=ok, reply=msg)

            if any(k in lower for k in ("turun", "kecil", "pelan", "kurang", "rendah")):
                ok, msg = sys_act.change_volume(-15)
                return RouteResult(handled=True, success=ok, reply=msg)

            if any(k in lower for k in ("berapa", "cek")):
                vol = sys_act.get_volume()
                return RouteResult(
                    handled=True,
                    success=vol is not None,
                    reply=f"Volume saat ini {vol} persen." if vol is not None else "Volume tidak terbaca.",
                )

        # ------------------------------------------------------------------
        # 5. Kecerahan layar
        # ------------------------------------------------------------------
        if any(k in lower for k in ("kecerahan", "brightness", "terang layar", "layar terang", "gelapin layar", "terangin layar", "redupin layar", "layar redup", "layar gelap")):
            m_br = re.search(
                r"(?:(?:atur|set|ubah|jadikan)\s+)?(?:kecerahan|brightness|terang\s+layar)(?:nya)?\s*(?:layar\s*)?(?:ke\s*)?([a-z0-9\s]+?)(?:\s*persen|%)?$",
                lower,
            )
            if m_br:
                num = parse_indonesian_number(m_br.group(1))
                if num is not None and 0 <= num <= 100:
                    ok, msg = sys_act.set_brightness(num)
                    return RouteResult(handled=True, success=ok, reply=msg)

            if any(k in lower for k in ("naik", "tambah", "terang", "besar", "tinggi", "cerah")):
                ok, msg = sys_act.change_brightness(15)
                return RouteResult(handled=True, success=ok, reply=msg)

            if any(k in lower for k in ("turun", "kurang", "redup", "gelap", "kecil", "rendah")):
                ok, msg = sys_act.change_brightness(-15)
                return RouteResult(handled=True, success=ok, reply=msg)

            if any(k in lower for k in ("berapa", "cek")):
                br = sys_act.get_brightness()
                return RouteResult(
                    handled=True,
                    success=br is not None,
                    reply=f"Kecerahan layar saat ini {br} persen." if br is not None else "Kecerahan tidak terbaca.",
                )

        # ------------------------------------------------------------------
        # 6. Screenshot & Kontrol Daya (konfirmasi suara untuk aksi berbahaya)
        # ------------------------------------------------------------------
        if any(p in lower for p in ("screenshot", "tangkapan layar", "tangkap layar", "foto layar", "ambil gambar layar", "ss layar", "screen shot")) or lower == "ss":
            ok, msg = sys_act.take_screenshot()
            return RouteResult(handled=True, success=ok, reply=msg)

        if any(p in lower for p in ("batalkan shutdown", "batalkan matikan", "batal shutdown", "batal restart", "batalkan restart")):
            ok, msg = sys_act.cancel_shutdown()
            return RouteResult(handled=True, success=ok, reply=msg)

        if any(p in lower for p in ("kunci layar", "lock screen", "kunci komputer", "kunci laptop")):
            ok, msg = sys_act.lock_screen()
            return RouteResult(handled=True, success=ok, reply=msg)

        if any(p in lower for p in ("shutdown", "matikan komputer", "matikan laptop", "matikan pc")):
            return RouteResult(
                handled=True,
                pending_confirmation=PendingConfirmation(
                    prompt="Anda yakin ingin mematikan komputer? Katakan ya untuk lanjut atau batal.",
                    execute=sys_act.shutdown_pc,
                ),
            )

        if any(p in lower for p in ("restart", "mulai ulang komputer", "mulai ulang laptop", "nyalakan ulang", "muat ulang komputer")):
            return RouteResult(
                handled=True,
                pending_confirmation=PendingConfirmation(
                    prompt="Anda yakin ingin memulai ulang komputer? Katakan ya untuk lanjut atau batal.",
                    execute=sys_act.restart_pc,
                ),
            )

        if any(p in lower for p in ("tidurkan komputer", "tidurkan laptop", "mode tidur", "sleep komputer", "sleep laptop")):
            return RouteResult(
                handled=True,
                pending_confirmation=PendingConfirmation(
                    prompt="Anda yakin ingin menidurkan komputer? Katakan ya untuk lanjut atau batal.",
                    execute=sys_act.sleep_pc,
                ),
            )

        # ------------------------------------------------------------------
        # 7. Mouse, scroll, dan pintasan keyboard / jendela
        # ------------------------------------------------------------------
        if lower in ("klik ganda", "double click", "klik dua kali", "dobel klik"):
            ok, msg = input_ctrl.mouse_click("left", 2)
            return RouteResult(handled=True, success=ok, reply=msg)
        if lower in ("klik kanan", "right click"):
            ok, msg = input_ctrl.mouse_click("right", 1)
            return RouteResult(handled=True, success=ok, reply=msg)
        if lower in ("klik", "klik kiri", "left click"):
            ok, msg = input_ctrl.mouse_click("left", 1)
            return RouteResult(handled=True, success=ok, reply=msg)

        if re.search(r"\b(?:scroll|gulir|geser)\s+(?:ke\s+)?(?:atas|naik)", lower):
            amount = 900 if any(k in lower for k in ("banyak", "jauh", "cepat")) else 500
            ok, msg = input_ctrl.mouse_scroll("up", amount)
            return RouteResult(handled=True, success=ok, reply=msg)

        if re.search(r"\b(?:scroll|gulir|geser)\s+(?:ke\s+)?(?:bawah|turun)", lower):
            amount = 900 if any(k in lower for k in ("banyak", "jauh", "cepat")) else 500
            ok, msg = input_ctrl.mouse_scroll("down", amount)
            return RouteResult(handled=True, success=ok, reply=msg)

        hotkey_phrases = [
            (("ganti jendela", "pindah jendela", "jendela berikutnya", "alt tab"), "switch"),
            (("minimalkan jendela", "kecilkan jendela", "minimize"), "minimize"),
            (("maksimalkan jendela", "perbesar jendela", "maximize"), "maximize"),
            (("tampilkan desktop", "lihat desktop", "sembunyikan semua jendela"), "show_desktop"),
            (("tutup jendela", "keluar jendela", "alt f4"), "close_window"),
            (("tab baru", "buka tab baru"), "new_tab"),
            (("tutup tab", "keluar tab"), "close_tab"),
            (("tab berikutnya", "pindah tab"), "next_tab"),
            (("tab sebelumnya",), "prev_tab"),
            (("buka lagi tab", "kembalikan tab"), "reopen_tab"),
            (("refresh", "muat ulang halaman", "segarkan"), "refresh"),
            (("salin", "salin teks", "copy"), "copy"),
            (("tempel", "tempel teks", "paste"), "paste"),
            (("potong", "potong teks", "cut"), "cut"),
            (("pilih semua", "select all"), "select_all"),
            (("undo", "batalkan ketikan", "urungkan"), "undo"),
            (("redo", "ulangi"), "redo"),
            (("simpan", "save"), "save"),
            (("zoom in", "perbesar tampilan"), "zoom_in"),
            (("zoom out", "perkecil tampilan"), "zoom_out"),
            (("reset zoom", "ukuran normal"), "zoom_reset"),
            (("tekan enter", "enter"), "enter"),
            (("tekan spasi", "spasi"), "space"),
            (("tekan escape", "escape"), "escape"),
            (("panah atas",), "up"),
            (("panah bawah",), "down"),
            (("panah kiri",), "left"),
            (("panah kanan",), "right"),
            (("halaman berikutnya", "page down"), "page_down"),
            (("halaman sebelumnya", "page up"), "page_up"),
            (("hapus kata",), "delete_word"),
        ]
        for phrases, action_key in hotkey_phrases:
            if lower in phrases:
                ok, msg = input_ctrl.run_window_action(action_key)
                return RouteResult(handled=True, success=ok, reply=msg)

        # ------------------------------------------------------------------
        # 8. Pencarian Google / YouTube / Wikipedia
        # ------------------------------------------------------------------
        m = re.match(r"^(?:cari|carikan|cariin|putar|putarkan|putarin|setel|mainkan)\s+(.+?)\s+di\s+(?:youtube|yutub)$", cmd, flags=re.IGNORECASE)
        if not m:
            m = re.match(r"^(?:cari|carikan|cariin|putar|putarkan|putarin|setel|mainkan)\s+di\s+(?:youtube|yutub)\s+(.+)$", cmd, flags=re.IGNORECASE)
        if m:
            ok, msg = self.apps.search_youtube(m.group(1))
            return RouteResult(handled=True, success=ok, reply=msg)

        m = re.match(r"^(?:cari|carikan|cariin)\s+(.+?)\s+di\s+wikipedia$", cmd, flags=re.IGNORECASE)
        if not m:
            m = re.match(r"^(?:cari|carikan|cariin)\s+di\s+wikipedia\s+(.+)$", cmd, flags=re.IGNORECASE)
        if m:
            ok, msg = self.apps.search_wikipedia(m.group(1))
            return RouteResult(handled=True, success=ok, reply=msg)

        m = re.match(r"^(?:cari|carikan|cariin)\s+(.+?)\s+di\s+(?:google|gugel)$", cmd, flags=re.IGNORECASE)
        if not m:
            m = re.match(r"^(?:cari|carikan|cariin)\s+di\s+(?:google|gugel)\s+(.+)$", cmd, flags=re.IGNORECASE)
        if not m:
            m = re.match(r"^(?:google|googling|gugel)\s+(.+)$", cmd, flags=re.IGNORECASE)
        if m:
            ok, msg = self.apps.search_google(m.group(1))
            return RouteResult(handled=True, success=ok, reply=msg)

        # ------------------------------------------------------------------
        # 9. File & Folder
        # ------------------------------------------------------------------
        # Buka hasil pencarian nomor X
        m = re.match(r"^buka\s+(?:hasil\s+)?(?:nomor|no|ke)\s+([a-z0-9]+)$", lower)
        if m:
            idx = parse_indonesian_number(m.group(1))
            if idx is not None:
                ok, msg = self.files.open_search_result(idx)
                return RouteResult(handled=True, success=ok, reply=msg)

        # Buat folder ... [di ...]
        m = re.match(r"^buat(?:kan)?\s+folder\s+(.+?)\s+di\s+(?:folder\s+)?(.+)$", cmd, flags=re.IGNORECASE)
        if m:
            ok, msg = self.files.create_folder(m.group(1), m.group(2))
            return RouteResult(handled=True, success=ok, reply=msg)
        m = re.match(r"^buat(?:kan)?\s+folder\s+(.+)$", cmd, flags=re.IGNORECASE)
        if m:
            ok, msg = self.files.create_folder(m.group(1), "desktop")
            return RouteResult(handled=True, success=ok, reply=msg)

        # Ganti nama file/folder X menjadi Y
        m = re.match(
            r"^(?:ganti\s+nama|ubah\s+nama|rename)\s+(?:file\s+|folder\s+)?(.+?)\s+(?:menjadi|jadi|ke)\s+(.+)$",
            cmd,
            flags=re.IGNORECASE,
        )
        if m:
            ok, msg = self.files.rename_item(m.group(1), m.group(2))
            return RouteResult(handled=True, success=ok, reply=msg)

        # Pindahkan file/folder X ke folder Y
        m = re.match(
            r"^(?:pindahkan|pindah)\s+(?:file\s+|folder\s+)?(.+?)\s+ke\s+(?:folder\s+)?(.+)$",
            cmd,
            flags=re.IGNORECASE,
        )
        if m:
            ok, msg = self.files.move_item(m.group(1), m.group(2))
            return RouteResult(handled=True, success=ok, reply=msg)

        # Hapus file/folder X (konfirmasi + Recycle Bin!)
        m = re.match(r"^hapus\s+(?:file|folder)\s+(.+)$", cmd, flags=re.IGNORECASE)
        if m:
            target_name = m.group(1).strip()
            found: Optional[Path] = self.files.find_exact_item(target_name)
            if not found:
                return RouteResult(
                    handled=True,
                    success=False,
                    reply=f"Saya tidak menemukan file atau folder bernama {target_name}.",
                )
            return RouteResult(
                handled=True,
                pending_confirmation=PendingConfirmation(
                    prompt=(
                        f"Apakah Anda yakin ingin memindahkan {found.name} di folder "
                        f"{found.parent.name} ke Recycle Bin? Katakan ya atau batal."
                    ),
                    execute=lambda p=found: self.files.trash_item(p),
                ),
            )

        # Cari file ... [di folder ...]
        m = re.match(
            r"^(?:cari|carikan)\s+(?:file|folder|dokumen)\s+(.+?)\s+di\s+(?:folder\s+)?(.+)$",
            cmd,
            flags=re.IGNORECASE,
        )
        if m:
            ok, msg = self.files.search_files(m.group(1), m.group(2))
            return RouteResult(handled=True, success=ok, reply=msg)
        m = re.match(r"^(?:cari|carikan)\s+(?:file|folder|dokumen)\s+(.+)$", cmd, flags=re.IGNORECASE)
        if m:
            ok, msg = self.files.search_files(m.group(1))
            return RouteResult(handled=True, success=ok, reply=msg)

        # Lihat isi folder ...
        m = re.match(r"^(?:lihat|tampilkan|cek)\s+isi\s+folder\s+(.+)$", cmd, flags=re.IGNORECASE)
        if m:
            ok, msg = self.files.list_folder(m.group(1))
            return RouteResult(handled=True, success=ok, reply=msg)

        # Buka folder ...
        m = re.match(r"^(?:buka|bukakan)\s+folder\s+(.+)$", cmd, flags=re.IGNORECASE)
        if m:
            ok, msg = self.files.open_folder(m.group(1))
            return RouteResult(handled=True, success=ok, reply=msg)

        # ------------------------------------------------------------------
        # 10. Buka / tutup aplikasi & website (fleksibel + banyak sekaligus)
        # ------------------------------------------------------------------
        close_verb = r"(?:tutup|tutupin|keluar|keluarin|hentikan|matikan|matiin|close|udahin)"
        open_verb = r"(?:buka|bukakan|bukain|jalankan|jalanin|nyalakan|nyalain|hidupin|aktifkan|aktifin|tampilkan|tampilin|open)"

        m = re.match(rf"^{close_verb}\s+(?:aplikasi\s+)?(.+)$", cmd, flags=re.IGNORECASE)
        if m:
            targets = split_app_targets(m.group(1))
            if len(targets) > 1:
                ok, msg = self.apps.close_apps(targets)
            else:
                ok, msg = self.apps.close_app(targets[0] if targets else m.group(1).strip())
            return RouteResult(handled=True, success=ok, reply=msg)

        m = re.match(rf"^{open_verb}\s+(?:situs|website|web)\s+(.+)$", cmd, flags=re.IGNORECASE)
        if m:
            targets = split_app_targets(m.group(1))
            if len(targets) > 1:
                opened: List[str] = []
                failed: List[str] = []
                for t in targets:
                    ok, _ = self.apps.open_website(t)
                    (opened if ok else failed).append(t)
                if opened and not failed:
                    return RouteResult(handled=True, success=True, reply=f"Membuka {', '.join(opened)}.")
                if opened:
                    return RouteResult(
                        handled=True,
                        success=True,
                        reply=f"Membuka {', '.join(opened)}. Maaf, gagal membuka {', '.join(failed)}.",
                    )
                return RouteResult(handled=True, success=False, reply=f"Maaf, gagal membuka {', '.join(failed)}.")
            ok, msg = self.apps.open_website(m.group(1))
            return RouteResult(handled=True, success=ok, reply=msg)

        m = re.match(rf"^{open_verb}\s+(?:aplikasi\s+)?(.+)$", cmd, flags=re.IGNORECASE)
        if m:
            targets = split_app_targets(m.group(1))
            if len(targets) > 1:
                opened: List[str] = []
                failed: List[str] = []
                for t in targets:
                    clean_t = re.sub(r"^folder\s+", "", t, flags=re.IGNORECASE).strip()
                    if self.files.resolve_folder(clean_t) is not None or t.lower().startswith("folder "):
                        ok, _ = self.files.open_folder(clean_t)
                    else:
                        ok, _ = self.apps.open_app(t)
                    (opened if ok else failed).append(clean_t)
                if opened and not failed:
                    if len(opened) == 2:
                        msg = f"Membuka {opened[0]} dan {opened[1]}."
                    else:
                        msg = f"Membuka {', '.join(opened[:-1])}, dan {opened[-1]}."
                    return RouteResult(handled=True, success=True, reply=msg)
                if opened:
                    return RouteResult(
                        handled=True,
                        success=True,
                        reply=f"Membuka {', '.join(opened)}. Maaf, {', '.join(failed)} tidak ditemukan.",
                    )
                return RouteResult(
                    handled=True,
                    success=False,
                    reply=f"Maaf, saya tidak menemukan aplikasi: {', '.join(failed)}.",
                )

            target = targets[0] if targets else m.group(1).strip()
            # Cek apakah itu nama folder umum
            if self.files.resolve_folder(target) is not None:
                ok, msg = self.files.open_folder(target)
                return RouteResult(handled=True, success=ok, reply=msg)
            ok, msg = self.apps.open_app(target)
            return RouteResult(handled=True, success=ok, reply=msg)

        # Tidak cocok dengan pola cepat -> serahkan ke SumoPod AI (jika aktif)
        return RouteResult(handled=False)

    def _route_japanese(self, cmd: str) -> RouteResult:
        """Menangani perintah suara Bahasa Jepang (日本語)."""
        s = cmd.strip().replace("。", "").replace("、", ",")

        # Volume
        if any(k in s for k in ("ミュート解除", "消音解除")):
            ok, msg = sys_act.set_mute(False)
            return RouteResult(handled=True, success=ok, reply="ミュートを解除しました。" if ok else msg)
        if "ミュート" in s or "消音" in s:
            ok, msg = sys_act.set_mute(True)
            return RouteResult(handled=True, success=ok, reply="ミュートにしました。" if ok else msg)
        if "音量" in s or "ボリューム" in s:
            m_num = re.search(r"(\d{1,3})", s)
            if m_num:
                val = max(0, min(100, int(m_num.group(1))))
                ok, _ = sys_act.set_volume(val)
                return RouteResult(handled=True, success=ok, reply=f"音量を{val}パーセントにしました。")
            if any(k in s for k in ("上げ", "大きく", "アップ")):
                ok, _ = sys_act.change_volume(15)
                return RouteResult(handled=True, success=ok, reply="音量を上げました。")
            if any(k in s for k in ("下げ", "小さく", "ダウン")):
                ok, _ = sys_act.change_volume(-15)
                return RouteResult(handled=True, success=ok, reply="音量を下げました。")

        # Brightness
        if any(k in s for k in ("明るくして", "明るさ上げ", "輝度上げ")):
            ok, _ = sys_act.change_brightness(15)
            return RouteResult(handled=True, success=ok, reply="画面を明るくしました。")
        if any(k in s for k in ("暗くして", "明るさ下げ", "輝度下げ")):
            ok, _ = sys_act.change_brightness(-15)
            return RouteResult(handled=True, success=ok, reply="画面を暗くしました。")

        # Screenshot & lock & info
        if "スクリーンショット" in s or "スクショ" in s:
            ok, _ = sys_act.take_screenshot()
            return RouteResult(handled=True, success=ok, reply="スクリーンショットを保存しました。")
        if "画面ロック" in s or "ロックして" in s:
            ok, _ = sys_act.lock_screen()
            return RouteResult(handled=True, success=ok, reply="画面をロックしました。")
        if "何時" in s or "今の時間" in s:
            import datetime
            now = datetime.datetime.now()
            return RouteResult(handled=True, reply=f"今は{now.hour}時{now.minute}分です。")
        if "バッテリー" in s:
            return RouteResult(handled=True, reply=sys_act.get_battery_status())

        # Search Google / YouTube
        m = re.match(r"^(?:ユーチューブ|youtube)で(.+?)(?:を検索|を調べて|を再生|探して)?$", s, flags=re.IGNORECASE)
        if m:
            q = m.group(1).strip()
            ok, _ = self.apps.search_youtube(q)
            return RouteResult(handled=True, success=ok, reply=f"YouTubeで{q}を検索します。")
        m = re.match(r"^(?:グーグル|google)で(.+?)(?:を検索|を調べて|探して)?$", s, flags=re.IGNORECASE)
        if m:
            q = m.group(1).strip()
            ok, _ = self.apps.search_google(q)
            return RouteResult(handled=True, success=ok, reply=f"Googleで{q}を検索します。")

        # Scroll / click / edit
        if any(k in s for k in ("下にスクロール", "下スクロール")):
            ok, _ = input_ctrl.mouse_scroll("down", 500)
            return RouteResult(handled=True, success=ok, reply="下にスクロールしました。")
        if any(k in s for k in ("上にスクロール", "上スクロール")):
            ok, _ = input_ctrl.mouse_scroll("up", 500)
            return RouteResult(handled=True, success=ok, reply="上にスクロールしました。")
        if s in ("クリック", "左クリック"):
            ok, _ = input_ctrl.mouse_click("left", 1)
            return RouteResult(handled=True, success=ok, reply="クリックしました。")
        if s == "右クリック":
            ok, _ = input_ctrl.mouse_click("right", 1)
            return RouteResult(handled=True, success=ok, reply="右クリックしました。")
        if s in ("コピー",):
            ok, _ = input_ctrl.run_window_action("copy")
            return RouteResult(handled=True, success=ok, reply="コピーしました。")
        if s in ("貼り付け", "ペースト"):
            ok, _ = input_ctrl.run_window_action("paste")
            return RouteResult(handled=True, success=ok, reply="貼り付けました。")

        # Open / close apps (single or multiple separated by と / ,)
        m = re.match(r"^(.+?)を(?:開いて|開く|起動して|起動)$", s)
        if m:
            raw_parts = [p.strip() for p in re.split(r"[と,・]|そして", m.group(1)) if p.strip()]
            targets = [normalize_japanese_app(p) for p in raw_parts]
            if len(targets) > 1:
                ok, _ = self.apps.open_apps(targets)
                return RouteResult(handled=True, success=ok, reply=f"{'、'.join(raw_parts)}を開きます。")
            if targets:
                ok, _ = self.apps.open_app(targets[0])
                return RouteResult(handled=True, success=ok, reply=f"{raw_parts[0]}を開きます。" if ok else f"{raw_parts[0]}が見つかりませんでした。")

        m = re.match(r"^(.+?)を(?:閉じて|閉じる|終了して|終了)$", s)
        if m:
            raw_parts = [p.strip() for p in re.split(r"[と,・]", m.group(1)) if p.strip()]
            targets = [normalize_japanese_app(p) for p in raw_parts]
            if len(targets) > 1:
                ok, _ = self.apps.close_apps(targets)
                return RouteResult(handled=True, success=ok, reply=f"{'、'.join(raw_parts)}を閉じます。")
            if targets:
                ok, _ = self.apps.close_app(targets[0])
                return RouteResult(handled=True, success=ok, reply=f"{raw_parts[0]}を閉じます。" if ok else f"{raw_parts[0]}は起動していません。")

        return RouteResult(handled=False)

    def _route_english(self, cmd: str) -> RouteResult:
        """Menangani perintah suara Bahasa Inggris (English)."""
        s = cmd.strip()
        lower = s.lower()

        # Dictation
        if lower in ("start dictation", "dictation mode", "start typing"):
            return RouteResult(
                handled=True,
                reply="Dictation mode enabled. Say stop dictation to finish.",
                enter_dictation=True,
            )

        # Volume & mute
        if lower in ("unmute", "unmute audio", "turn on sound"):
            ok, _ = sys_act.set_mute(False)
            return RouteResult(handled=True, success=ok, reply="Audio unmuted.")
        if lower in ("mute", "mute audio", "silence"):
            ok, _ = sys_act.set_mute(True)
            return RouteResult(handled=True, success=ok, reply="Audio muted.")
        if "volume" in lower:
            m_num = re.search(r"(\d{1,3})", lower)
            if m_num and any(k in lower for k in ("set", "to", "percent", "%")):
                val = max(0, min(100, int(m_num.group(1))))
                ok, _ = sys_act.set_volume(val)
                return RouteResult(handled=True, success=ok, reply=f"Volume set to {val} percent.")
            if any(k in lower for k in ("up", "increase", "louder", "higher")):
                ok, _ = sys_act.change_volume(15)
                return RouteResult(handled=True, success=ok, reply="Volume turned up.")
            if any(k in lower for k in ("down", "decrease", "lower", "quieter")):
                ok, _ = sys_act.change_volume(-15)
                return RouteResult(handled=True, success=ok, reply="Volume turned down.")

        # Brightness
        if "brightness" in lower:
            m_num = re.search(r"(\d{1,3})", lower)
            if m_num and any(k in lower for k in ("set", "to", "percent", "%")):
                val = max(0, min(100, int(m_num.group(1))))
                ok, _ = sys_act.set_brightness(val)
                return RouteResult(handled=True, success=ok, reply=f"Brightness set to {val} percent.")
            if any(k in lower for k in ("up", "increase", "brighter")):
                ok, _ = sys_act.change_brightness(15)
                return RouteResult(handled=True, success=ok, reply="Brightness increased.")
            if any(k in lower for k in ("down", "decrease", "dimmer", "lower")):
                ok, _ = sys_act.change_brightness(-15)
                return RouteResult(handled=True, success=ok, reply="Brightness decreased.")

        # System info & screenshot & lock
        if lower in ("take screenshot", "take a screenshot", "capture screen"):
            ok, _ = sys_act.take_screenshot()
            return RouteResult(handled=True, success=ok, reply="Screenshot saved.")
        if lower in ("lock screen", "lock pc", "lock computer"):
            ok, _ = sys_act.lock_screen()
            return RouteResult(handled=True, success=ok, reply="Screen locked.")
        if any(p in lower for p in ("what time is it", "current time", "tell me the time")):
            import datetime
            now = datetime.datetime.now()
            return RouteResult(handled=True, reply=f"It is {now.strftime('%H:%M')}.")
        if any(p in lower for p in ("what date is it", "what day is it", "today's date")):
            import datetime
            now = datetime.datetime.now()
            return RouteResult(handled=True, reply=f"Today is {now.strftime('%A, %B %d, %Y')}.")
        if lower in ("battery status", "check battery"):
            return RouteResult(handled=True, reply=sys_act.get_battery_status())
        if lower in ("system status", "check system"):
            return RouteResult(handled=True, reply=sys_act.get_system_status())

        # Search Google / YouTube
        m = re.match(r"^(?:search|play)\s+(.+?)\s+(?:on|in)\s+youtube$", s, flags=re.IGNORECASE)
        if m:
            ok, _ = self.apps.search_youtube(m.group(1))
            return RouteResult(handled=True, success=ok, reply=f"Searching {m.group(1)} on YouTube.")
        m = re.match(r"^search\s+(.+?)\s+(?:on|in)\s+google$", s, flags=re.IGNORECASE)
        if m:
            ok, _ = self.apps.search_google(m.group(1))
            return RouteResult(handled=True, success=ok, reply=f"Searching {m.group(1)} on Google.")

        # Mouse & window shortcuts
        if lower in ("scroll down",):
            ok, _ = input_ctrl.mouse_scroll("down", 500)
            return RouteResult(handled=True, success=ok, reply="Scrolling down.")
        if lower in ("scroll up",):
            ok, _ = input_ctrl.mouse_scroll("up", 500)
            return RouteResult(handled=True, success=ok, reply="Scrolling up.")
        if lower in ("new tab", "open new tab"):
            ok, _ = input_ctrl.run_window_action("new_tab")
            return RouteResult(handled=True, success=ok, reply="New tab opened.")
        if lower in ("close tab",):
            ok, _ = input_ctrl.run_window_action("close_tab")
            return RouteResult(handled=True, success=ok, reply="Tab closed.")
        if lower in ("switch window", "next window"):
            ok, _ = input_ctrl.run_window_action("switch")
            return RouteResult(handled=True, success=ok, reply="Switched window.")
        if lower in ("show desktop",):
            ok, _ = input_ctrl.run_window_action("show_desktop")
            return RouteResult(handled=True, success=ok, reply="Showing desktop.")

        # Open / launch / close multiple apps in English
        m = re.match(r"^(?:launch|start)\s+(.+)$", s, flags=re.IGNORECASE)
        if m:
            targets = [t.strip() for t in re.split(r"\s*(?:,|\band\b|&)\s*", m.group(1), flags=re.IGNORECASE) if t.strip()]
            if len(targets) > 1:
                ok, _ = self.apps.open_apps(targets)
                return RouteResult(handled=True, success=ok, reply=f"Opening {', '.join(targets)}.")
            ok, _ = self.apps.open_app(targets[0])
            return RouteResult(handled=True, success=ok, reply=f"Opening {targets[0]}." if ok else f"I couldn't find {targets[0]}.")

        m = re.match(r"^open\s+(.+)$", s, flags=re.IGNORECASE)
        if m and " and " in m.group(1).lower():
            targets = [t.strip() for t in re.split(r"\s*(?:,|\band\b|&)\s*", m.group(1), flags=re.IGNORECASE) if t.strip()]
            if len(targets) > 1:
                ok, _ = self.apps.open_apps(targets)
                return RouteResult(handled=True, success=ok, reply=f"Opening {', '.join(targets)}.")

        m = re.match(r"^close\s+(.+)$", s, flags=re.IGNORECASE)
        if m and " and " in m.group(1).lower():
            targets = [t.strip() for t in re.split(r"\s*(?:,|\band\b|&)\s*", m.group(1), flags=re.IGNORECASE) if t.strip()]
            if len(targets) > 1:
                ok, _ = self.apps.close_apps(targets)
                return RouteResult(handled=True, success=ok, reply=f"Closing {', '.join(targets)}.")

        return RouteResult(handled=False)
