"""Operasi file dan folder sederhana (aman dengan Recycle Bin via send2trash)."""

from __future__ import annotations

import logging
import os
import re
import shutil
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from send2trash import send2trash

logger = logging.getLogger(__name__)

SKIP_DIRS = {
    "node_modules",
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    "appdata",
    "$recycle.bin",
    "system volume information",
    "windows",
    "program files",
    "program files (x86)",
}


def _known_folders() -> Dict[str, Path]:
    home = Path.home()
    return {
        "home": home,
        "pengguna": home,
        "desktop": home / "Desktop",
        "layar utama": home / "Desktop",
        "downloads": home / "Downloads",
        "download": home / "Downloads",
        "unduhan": home / "Downloads",
        "documents": home / "Documents",
        "document": home / "Documents",
        "dokumen": home / "Documents",
        "pictures": home / "Pictures",
        "picture": home / "Pictures",
        "gambar": home / "Pictures",
        "foto": home / "Pictures",
        "screenshots": home / "Pictures" / "Screenshots",
        "screenshot": home / "Pictures" / "Screenshots",
        "tangkapan layar": home / "Pictures" / "Screenshots",
        "music": home / "Music",
        "musik": home / "Music",
        "videos": home / "Videos",
        "video": home / "Videos",
    }


def _sanitize_name(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]', "", name).strip().strip(".")
    return cleaned


