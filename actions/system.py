"""Kontrol sistem Windows: volume, kecerahan, screenshot, daya, waktu, baterai."""

from __future__ import annotations

import ctypes
import datetime
import logging
import os
import subprocess
from pathlib import Path
from typing import Optional, Tuple

import psutil
from PIL import ImageGrab

logger = logging.getLogger(__name__)

DAYS_ID = [
    "Senin",
    "Selasa",
    "Rabu",
    "Kamis",
    "Jumat",
    "Sabtu",
    "Minggu",
]

MONTHS_ID = [
    "",
    "Januari",
    "Februari",
    "Maret",
    "April",
    "Mei",
    "Juni",
    "Juli",
    "Agustus",
    "September",
    "Oktober",
    "November",
    "Desember",
]


def _get_volume_endpoint():
    """Mengambil interface volume utama Windows (aman untuk multi-thread)."""
    import comtypes
    from pycaw.pycaw import AudioUtilities

    comtypes.CoInitialize()
    speakers = AudioUtilities.GetSpeakers()
    # Kompatibel dengan pycaw versi baru (EndpointVolume) & lama (Activate)
    if hasattr(speakers, "EndpointVolume"):
        return speakers.EndpointVolume
    from ctypes import POINTER, cast
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import IAudioEndpointVolume

    interface = speakers.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return cast(interface, POINTER(IAudioEndpointVolume))


def get_volume() -> Optional[int]:
    try:
        ep = _get_volume_endpoint()
        return int(round(ep.GetMasterVolumeLevelScalar() * 100))
    except Exception as exc:
        logger.warning("Gagal membaca volume: %s", exc)
        return None


def set_volume(percent: int) -> Tuple[bool, str]:
    target = max(0, min(100, int(percent)))
    try:
        ep = _get_volume_endpoint()
        ep.SetMute(0, None)
        ep.SetMasterVolumeLevelScalar(target / 100.0, None)
        return True, f"Volume diatur ke {target} persen."
    except Exception as exc:
        logger.warning("Gagal mengatur volume: %s", exc)
        return False, "Maaf, saya gagal mengatur volume."


def change_volume(delta: int) -> Tuple[bool, str]:
    current = get_volume()
    if current is None:
        return False, "Maaf, saya tidak dapat membaca tingkat volume saat ini."
    return set_volume(current + delta)


def set_mute(muted: bool) -> Tuple[bool, str]:
    try:
        ep = _get_volume_endpoint()
        ep.SetMute(1 if muted else 0, None)
        return True, "Suara dibisukan." if muted else "Suara diaktifkan kembali."
    except Exception as exc:
        logger.warning("Gagal mengubah mute: %s", exc)
        return False, "Maaf, gagal mengubah status bisu."


def get_brightness() -> Optional[int]:
    try:
        import screen_brightness_control as sbc

        vals = sbc.get_brightness()
        if isinstance(vals, list) and vals:
            return int(vals[0])
        if isinstance(vals, (int, float)):
            return int(vals)
        return None
    except Exception as exc:
        logger.warning("Gagal membaca kecerahan: %s", exc)
        return None


def set_brightness(percent: int) -> Tuple[bool, str]:
    target = max(0, min(100, int(percent)))
    try:
        import screen_brightness_control as sbc

        sbc.set_brightness(target)
        return True, f"Kecerahan layar diatur ke {target} persen."
    except Exception as exc:
        logger.warning("Gagal mengatur kecerahan: %s", exc)
        return False, "Maaf, kecerahan layar tidak dapat diubah di perangkat ini."


def change_brightness(delta: int) -> Tuple[bool, str]:
    current = get_brightness()
    if current is None:
        return False, "Maaf, kecerahan layar tidak terbaca pada monitor ini."
    return set_brightness(current + delta)


def take_screenshot(open_folder: bool = False) -> Tuple[bool, str]:
    try:
        pictures = Path.home() / "Pictures" / "Screenshots"
        pictures.mkdir(parents=True, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = pictures / f"Screenshot_{ts}.png"
        image = ImageGrab.grab(all_screens=True)
        image.save(str(filepath))
        if open_folder:
            os.startfile(str(pictures))  # type: ignore[attr-defined]
        return True, f"Tangkapan layar disimpan sebagai {filepath.name}."
    except Exception as exc:
        logger.warning("Gagal mengambil screenshot: %s", exc)
        return False, "Maaf, gagal mengambil tangkapan layar."


def lock_screen() -> Tuple[bool, str]:
    try:
        ctypes.windll.user32.LockWorkStation()
        return True, "Layar dikunci."
    except Exception as exc:
        logger.warning("Gagal mengunci layar: %s", exc)
        return False, "Maaf, gagal mengunci layar."


def sleep_pc() -> Tuple[bool, str]:
    try:
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
        return True, "Komputer akan masuk ke mode tidur."
    except Exception as exc:
        logger.warning("Gagal sleep PC: %s", exc)
        return False, "Maaf, gagal memasukkan komputer ke mode tidur."


def restart_pc() -> Tuple[bool, str]:
    try:
        subprocess.Popen(["shutdown", "/r", "/t", "5"])
        return True, "Komputer akan dimulai ulang dalam 5 detik. Katakan batalkan jika tidak jadi."
    except Exception as exc:
        logger.warning("Gagal restart PC: %s", exc)
        return False, "Maaf, gagal memulai ulang komputer."


def shutdown_pc() -> Tuple[bool, str]:
    try:
        subprocess.Popen(["shutdown", "/s", "/t", "5"])
        return True, "Komputer akan dimatikan dalam 5 detik. Katakan batalkan jika tidak jadi."
    except Exception as exc:
        logger.warning("Gagal shutdown PC: %s", exc)
        return False, "Maaf, gagal mematikan komputer."


def cancel_shutdown() -> Tuple[bool, str]:
    try:
        result = subprocess.run(
            ["shutdown", "/a"],
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        if result.returncode == 0:
            return True, "Proses mematikan atau restart komputer dibatalkan."
        return False, "Tidak ada jadwal mematikan komputer yang aktif."
    except Exception as exc:
        logger.warning("Gagal membatalkan shutdown: %s", exc)
        return False, "Maaf, gagal membatalkan proses."


def get_time_string() -> str:
    now = datetime.datetime.now()
    return f"Sekarang pukul {now.strftime('%H:%M')}."


def get_date_string() -> str:
    now = datetime.datetime.now()
    day_name = DAYS_ID[now.weekday()]
    month_name = MONTHS_ID[now.month]
    return f"Hari ini {day_name}, {now.day} {month_name} {now.year}."


def get_battery_status() -> str:
    battery = psutil.sensors_battery()
    if battery is None:
        return "Perangkat ini sepertinya tidak menggunakan baterai."
    status = "sedang diisi daya" if battery.power_plugged else "tidak diisi daya"
    return f"Baterai saat ini {int(round(battery.percent))} persen dan {status}."


def get_system_status() -> str:
    cpu = psutil.cpu_percent(interval=0.2)
    mem = psutil.virtual_memory().percent
    disk = psutil.disk_usage(Path.home().anchor or "C:\\").percent
    parts = [
        f"Penggunaan CPU {cpu:.0f} persen",
        f"RAM {mem:.0f} persen",
        f"penyimpanan utama terpakai {disk:.0f} persen",
    ]
    battery = psutil.sensors_battery()
    if battery is not None:
        state = "mengisi daya" if battery.power_plugged else "tidak mengisi"
        parts.append(f"baterai {battery.percent:.0f} persen ({state})")
    return "Status sistem: " + ", ".join(parts) + "."
