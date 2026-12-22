"""Mengecek apakah Asisten Suara sedang aktif atau belum (dan opsi menghentikan)."""

from __future__ import annotations

import ctypes
import json
import sys
from pathlib import Path

import psutil

BASE_DIR = Path(__file__).resolve().parent
STATUS_FILE = BASE_DIR / "logs" / "status.json"
MUTEX_NAME = "Global\\AsistenSuaraWindowsID_SingleInstance"

STATE_LABELS = {
    "starting": "Memulai...",
    "idle": "Siaga (menunggu wake word)",
    "listening": "Mendengarkan perintah",
    "processing": "Memproses perintah",
    "dictation": "Mode Dikte aktif",
    "confirm": "Menunggu konfirmasi",
    "paused": "Dijeda",
    "stopped": "Berhenti",
}


def is_mutex_active() -> bool:
    if sys.platform != "win32":
        return False
    kernel32 = ctypes.windll.kernel32
    SYNCHRONIZE = 0x00100000
    handle = kernel32.OpenMutexW(SYNCHRONIZE, False, MUTEX_NAME)
    if handle:
        kernel32.CloseHandle(handle)
        return True
    return False


def find_assistant_pids() -> list[int]:
    pids: list[int] = []
    # Cek dari status.json dulu
    if STATUS_FILE.exists():
        try:
            data = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
            pid = data.get("pid")
            if isinstance(pid, int) and psutil.pid_exists(pid):
                proc = psutil.Process(pid)
                cmdline = " ".join(proc.cmdline()).lower()
                if "main.py" in cmdline:
                    pids.append(pid)
        except Exception:
            pass

    # Fallback scan proses python/pythonw yang menjalankan main.py di folder ini
    base_lower = str(BASE_DIR).lower()
    for proc in psutil.process_iter(["pid", "name", "cmdline", "cwd"]):
        try:
            name = (proc.info.get("name") or "").lower()
            if name not in ("python.exe", "pythonw.exe"):
                continue
            cmdline = " ".join(proc.info.get("cmdline") or []).lower()
            cwd = (proc.info.get("cwd") or "").lower()
            if "main.py" in cmdline and (base_lower in cmdline or base_lower == cwd):
                if proc.info["pid"] not in pids:
                    pids.append(proc.info["pid"])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return pids


def read_status_data() -> dict:
    if not STATUS_FILE.exists():
        return {}
    try:
        return json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def show_status() -> int:
    mutex_on = is_mutex_active()
    pids = find_assistant_pids()
    data = read_status_data()
    running = mutex_on or bool(pids)

    print("========================================")
    print("     STATUS ASISTEN SUARA WINDOWS")
    print("========================================")
    if running:
        state_key = data.get("state", "idle")
        state_text = STATE_LABELS.get(state_key, state_key)
        print("  Status   : AKTIF [ON]")
        if pids:
            print(f"  PID      : {', '.join(str(p) for p in pids)}")
        print(f"  Mode     : {state_text}")
        if data.get("detail"):
            print(f"  Detail   : {data['detail']}")
        ai_info = (
            f"SumoPod ({data.get('model', '-')})"
            if data.get("llm_active")
            else "Lokal saja (API key belum diisi)"
        )
        print(f"  Mode AI  : {ai_info}")
        if data.get("updated_at"):
            print(f"  Update   : {data['updated_at']}")
    else:
        print("  Status   : TIDAK AKTIF [OFF]")
        if data.get("updated_at"):
            print(f"  Terakhir : {data['updated_at']}")
        print("  Tips     : Jalankan start.bat untuk mengaktifkan.")
    print("========================================")
    return 0 if running else 1


def stop_assistant() -> int:
    pids = find_assistant_pids()
    if not pids:
        print("Asisten Suara memang sedang tidak aktif.")
        return 0

    stopped = 0
    for pid in pids:
        try:
            proc = psutil.Process(pid)
            proc.terminate()
            proc.wait(timeout=3.0)
            stopped += 1
        except psutil.TimeoutExpired:
            try:
                proc.kill()
                stopped += 1
            except Exception:
                pass
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    if STATUS_FILE.exists():
        try:
            data = read_status_data()
            data["running"] = False
            data["pid"] = None
            data["state"] = "stopped"
            data["detail"] = "Dihentikan lewat stop.bat"
            STATUS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    print(f"Asisten Suara berhasil dihentikan ({stopped} proses).")
    return 0


if __name__ == "__main__":
    if "--stop" in sys.argv:
        raise SystemExit(stop_assistant())
    raise SystemExit(show_status())