class FileManager:
    """Mengelola pencarian, pembukaan, pembuatan, pindah, ganti nama, dan hapus aman."""

    def __init__(self) -> None:
        self.last_results: List[Path] = []

    def resolve_folder(self, location: Optional[str]) -> Optional[Path]:
        if not location:
            return None
        raw = location.strip()
        lower = raw.lower()
        known = _known_folders()
        if lower in known:
            return known[lower]
        for key, path in known.items():
            if lower == f"folder {key}":
                return path
        candidate = Path(raw).expanduser()
        if candidate.exists() and candidate.is_dir():
            return candidate
        return None

    def open_folder(self, location: str) -> Tuple[bool, str]:
        folder = self.resolve_folder(location)
        if not folder or not folder.exists():
            # Coba cari di hasil pencarian terakhir
            matches = self.search_files(location, max_results=3)
            if self.last_results:
                target = self.last_results[0]
                try:
                    os.startfile(str(target))  # type: ignore[attr-defined]
                    return True, f"Membuka {target.name}."
                except Exception as exc:
                    logger.warning("Gagal membuka %s: %s", target, exc)
                    return False, f"Maaf, gagal membuka {target.name}."
            return False, f"Maaf, folder {location} tidak ditemukan."

        try:
            os.startfile(str(folder))  # type: ignore[attr-defined]
            return True, f"Membuka folder {folder.name or location}."
        except Exception as exc:
            logger.warning("Gagal membuka folder %s: %s", folder, exc)
            return False, f"Maaf, gagal membuka folder {location}."

    def list_folder(self, location: str = "downloads", limit: int = 10) -> Tuple[bool, str]:
        folder = self.resolve_folder(location) or Path.home() / "Downloads"
        if not folder.exists():
            return False, f"Folder {location} tidak ditemukan."
        try:
            items = sorted(folder.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
            self.last_results = items
            if not items:
                return True, f"Folder {folder.name} sedang kosong."
            names = ", ".join(p.name for p in items[:5])
            extra = f" dan {len(items) - 5} lainnya" if len(items) > 5 else ""
            return True, f"Isi terbaru di {folder.name}: {names}{extra}."
        except Exception as exc:
            logger.warning("Gagal membaca folder %s: %s", folder, exc)
            return False, f"Maaf, gagal membaca isi folder {location}."

    def search_files(
        self,
        query: str,
        location: Optional[str] = None,
        max_results: int = 8,
        timeout_seconds: float = 3.5,
    ) -> Tuple[bool, str]:
        q = query.lower().strip()
        if not q:
            return False, "Nama file apa yang ingin dicari?"

        home = Path.home()
        if location:
            folder = self.resolve_folder(location)
            roots = [folder] if folder and folder.exists() else [home / "Desktop", home / "Documents", home / "Downloads"]
        else:
            roots = [
                home / "Desktop",
                home / "Documents",
                home / "Downloads",
                home / "Pictures",
                home / "Videos",
                home / "Music",
            ]

        deadline = time.monotonic() + timeout_seconds
        found: List[Path] = []
        seen = set()

        for root in roots:
            if not root or not root.exists():
                continue
            base_depth = len(root.parts)
            for dirpath, dirnames, filenames in os.walk(root):
                if time.monotonic() > deadline or len(found) >= max_results:
                    break
                cur_depth = len(Path(dirpath).parts) - base_depth
                if cur_depth >= 4:
                    dirnames[:] = []
                else:
                    dirnames[:] = [
                        d for d in dirnames
                        if not d.startswith(".") and d.lower() not in SKIP_DIRS
                    ]

                for dname in dirnames:
                    if q in dname.lower():
                        p = Path(dirpath) / dname
                        if p not in seen:
                            seen.add(p)
                            found.append(p)
                            if len(found) >= max_results:
                                break

                for fname in filenames:
                    if q in fname.lower():
                        p = Path(dirpath) / fname
                        if p not in seen:
                            seen.add(p)
                            found.append(p)
                            if len(found) >= max_results:
                                break

        self.last_results = found
        if not found:
            return False, f"Saya tidak menemukan file atau folder dengan nama {query}."

        if len(found) == 1:
            return True, f"Ditemukan {found[0].name} di folder {found[0].parent.name}. Katakan buka nomor 1 untuk membukanya."

        top_names = ", ".join(f"{i+1}. {p.name}" for i, p in enumerate(found[:4]))
        return (
            True,
            f"Ditemukan {len(found)} hasil. Teratas: {top_names}. Katakan buka nomor sekian untuk membukanya.",
        )

    def open_search_result(self, index_1based: int) -> Tuple[bool, str]:
        if not self.last_results:
            return False, "Belum ada hasil pencarian sebelumnya."
        idx = index_1based - 1
        if idx < 0 or idx >= len(self.last_results):
            return False, f"Nomor hasil harus antara 1 sampai {len(self.last_results)}."
        target = self.last_results[idx]
        if not target.exists():
            return False, f"File {target.name} sudah tidak ada."
        try:
            os.startfile(str(target))  # type: ignore[attr-defined]
            return True, f"Membuka {target.name}."
        except Exception as exc:
            logger.warning("Gagal membuka hasil %s: %s", target, exc)
            return False, f"Maaf, gagal membuka {target.name}."

    def create_folder(self, name: str, location: Optional[str] = None) -> Tuple[bool, str]:
        safe_name = _sanitize_name(name)
        if not safe_name:
            return False, "Nama folder tidak valid."
        parent = self.resolve_folder(location) or (Path.home() / "Desktop")
        target = parent / safe_name
        try:
            target.mkdir(parents=True, exist_ok=True)
            return True, f"Folder {safe_name} berhasil dibuat di {parent.name}."
        except Exception as exc:
            logger.warning("Gagal membuat folder %s: %s", target, exc)
            return False, f"Maaf, gagal membuat folder {safe_name}."

    def find_exact_item(self, name: str, location: Optional[str] = None) -> Optional[Path]:
        raw = Path(name).expanduser()
        if raw.is_absolute() and raw.exists():
            return raw

        target_lower = name.lower().strip()
        search_dirs: List[Path] = []
        if location:
            resolved = self.resolve_folder(location)
            if resolved:
                search_dirs.append(resolved)
        if not search_dirs:
            home = Path.home()
            search_dirs = [home / "Desktop", home / "Downloads", home / "Documents", home / "Pictures"]

        # Exact match dulu
        for d in search_dirs:
            if not d.exists():
                continue
            for item in d.iterdir():
                if item.name.lower() == target_lower or item.stem.lower() == target_lower:
                    return item

        # Substring match di level pertama
        for d in search_dirs:
            if not d.exists():
                continue
            for item in d.iterdir():
                if target_lower in item.name.lower():
                    return item
        return None

    def rename_item(
        self, old_name: str, new_name: str, location: Optional[str] = None
    ) -> Tuple[bool, str]:
        item = self.find_exact_item(old_name, location)
        if not item:
            return False, f"Saya tidak menemukan {old_name}."
        safe_new = _sanitize_name(new_name)
        if not safe_new:
            return False, "Nama baru tidak valid."
        # Pertahankan ekstensi jika item adalah file dan nama baru tidak menyebut ekstensi
        if item.is_file() and item.suffix and not Path(safe_new).suffix:
            safe_new = safe_new + item.suffix
        dest = item.parent / safe_new
        if dest.exists():
            return False, f"Nama {safe_new} sudah digunakan di folder {item.parent.name}."
        try:
            item.rename(dest)
            return True, f"Berhasil mengganti nama {item.name} menjadi {dest.name}."
        except Exception as exc:
            logger.warning("Gagal rename %s -> %s: %s", item, dest, exc)
            return False, f"Maaf, gagal mengganti nama {item.name}."

    def move_item(
        self, item_name: str, dest_location: str, src_location: Optional[str] = None
    ) -> Tuple[bool, str]:
        item = self.find_exact_item(item_name, src_location)
        if not item:
            return False, f"Saya tidak menemukan {item_name}."
        dest_dir = self.resolve_folder(dest_location)
        if not dest_dir or not dest_dir.exists():
            return False, f"Folder tujuan {dest_location} tidak ditemukan."
        dest = dest_dir / item.name
        if dest.exists():
            return False, f"Di folder {dest_dir.name} sudah ada file bernama {item.name}."
        try:
            shutil.move(str(item), str(dest))
            return True, f"Berhasil memindahkan {item.name} ke folder {dest_dir.name}."
        except Exception as exc:
            logger.warning("Gagal memindahkan %s -> %s: %s", item, dest, exc)
            return False, f"Maaf, gagal memindahkan {item.name}."

    def trash_item(self, target_path: Path) -> Tuple[bool, str]:
        if not target_path.exists():
            return False, f"File atau folder {target_path.name} sudah tidak ditemukan."
        try:
            send2trash(str(target_path))
            return True, f"{target_path.name} sudah dipindahkan ke Recycle Bin."
        except Exception as exc:
            logger.warning("Gagal memindahkan ke Recycle Bin %s: %s", target_path, exc)
            return False, f"Maaf, gagal menghapus {target_path.name}."
