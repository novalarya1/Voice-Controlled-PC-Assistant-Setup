"""Aksi membuka/menutup aplikasi, website, dan pencarian web."""

from __future__ import annotations

import difflib
import logging
import os
import shutil
import subprocess
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import psutil

logger = logging.getLogger(__name__)

# Alias aplikasi populer (nama lisan -> executable / URI / alias)
BUILTIN_APPS: Dict[str, str] = {
    "notepad": "notepad.exe",
    "catatan": "notepad.exe",
    "buku catatan": "notepad.exe",
    "kalkulator": "calc.exe",
    "calculator": "calc.exe",
    "hitung": "calc.exe",
    "paint": "mspaint.exe",
    "gambar": "mspaint.exe",
    "file explorer": "explorer.exe",
    "explorer": "explorer.exe",
    "penjelajah file": "explorer.exe",
    "cmd": "cmd.exe",
    "command prompt": "cmd.exe",
    "terminal": "wt.exe",
    "powershell": "powershell.exe",
    "settings": "ms-settings:",
    "pengaturan": "ms-settings:",
    "setelan": "ms-settings:",
    "pengaturan windows": "ms-settings:",
    "task manager": "taskmgr.exe",
    "pengelola tugas": "taskmgr.exe",
    "control panel": "control.exe",
    "panel kontrol": "control.exe",
    "snipping tool": "snippingtool.exe",
    "screenshot tool": "snippingtool.exe",
    "chrome": "chrome.exe",
    "google chrome": "chrome.exe",
    "krom": "chrome.exe",
    "krome": "chrome.exe",
    "edge": "msedge.exe",
    "microsoft edge": "msedge.exe",
    "firefox": "firefox.exe",
    "mozilla": "firefox.exe",
    "brave": "brave.exe",
    "opera": "opera.exe",
    "vscode": "code",
    "vs code": "code",
    "vs kode": "code",
    "viscode": "code",
    "vsco": "code",
    "code": "code",
    "visual studio code": "code",
    "word": "winword.exe",
    "microsoft word": "winword.exe",
    "excel": "excel.exe",
    "eksel": "excel.exe",
    "microsoft excel": "excel.exe",
    "powerpoint": "powerpnt.exe",
    "power point": "powerpnt.exe",
    "ppt": "powerpnt.exe",
    "microsoft powerpoint": "powerpnt.exe",
    "spotify": "spotify.exe",
    "spotifi": "spotify.exe",
    "discord": "discord.exe",
    "diskord": "discord.exe",
    "telegram": "telegram.exe",
    "whatsapp": "whatsapp:",
    "watsap": "whatsapp:",
    "whatsap": "whatsapp:",
    "wa": "whatsapp:",
    "noteped": "notepad.exe",
    "file manager": "explorer.exe",
    "kalku": "calc.exe",
    "vlc": "vlc.exe",
    "zoom": "zoom.exe",
    "teams": "msteams:",
    "microsoft teams": "msteams:",
    "slack": "slack.exe",
    "obs": "obs64.exe",
    "steam": "steam.exe",
    "notepad++": "notepad++.exe",
    "notepad plus": "notepad++.exe",
    "laragon": "laragon.exe",
    "xampp": "xampp-control.exe",
    "postman": "postman.exe",
    "figma": "figma.exe",
    "notion": "notion.exe",
    "obsidian": "obsidian.exe",
    "kamera": "microsoft.windows.camera:",
    "camera": "microsoft.windows.camera:",
    "jam": "ms-clock:",
    "clock": "ms-clock:",
    "store": "ms-windows-store:",
    "microsoft store": "ms-windows-store:",
    "wordpad": "write.exe",
}

