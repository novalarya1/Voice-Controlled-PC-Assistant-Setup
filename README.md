# Asisten Suara Windows (Bahasa Indonesia)

Asisten suara desktop yang berjalan di **system tray** Windows untuk membantu mengoperasikan laptop atau komputer hanya dengan suara dalam **Bahasa Indonesia**.

Menggunakan arsitektur **Hybrid**:
1. **Router Perintah Lokal Cepat**: langsung mengeksekusi perintah umum (aplikasi, volume, kecerahan, screenshot, mouse, keyboard, dikte, file/folder) tanpa jeda.
2. **AI SumoPod (OpenAI-compatible API)** *(opsional tapi direkomendasikan)*: menangani perintah kalimat bebas/natural dengan *function calling* serta menjawab pertanyaan umum secara lisan.

---

## Cara Menjalankan

### 1. Instalasi pertama kali
Klik dua kali **`setup.bat`** (otomatis membuat virtual environment `.venv`, menginstal semua dependensi, dan membuat file `.env`).

### 2. *(Opsional)* Aktifkan AI SumoPod Hybrid
Buka file **`.env`** lalu isi API key Anda (dibuat di dashboard SumoPod pada tab **AI Keys**):
```env
SUMOPOD_API_KEY=sk-isi_api_key_sumopod_anda
SUMOPOD_BASE_URL=https://ai.sumopod.com/v1
SUMOPOD_MODEL=gpt-4o-mini
```
> Ganti `SUMOPOD_MODEL` dengan nama model persis seperti di tab **AI Models** dashboard SumoPod Anda. Tanpa API key pun, semua perintah suara lokal tetap berfungsi penuh.

### 3. Jalankan Asisten
Klik dua kali **`start.bat`**.
- Ikon mikrofon akan muncul di **system tray** (pojok kanan bawah dekat jam):
  - **Hijau**: Siaga menunggu kata panggil (*wake word*)
  - **Biru**: Mendengarkan perintah langsung
  - **Oranye**: Memproses perintah
  - **Ungu**: Mode Dikte aktif
  - **Merah**: Menunggu konfirmasi suara (`ya` / `batal`)
  - **Abu-abu**: Dijeda
- Untuk melihat log langsung di terminal, jalankan: `start.bat --console`

---

## Kata Panggil (Wake Word)
Secara default (bisa diubah di **`config.json`**):
- `"Halo Asisten"`
- `"Hai Asisten"`
- `"Hey Asisten"`
- `"Oke Asisten"`
- `"Asisten"`

Contoh langsung satu kalimat:
> *"Halo Asisten, buka Chrome"*
> *"Halo Asisten, atur volume ke lima puluh persen"*

---

## Daftar Perintah Suara

### Aplikasi & Web
- `"buka chrome"` / `"buka notepad"` / `"buka kalkulator"` / `"buka vscode"` / *(mendukung pintasan Start Menu otomatis)*
- `"tutup chrome"` / `"tutup notepad"`
- `"buka youtube"` / `"buka whatsapp web"` / `"buka github"` / `"buka situs example.com"`
- `"cari resep rendang di google"`
- `"cari lagu akustik di youtube"`
- `"cari sejarah majapahit di wikipedia"`

### Kontrol Sistem
- `"naikkan volume"` / `"turunkan volume"` / `"atur volume ke 60 persen"` / `"bisukan"` / `"aktifkan suara"`
- `"naikkan kecerahan"` / `"turunkan kecerahan"` / `"atur kecerahan ke 80 persen"`
- `"ambil screenshot"` / `"tangkapan layar"` *(disimpan di `Pictures\Screenshots`)*
- `"kunci layar"`
- `"matikan komputer"` / `"restart komputer"` / `"tidurkan komputer"` *(meminta konfirmasi suara dulu)*
- `"batalkan shutdown"`
- `"jam berapa"` / `"tanggal berapa"` / `"cek baterai"` / `"status sistem"`

### Dikte Teks, Keyboard & Mouse
- `"mulai mode dikte"` → bicara bebas untuk mengetik (mendukung `"titik"`, `"koma"`, `"tanda tanya"`, `"baris baru"`, `"hapus kata"`, `"enter"`)
- `"selesai dikte"` → keluar dari mode dikte
- `"ketik halo semua"` → mengetik satu kalimat cepat
- `"klik"` / `"klik kanan"` / `"klik ganda"`
- `"scroll ke bawah"` / `"scroll ke atas"` / `"scroll bawah banyak"`
- `"ganti jendela"` / `"minimalkan jendela"` / `"maksimalkan jendela"` / `"tampilkan desktop"` / `"tutup jendela"`
- `"tab baru"` / `"tutup tab"` / `"tab berikutnya"` / `"refresh"`
- `"salin"` / `"tempel"` / `"potong"` / `"pilih semua"` / `"undo"` / `"redo"` / `"simpan"`

### File & Folder
- `"buka folder Downloads"` / `"buka folder Documents"` / `"buka folder Desktop"` / `"buka folder Pictures"`
- `"lihat isi folder Downloads"`
- `"cari file laporan"` / `"cari file laporan di Documents"`
- `"buka nomor 1"` *(membuka hasil pencarian terakhir)*
- `"buat folder Tugas di Documents"`
- `"ganti nama file lama menjadi baru"`
- `"pindahkan file laporan ke folder Documents"`
- `"hapus file contoh"` *(aman: meminta konfirmasi suara dan memindahkan ke **Recycle Bin**)*

### Kontrol Asisten
- `"apa yang bisa kamu lakukan"` / `"bantuan"`
- `"diam"` / `"berhenti bicara"`
- `"jeda asisten"`
- `"matikan asisten"` *(meminta konfirmasi)*

---

## Catatan Kustomisasi (`config.json`)
- Ubah **`tts.edge_voice`**: `"id-ID-GadisNeural"` (suara perempuan) atau `"id-ID-ArdiNeural"` (suara laki-laki).
- Tambahkan alias aplikasi atau situs favorit Anda di **`custom_apps`** dan **`custom_websites`**.
- Sesuaikan **`audio.min_energy_threshold`** bila mikrofon terlalu sensitif atau kurang sensitif.

## Struktur Folder
```text
d:\AI Agent\
├── main.py              # Entry point (single-instance, tray, overlay, engine)
├── config.json          # Pengaturan wake word, suara, sensitivitas mic
├── .env.example         # Template API key Gemini
├── requirements.txt     # Daftar dependensi Python
├── setup.bat            # Pemasangan otomatis (.venv + pip install)
├── start.bat            # Menjalankan asisten di latar belakang
├── assistant/           # Logika suara, TTS, router lokal, SumoPod AI, tray, overlay
├── actions/             # Aksi aplikasi, sistem, keyboard/mouse, file/folder
└── tests/               # Unit test router perintah Bahasa Indonesia
```
