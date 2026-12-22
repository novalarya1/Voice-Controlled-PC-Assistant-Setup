"""Unit test untuk parser perintah Bahasa Indonesia dan wake word."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from assistant.listener import extract_wake_word
from assistant.local_router import LocalCommandRouter, parse_indonesian_number


class TestHelpers(unittest.TestCase):
    def test_parse_indonesian_number(self):
        self.assertEqual(parse_indonesian_number("50 persen"), 50)
        self.assertEqual(parse_indonesian_number("lima puluh persen"), 50)
        self.assertEqual(parse_indonesian_number("dua puluh lima"), 25)
        self.assertEqual(parse_indonesian_number("tujuh belas"), 17)
        self.assertEqual(parse_indonesian_number("sepuluh"), 10)
        self.assertEqual(parse_indonesian_number("seratus"), 100)
        self.assertEqual(parse_indonesian_number("nomor kedua"), 2)
        self.assertIsNone(parse_indonesian_number("halo dunia"))

    def test_extract_wake_word(self):
        wake_words = ["halo asisten", "hai asisten", "asisten"]
        found, rest = extract_wake_word("Halo Asisten, buka chrome", wake_words)
        self.assertTrue(found)
        self.assertEqual(rest, "buka chrome")

        found, rest = extract_wake_word("hai asisten", wake_words)
        self.assertTrue(found)
        self.assertEqual(rest, "")

        found, rest = extract_wake_word("selamat pagi semua", wake_words)
        self.assertFalse(found)
        self.assertEqual(rest, "")


class TestLocalCommandRouter(unittest.TestCase):
    def setUp(self):
        self.apps = MagicMock()
        self.apps.open_app.return_value = (True, "Membuka chrome.")
        self.apps.open_apps.return_value = (True, "Membuka beberapa aplikasi.")
        self.apps.close_app.return_value = (True, "Menutup chrome.")
        self.apps.close_apps.return_value = (True, "Menutup beberapa aplikasi.")
        self.apps.open_website.return_value = (True, "Membuka youtube.")
        self.apps.search_google.return_value = (True, "Mencari di Google.")
        self.apps.search_youtube.return_value = (True, "Mencari di YouTube.")

        self.files = MagicMock()
        self.files.resolve_folder.return_value = None
        self.files.open_folder.return_value = (True, "Membuka folder Downloads.")
        self.files.search_files.return_value = (True, "Ditemukan 1 hasil.")
        self.files.create_folder.return_value = (True, "Folder dibuat.")
        self.files.open_search_result.return_value = (True, "Membuka hasil.")

        self.router = LocalCommandRouter(self.apps, self.files)

    def test_open_app_with_polite_prefix(self):
        res = self.router.route("Tolong bukakan Chrome dong")
        self.assertTrue(res.handled)
        self.apps.open_app.assert_called_once_with("Chrome")

    def test_search_youtube_and_google(self):
        res = self.router.route("cari lagu jazz di youtube")
        self.assertTrue(res.handled)
        self.apps.search_youtube.assert_called_once_with("lagu jazz")

        res2 = self.router.route("carikan di google resep nasi goreng")
        self.assertTrue(res2.handled)
        self.apps.search_google.assert_called_once_with("resep nasi goreng")

    @patch("assistant.local_router.sys_act.set_volume", return_value=(True, "Volume diatur ke 40 persen."))
    def test_volume_set_words(self, mock_vol):
        res = self.router.route("atur volume ke empat puluh persen")
        self.assertTrue(res.handled)
        mock_vol.assert_called_once_with(40)

    @patch("assistant.local_router.sys_act.set_volume", return_value=(True, "Volume diatur ke 65 persen."))
    def test_volume_direct_phrase(self, mock_vol):
        res = self.router.route("volume 65 persen")
        self.assertTrue(res.handled)
        mock_vol.assert_called_once_with(65)

    def test_shutdown_requires_confirmation(self):
        res = self.router.route("matikan komputer")
        self.assertTrue(res.handled)
        self.assertIsNotNone(res.pending_confirmation)

    def test_dictation_mode_and_exit(self):
        res = self.router.route("mulai mode dikte")
        self.assertTrue(res.handled)
        self.assertTrue(res.enter_dictation)

        res_exit = self.router.route_dictation("selesai dikte")
        self.assertTrue(res_exit.handled)
        self.assertTrue(res_exit.exit_dictation)

    def test_create_folder_and_open_result(self):
        res = self.router.route("buat folder Proyek Baru di Documents")
        self.assertTrue(res.handled)
        self.files.create_folder.assert_called_once_with("Proyek Baru", "Documents")

        res_idx = self.router.route("buka nomor dua")
        self.assertTrue(res_idx.handled)
        self.files.open_search_result.assert_called_once_with(2)

    def test_open_multiple_apps(self):
        res = self.router.route("buka chrome, notepad, dan vscode")
        self.assertTrue(res.handled)
        self.assertTrue(res.success)
        self.assertEqual(self.apps.open_app.call_count, 3)
        self.assertIn("chrome", res.reply.lower())
        self.assertIn("notepad", res.reply.lower())
        self.assertIn("vscode", res.reply.lower())

    def test_close_multiple_apps(self):
        self.apps.close_apps.return_value = (True, "Menutup chrome, discord.")
        res = self.router.route("tutup chrome dan discord")
        self.assertTrue(res.handled)
        self.apps.close_apps.assert_called_once_with(["chrome", "discord"])

    def test_casual_flexible_phrases(self):
        res = self.router.route("gua mau bukain chrome sama viscode dong bro")
        self.assertTrue(res.handled)
        self.assertEqual(self.apps.open_app.call_count, 2)

        res2 = self.router.route("setel lagu santai di yutub ya")
        self.assertTrue(res2.handled)
        self.apps.search_youtube.assert_called_with("lagu santai")

        res3 = self.router.route("tutupin chrome")
        self.assertTrue(res3.handled)
        self.apps.close_app.assert_called_with("chrome")

    def test_repeated_verb_and_duplicate_app(self):
        res = self.router.route("buka Chrome buka Chrome")
        self.assertTrue(res.handled)
        self.apps.open_app.assert_called_once_with("Chrome")

        self.apps.open_app.reset_mock()
        res2 = self.router.route("buka Chrome buka VS Code")
        self.assertTrue(res2.handled)
        self.assertEqual(self.apps.open_app.call_count, 2)

    def test_switch_languages_by_voice(self):
        self.assertEqual(self.router.route("ganti bahasa inggris").switch_language, "en-US")
        self.assertEqual(self.router.route("switch to japanese").switch_language, "ja-JP")
        self.assertEqual(self.router.route("インドネシア語にして").switch_language, "id-ID")

    def test_english_commands(self):
        res = self.router.route("open chrome and vscode")
        self.assertTrue(res.handled)
        self.apps.open_apps.assert_called_with(["chrome", "vscode"])

        res2 = self.router.route("search lo-fi music on youtube")
        self.assertTrue(res2.handled)
        self.apps.search_youtube.assert_called_with("lo-fi music")

    def test_japanese_commands(self):
        res = self.router.route("クロームとディスコードを開いて")
        self.assertTrue(res.handled)
        self.apps.open_apps.assert_called_with(["chrome", "discord"])

        res2 = self.router.route("ユーチューブでアニメを検索")
        self.assertTrue(res2.handled)
        self.apps.search_youtube.assert_called_with("アニメ")

    def test_unknown_falls_back_to_llm(self):
        res = self.router.route("ceritakan fakta menarik tentang planet mars")
        self.assertFalse(res.handled)


if __name__ == "__main__":
    unittest.main()