# Nama proses untuk menutup aplikasi
PROCESS_ALIASES: Dict[str, List[str]] = {
    "chrome": ["chrome.exe"],
    "google chrome": ["chrome.exe"],
    "edge": ["msedge.exe"],
    "microsoft edge": ["msedge.exe"],
    "firefox": ["firefox.exe"],
    "notepad": ["notepad.exe"],
    "catatan": ["notepad.exe"],
    "kalkulator": ["calculatorapp.exe", "calculator.exe", "calc.exe"],
    "calculator": ["calculatorapp.exe", "calculator.exe", "calc.exe"],
    "paint": ["mspaint.exe"],
    "vscode": ["code.exe"],
    "vs code": ["code.exe"],
    "visual studio code": ["code.exe"],
    "word": ["winword.exe"],
    "microsoft word": ["winword.exe"],
    "excel": ["excel.exe"],
    "microsoft excel": ["excel.exe"],
    "powerpoint": ["powerpnt.exe"],
    "microsoft powerpoint": ["powerpnt.exe"],
    "spotify": ["spotify.exe"],
    "discord": ["discord.exe"],
    "telegram": ["telegram.exe"],
    "whatsapp": ["whatsapp.exe", "whatsapp.root.exe"],
    "vlc": ["vlc.exe"],
    "zoom": ["zoom.exe"],
    "obs": ["obs64.exe"],
    "steam": ["steam.exe"],
    "cmd": ["cmd.exe"],
    "command prompt": ["cmd.exe"],
    "powershell": ["powershell.exe"],
    "terminal": ["windowsterminal.exe"],
    "task manager": ["taskmgr.exe"],
    "pengelola tugas": ["taskmgr.exe"],
    "notepad++": ["notepad++.exe"],
}

PROTECTED_PROCESSES = {
    "system",
    "system idle process",
    "registry",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "services.exe",
    "lsass.exe",
    "winlogon.exe",
    "svchost.exe",
    "explorer.exe",
    "dwm.exe",
    "fontdrvhost.exe",
    "python.exe",
    "pythonw.exe",
}

BUILTIN_WEBSITES: Dict[str, str] = {
    "youtube": "https://www.youtube.com",
    "yutub": "https://www.youtube.com",
    "you tube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gugel": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "email": "https://mail.google.com",
    "drive": "https://drive.google.com",
    "google drive": "https://drive.google.com",
    "classroom": "https://classroom.google.com",
    "google classroom": "https://classroom.google.com",
    "docs": "https://docs.google.com",
    "google docs": "https://docs.google.com",
    "sheets": "https://sheets.google.com",
    "google sheets": "https://sheets.google.com",
    "maps": "https://maps.google.com",
    "google maps": "https://maps.google.com",
    "peta": "https://maps.google.com",
    "github": "https://github.com",
    "whatsapp web": "https://web.whatsapp.com",
    "wa web": "https://web.whatsapp.com",
    "instagram": "https://www.instagram.com",
    "ig": "https://www.instagram.com",
    "facebook": "https://www.facebook.com",
    "fb": "https://www.facebook.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "tiktok": "https://www.tiktok.com",
    "tokopedia": "https://www.tokopedia.com",
    "shopee": "https://shopee.co.id",
    "netflix": "https://www.netflix.com",
    "spotify web": "https://open.spotify.com",
    "chatgpt": "https://chatgpt.com",
    "gemini": "https://gemini.google.com",
    "linkedin": "https://www.linkedin.com",
    "reddit": "https://www.reddit.com",
    "wikipedia": "https://id.wikipedia.org",
    "kompas": "https://www.kompas.com",
    "detik": "https://www.detik.com",
    "translate": "https://translate.google.com",
    "google translate": "https://translate.google.com",
    "terjemahan": "https://translate.google.com",
    "canva": "https://www.canva.com",
}


