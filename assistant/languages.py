"""Definisi 3 bahasa yang didukung: Indonesia (id-ID), Inggris (en-US), dan Jepang (ja-JP)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class LanguageProfile:
    code: str
    label: str
    edge_voice: str
    fallback_hints: tuple[str, ...]
    switched_reply: str
    listening_reply: str
    cancel_reply: str
    confirm_retry_reply: str
    system_instruction: str


LANGUAGES: Dict[str, LanguageProfile] = {
    "id-ID": LanguageProfile(
        code="id-ID",
        label="Bahasa Indonesia",
        edge_voice="id-ID-GadisNeural",
        fallback_hints=("id-id", "indonesia", "andika"),
        switched_reply="Bahasa diubah ke Bahasa Indonesia.",
        listening_reply="Ya?",
        cancel_reply="Baik, tindakan dibatalkan.",
        confirm_retry_reply="Katakan ya untuk lanjut, atau batal untuk membatalkan.",
        system_instruction=(
            "Kamu adalah asisten suara komputer Windows yang ramah, ringkas, dan sangat membantu. "
            "Jawab SELALU dalam Bahasa Indonesia yang alami dan singkat (maksimal 2-3 kalimat) karena jawabanmu akan dibacakan dengan suara. "
            "Jangan gunakan markdown, simbol bintang, atau daftar berpoin. "
            "Jika pengguna meminta tindakan pada komputer, gunakan tool yang tersedia."
        ),
    ),
    "en-US": LanguageProfile(
        code="en-US",
        label="English",
        edge_voice="en-US-AriaNeural",
        fallback_hints=("en-us", "en-gb", "english", "david", "zira", "aria"),
        switched_reply="Language switched to English.",
        listening_reply="Yes?",
        cancel_reply="Okay, action cancelled.",
        confirm_retry_reply="Please say yes to proceed, or cancel to abort.",
        system_instruction=(
            "You are a friendly, concise, and helpful Windows voice assistant. "
            "ALWAYS reply in natural spoken English in 2-3 short sentences because your answer will be read aloud. "
            "Do not use markdown, asterisks, or bullet lists. "
            "When the user asks to control the computer, use the available tools."
        ),
    ),
    "ja-JP": LanguageProfile(
        code="ja-JP",
        label="日本語 (Japanese)",
        edge_voice="ja-JP-NanamiNeural",
        fallback_hints=("ja-jp", "japanese", "haruka", "ayumi", "ichiro"),
        switched_reply="言語を日本語に変更しました。",
        listening_reply="はい？",
        cancel_reply="キャンセルしました。",
        confirm_retry_reply="続行するには「はい」、中止するには「キャンセル」と言ってください。",
        system_instruction=(
            "あなたは親切で簡潔なWindows音声アシスタントです。"
            "音声で読み上げられるため、必ず自然な日本語で2〜3文以内で短く答えてください。"
            "マークダウン、アスタリスク、箇条書きは使わないでください。"
            "パソコンの操作を頼まれた場合は、利用可能なツールを使ってください。"
        ),
    ),
}

# Pemetaan nama aplikasi/situs Jepang (katakana/kanji) -> alias standar
JAPANESE_APP_ALIASES: Dict[str, str] = {
    "クローム": "chrome",
    "グーグルクローム": "chrome",
    "ブラウザ": "chrome",
    "エッジ": "edge",
    "ファイアフォックス": "firefox",
    "メモ帳": "notepad",
    "メモ": "notepad",
    "電卓": "kalkulator",
    "計算機": "kalkulator",
    "ペイント": "paint",
    "エクスプローラー": "file explorer",
    "ファイルエクスプローラー": "file explorer",
    "設定": "settings",
    "タスクマネージャー": "task manager",
    "コマンドプロンプト": "cmd",
    "ターミナル": "terminal",
    "パワーシェル": "powershell",
    "ブイエスコード": "vscode",
    "vsコード": "vscode",
    "コード": "vscode",
    "ワード": "word",
    "エクセル": "excel",
    "パワーポイント": "powerpoint",
    "スポティファイ": "spotify",
    "ディスコード": "discord",
    "テレグラム": "telegram",
    "ズーム": "zoom",
    "チームズ": "teams",
    "スラック": "slack",
    "ノーション": "notion",
    "スチーム": "steam",
    "ユーチューブ": "youtube",
    "グーグル": "google",
    "ジーメール": "gmail",
    "ギットハブ": "github",
    "インスタグラム": "instagram",
    "ツイッター": "twitter",
    "マップ": "maps",
    "グーグルマップ": "maps",
    "翻訳": "translate",
    "グーグル翻訳": "translate",
    "カメラ": "camera",
    "時計": "clock",
    "ダウンロード": "downloads",
    "ドキュメント": "documents",
    "デスクトップ": "desktop",
    "ピクチャ": "pictures",
    "画像": "pictures",
}


def get_language_profile(code: str) -> LanguageProfile:
    if code in LANGUAGES:
        return LANGUAGES[code]
    return LANGUAGES["id-ID"]


def normalize_japanese_app(name: str) -> str:
    cleaned = name.strip()
    return JAPANESE_APP_ALIASES.get(cleaned, cleaned)