class AppLauncher:
    """Mengelola peluncuran aplikasi Windows (alias + Start Menu) dan website."""

    def __init__(
        self,
        custom_apps: Optional[Dict[str, str]] = None,
        custom_websites: Optional[Dict[str, str]] = None,
    ) -> None:
        self.custom_apps = {k.lower().strip(): v for k, v in (custom_apps or {}).items()}
        self.custom_websites = {
            k.lower().strip(): v for k, v in (custom_websites or {}).items()
        }
        self._start_menu_cache: Dict[str, str] = {}
        self._cache_loaded = False

    def _scan_start_menu(self) -> Dict[str, str]:
        if self._cache_loaded:
            return self._start_menu_cache

        shortcuts: Dict[str, str] = {}
        roots = [
            os.path.join(os.environ.get("PROGRAMDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
            os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
            str(Path.home() / "Desktop"),
            os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Desktop"),
        ]
        skip_keywords = ("uninstall", "hapus", "readme", "help", "documentation", "manual")

        for root in roots:
            if not root or not os.path.isdir(root):
                continue
            for dirpath, _, filenames in os.walk(root):
                for fname in filenames:
                    if not fname.lower().endswith(".lnk"):
                        continue
                    stem = Path(fname).stem.lower().strip()
                    if any(sk in stem for sk in skip_keywords):
                        continue
                    full = os.path.join(dirpath, fname)
                    shortcuts.setdefault(stem, full)

        self._start_menu_cache = shortcuts
        self._cache_loaded = True
        logger.info("Terindeks %d pintasan Start Menu.", len(shortcuts))
        return shortcuts

    def refresh_cache(self) -> None:
        self._cache_loaded = False
        self._start_menu_cache.clear()
        self._scan_start_menu()

    def _launch_target(self, target: str) -> None:
        if target.endswith(":") or "://" in target:
            os.startfile(target)  # type: ignore[attr-defined]
            return

        if os.path.exists(target):
            os.startfile(target)  # type: ignore[attr-defined]
            return

        resolved = shutil.which(target)
        if resolved:
            subprocess.Popen(
                [resolved],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.DETACHED_PROCESS if os.name == "nt" else 0,
            )
            return

        # Penanganan khusus Discord (Squirrel installer di %LOCALAPPDATA%\Discord)
        if target.lower() == "discord.exe":
            discord_updater = os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Discord\Update.exe")
            if discord_updater and os.path.exists(discord_updater):
                subprocess.Popen(
                    [discord_updater, "--processStart", "Discord.exe"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.DETACHED_PROCESS if os.name == "nt" else 0,
                )
                return
            os.startfile("discord://")  # type: ignore[attr-defined]
            return

        # Cek lokasi instalasi umum Windows untuk aplikasi populer
        local_app = os.environ.get("LOCALAPPDATA", "")
        roaming_app = os.environ.get("APPDATA", "")
        common_paths = {
            "chrome.exe": [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                os.path.join(local_app, r"Google\Chrome\Application\chrome.exe"),
            ],
            "msedge.exe": [
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            ],
            "firefox.exe": [
                r"C:\Program Files\Mozilla Firefox\firefox.exe",
                r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
            ],
            "brave.exe": [
                r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
                os.path.join(local_app, r"BraveSoftware\Brave-Browser\Application\brave.exe"),
            ],
            "spotify.exe": [
                os.path.join(roaming_app, r"Spotify\Spotify.exe"),
            ],
            "telegram.exe": [
                os.path.join(roaming_app, r"Telegram Desktop\Telegram.exe"),
            ],
            "notion.exe": [
                os.path.join(local_app, r"Programs\Notion\Notion.exe"),
            ],
            "postman.exe": [
                os.path.join(local_app, r"Postman\Postman.exe"),
            ],
            "figma.exe": [
                os.path.join(local_app, r"Figma\Figma.exe"),
            ],
            "laragon.exe": [
                r"C:\laragon\laragon.exe",
                r"D:\laragon\laragon.exe",
            ],
            "xampp-control.exe": [
                r"C:\xampp\xampp-control.exe",
                r"D:\xampp\xampp-control.exe",
            ],
        }
        for candidate in common_paths.get(target.lower(), []):
            if candidate and os.path.exists(candidate):
                subprocess.Popen(
                    [candidate],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.DETACHED_PROCESS if os.name == "nt" else 0,
                )
                return

        # Coba lewat start shell Windows (mendukung App Paths seperti winword.exe)
        subprocess.Popen(
            ["cmd", "/c", "start", "", target],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )

    def _lookup_app(self, query: str) -> Optional[Tuple[str, str]]:
        q = query.lower().strip()
        if not q:
            return None

        # 1. Custom apps dari config.json (prioritas tertinggi)
        if q in self.custom_apps:
            return q, self.custom_apps[q]

        # 2. Pintasan Start Menu / Desktop exact match (selalu berisi path & argumen asli!)
        shortcuts = self._scan_start_menu()
        if q in shortcuts:
            return q, shortcuts[q]

        # 3. Builtin exact match
        if q in BUILTIN_APPS:
            builtin_target = BUILTIN_APPS[q]
            # Jika target hanya nama .exe tanpa path dan tidak ada di PATH,
            # utamakan pintasan Start Menu jika nama aplikasi cocok
            if not builtin_target.endswith(":") and "://" not in builtin_target and not shutil.which(builtin_target):
                for name, path in shortcuts.items():
                    if q in name:
                        return name, path
            return q, builtin_target

        # 4. Start menu substring match
        for name, path in shortcuts.items():
            if q in name:
                return name, path

        # 5. Fuzzy match gabungan (prioritaskan pintasan asli bila sama)
        all_names = list(self.custom_apps.keys()) + list(shortcuts.keys()) + list(BUILTIN_APPS.keys())
        matches = difflib.get_close_matches(q, all_names, n=1, cutoff=0.62)
        if matches:
            best = matches[0]
            if best in self.custom_apps:
                return best, self.custom_apps[best]
            if best in shortcuts:
                return best, shortcuts[best]
            if best in BUILTIN_APPS:
                return best, BUILTIN_APPS[best]

        return None

    def open_app(self, app_name: str) -> Tuple[bool, str]:
        """Membuka aplikasi berdasarkan nama atau alias."""
        clean = app_name.strip()
        if not clean:
            return False, "Nama aplikasi belum disebutkan."

        # Cek jika sebenarnya pengguna menyebut website populer
        lower = clean.lower()
        if lower in self.custom_websites or lower in BUILTIN_WEBSITES:
            return self.open_website(clean)

        found = self._lookup_app(clean)
        if found:
            label, target = found
            try:
                logger.info("Meluncurkan aplikasi '%s' -> %s", label, target)
                self._launch_target(target)
                return True, f"Membuka {label}."
            except Exception as exc:
                logger.warning("Gagal membuka aplikasi %s (%s): %s", label, target, exc)
                return False, f"Maaf, gagal membuka {label}."

        # Fallback: coba langsung sebagai perintah executable
        resolved = shutil.which(clean)
        if resolved:
            try:
                self._launch_target(resolved)
                return True, f"Membuka {clean}."
            except Exception as exc:
                logger.warning("Gagal membuka %s: %s", clean, exc)

        return False, f"Maaf, saya tidak menemukan aplikasi bernama {clean}."

    def close_app(self, app_name: str) -> Tuple[bool, str]:
        """Menutup aplikasi yang sedang berjalan."""
        q = app_name.lower().strip()
        if not q:
            return False, "Nama aplikasi yang ingin ditutup belum disebutkan."

        targets = PROCESS_ALIASES.get(q)
        if not targets:
            guess = q if q.endswith(".exe") else f"{q}.exe"
            targets = [guess]

        my_pid = os.getpid()
        closed_count = 0
        matched_names = set()

        for proc in psutil.process_iter(["pid", "name"]):
            try:
                pname = (proc.info["name"] or "").lower()
                pid = proc.info["pid"]
                if pid == my_pid or pname in PROTECTED_PROCESSES:
                    continue
                if pname in targets or (len(q) >= 4 and q in pname and not any(p in pname for p in PROTECTED_PROCESSES)):
                    proc.terminate()
                    matched_names.add(proc.info["name"] or pname)
                    closed_count += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        if closed_count > 0:
            label = ", ".join(sorted(matched_names))
            return True, f"Menutup {app_name} ({label})."
        return False, f"Aplikasi {app_name} sepertinya sedang tidak berjalan."

    def open_website(self, site: str) -> Tuple[bool, str]:
        """Membuka situs web populer atau URL langsung di browser default."""
        raw = site.strip()
        lower = raw.lower()

        url: Optional[str] = None
        if lower in self.custom_websites:
            url = self.custom_websites[lower]
        elif lower in BUILTIN_WEBSITES:
            url = BUILTIN_WEBSITES[lower]
        elif "." in raw and " " not in raw:
            url = raw if raw.startswith(("http://", "https://")) else f"https://{raw}"
        else:
            # Fuzzy match website populer
            keys = list(self.custom_websites.keys()) + list(BUILTIN_WEBSITES.keys())
            matches = difflib.get_close_matches(lower, keys, n=1, cutoff=0.72)
            if matches:
                best = matches[0]
                url = self.custom_websites.get(best) or BUILTIN_WEBSITES.get(best)
                raw = best

        if not url:
            return self.search_google(raw)

        try:
            webbrowser.open(url)
            return True, f"Membuka {raw}."
        except Exception as exc:
            logger.warning("Gagal membuka situs %s: %s", url, exc)
            return False, f"Maaf, gagal membuka {raw}."

    def search_google(self, query: str) -> Tuple[bool, str]:
        q = query.strip()
        if not q:
            return False, "Apa yang ingin dicari di Google?"
        url = f"https://www.google.com/search?q={urllib.parse.quote_plus(q)}"
        webbrowser.open(url)
        return True, f"Mencari {q} di Google."

    def search_youtube(self, query: str) -> Tuple[bool, str]:
        q = query.strip()
        if not q:
            return False, "Apa yang ingin dicari di YouTube?"
        url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(q)}"
        webbrowser.open(url)
        return True, f"Mencari {q} di YouTube."

    def search_wikipedia(self, query: str) -> Tuple[bool, str]:
        q = query.strip()
        if not q:
            return False, "Apa yang ingin dicari di Wikipedia?"
        url = f"https://id.wikipedia.org/wiki/Special:Search?search={urllib.parse.quote_plus(q)}"
        webbrowser.open(url)
        return True, f"Mencari {q} di Wikipedia."

    def open_apps(self, app_names: List[str]) -> Tuple[bool, str]:
        """Membuka beberapa aplikasi atau website sekaligus."""
        cleaned = [n.strip() for n in app_names if n and n.strip()]
        if not cleaned:
            return False, "Nama aplikasi belum disebutkan."
        if len(cleaned) == 1:
            return self.open_app(cleaned[0])

        opened: List[str] = []
        failed: List[str] = []
        for name in cleaned:
            ok, _ = self.open_app(name)
            if ok:
                opened.append(name)
            else:
                failed.append(name)

        if opened and not failed:
            if len(opened) == 2:
                return True, f"Membuka {opened[0]} dan {opened[1]}."
            joined = ", ".join(opened[:-1]) + f", dan {opened[-1]}"
            return True, f"Membuka {joined}."
        if opened and failed:
            return (
                True,
                f"Membuka {', '.join(opened)}. Maaf, {', '.join(failed)} tidak ditemukan.",
            )
        return False, f"Maaf, saya tidak menemukan aplikasi: {', '.join(failed)}."

    def close_apps(self, app_names: List[str]) -> Tuple[bool, str]:
        """Menutup beberapa aplikasi sekaligus."""
        cleaned = [n.strip() for n in app_names if n and n.strip()]
        if not cleaned:
            return False, "Nama aplikasi yang ingin ditutup belum disebutkan."
        if len(cleaned) == 1:
            return self.close_app(cleaned[0])

        closed: List[str] = []
        not_running: List[str] = []
        for name in cleaned:
            ok, _ = self.close_app(name)
            if ok:
                closed.append(name)
            else:
                not_running.append(name)

        if closed and not not_running:
            return True, f"Menutup {', '.join(closed)}."
        if closed and not_running:
            return (
                True,
                f"Menutup {', '.join(closed)}. {', '.join(not_running)} sepertinya sedang tidak berjalan.",
            )
        return False, f"Aplikasi {', '.join(not_running)} sepertinya sedang tidak berjalan."
