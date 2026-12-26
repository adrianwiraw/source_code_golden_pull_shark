# Shark Bot

Bot untuk membuat perubahan otomatis dan mengelola pull request pada satu repositori GitHub. Backend FastAPI menjalankan bot dan API; dashboard Flask menyediakan antarmuka kontrol. Bot berjalan dengan batas harian, batas per jam, jeda minimum, dan jendela waktu.

> **Penting:** `BOT_DRY_RUN=true` adalah mode yang disarankan untuk pengujian. Loop bot mulai otomatis saat aplikasi berjalan. Jika dry-run dinonaktifkan, bot dapat membuat perubahan, membuka pull request, dan mencoba me-merge-nya tanpa menunggu tombol `run`. Periksa konfigurasi dan izin token sebelum mengaktifkan mode live.

## Persyaratan

- Git dan Docker Desktop dengan Docker Compose v2, untuk instalasi lokal.
- Personal access token GitHub dengan akses ke repositori tujuan.
- Python 3.12, jika menjalankan test di luar Docker.

## Siapkan repo staging

Jalankan dan verifikasi bot pada repositori staging khusus sebelum mengarahkannya ke repositori lain:

1. Buat repositori GitHub terpisah, misalnya `repo-staging`. Gunakan repositori private jika tidak ada alasan untuk membuatnya publik.
2. Pastikan repositori memiliki branch dasar, biasanya `main`. Inisialisasi dengan README saat membuat repositori jika belum memiliki commit.
3. Buat fine-grained personal access token yang dibatasi hanya ke repositori staging tersebut. Jangan gunakan token produksi untuk pengujian.
4. Isi `BOT_OWNER` dengan pemilik repositori staging dan `BOT_REPO` dengan nama repositorinya. Contoh di `.env.example` menggunakan `repo-staging`.
5. Biarkan `BOT_DRY_RUN=true`. Dalam mode ini bot hanya mencatat simulasi dan tidak membuat branch atau PR. Setelah simulasi diperiksa, jika ingin menguji operasi GitHub live, tetap arahkan konfigurasi dan token ke repo staging.

Jangan arahkan bot ke repositori produksi atau mengubah `BOT_DRY_RUN=false` sebelum konfigurasi, izin token, dan kebijakan merge diperiksa.

## Instalasi dan menjalankan secara lokal

1. Clone repositori aplikasi dan masuk ke foldernya:

   ```powershell
   git clone https://github.com/adrianwiraw/source_golden_pull_shark.git
   Set-Location source_golden_pull_shark
   ```

   Jika repositori sudah ada di komputer, cukup buka terminal di folder tersebut.
2. Buat file konfigurasi lokal dari template:

   ```powershell
   if (-not (Test-Path .env)) { Copy-Item .env.example .env }
   ```

3. Edit `.env`. Ganti `BOT_GH_TOKEN`, `BOT_OWNER`, dan `BOT_REPO` dengan token serta detail repo staging. Ganti placeholder `BOT_API_TOKEN` dengan secret acak minimal 32 karakter (cara membuatnya ada di bagian [GitHub token](#github-token)). Biarkan `BOT_DRY_RUN=true` untuk pemeriksaan awal. Jangan commit `.env` atau membagikan token.
4. Pastikan Docker Desktop aktif, lalu build dan jalankan kedua service:

   ```powershell
   docker compose up --build
   ```

5. Verifikasi layanan:
   - Buka [http://localhost:8000/health](http://localhost:8000/health); respons yang diharapkan adalah `{"ok":true}`.
   - Buka [http://localhost:5000](http://localhost:5000), masukkan `BOT_API_TOKEN`, lalu periksa status bot dan pastikan `dry_run` bernilai `true`.
   - Periksa log untuk memastikan backend dan dashboard berjalan tanpa error:

     ```powershell
     docker compose logs -f bot frontend
     ```

   Bot memulai loop otomatis saat aplikasi berjalan. Dengan `BOT_DRY_RUN=true`, loop hanya mensimulasikan percobaan; bot tidak mengubah repo GitHub.
6. Hentikan service dengan `Ctrl+C`. Data SQLite tersimpan di `./data/bot.db` dan tetap ada setelah container dihentikan. Untuk menjalankan lagi, gunakan `docker compose up` dari folder repositori.

Jika Docker Compose gagal karena `.env` tidak ada, pastikan langkah 2 sudah dilakukan. Jika bot tidak bisa mengakses GitHub, periksa token, pemilik/nama repositori, dan keberadaan branch dasar.

### Variabel konfigurasi

| Variabel | Kegunaan |
| --- | --- |
| `BOT_GH_TOKEN` | Token GitHub untuk akses API. |
| `BOT_OWNER` | Pemilik akun atau organisasi repositori staging. |
| `BOT_REPO` | Nama repositori tujuan; gunakan repo staging saat pengujian. |
| `BOT_API_TOKEN` | Secret untuk dashboard dan endpoint API; minimal 32 karakter. |
| `BOT_BASE_BRANCH` | Branch dasar pull request, biasanya `main`, yang harus sudah ada. |
| `BOT_TARGET_PRS` | Target total PR, default contoh `1024`. |
| `BOT_TARGET_DATE` | Tenggat opsional. Kosong berarti target harian mengikuti batas harian. |
| `BOT_DAILY_CAP` | Batas PR harian; contoh `50`. |
| `BOT_HARD_MAX` | Batas atas tambahan untuk batas harian; contoh `60`. |
| `BOT_MAX_PR_PER_HOUR` | Batas PR dalam satu jam; contoh `20`. |
| `BOT_MIN_GAP_S` | Jeda minimum antar percobaan dalam detik; `900` berarti 15 menit. |
| `BOT_CONTENT_BUDGET_PER_HOUR` | Batas permintaan API pembuat konten per jam. |
| `BOT_MAX_FAIL_STREAK` | Jumlah kegagalan berturut-turut sebelum bot berhenti sementara. |
| `BOT_WINDOW_START_HOUR` / `BOT_WINDOW_END_HOUR` | Jam operasional, format 24 jam. |
| `BOT_TZ` | Zona waktu jadwal, contoh `Asia/Jakarta`. |
| `BOT_DRY_RUN` | `true` untuk simulasi; `false` mengizinkan operasi GitHub live. |

Nilai contoh saat ini membatasi bot hingga 50 PR per hari dengan jeda minimum 15 menit, pada pukul 09.00-23.00 WIB. Batas harian adalah batas maksimum, bukan jaminan jumlah PR.

### GitHub token

Fine-grained personal access token yang dibatasi ke repositori tujuan lebih disarankan daripada classic token. Bot memerlukan akses baca/tulis `Contents`, `Pull requests`, dan `Issues` untuk alur yang membuat branch, mengubah file, membuat PR, menambah label, dan mencoba merge. Izin akhir juga bergantung pada aturan repositori dan organisasi.

Buat API token lokal dengan:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Salin hasilnya ke `BOT_API_TOKEN` di `.env`, menggantikan placeholder contoh. Jangan masukkan token tersebut ke chat atau commit ke Git.

## API

Dashboard Flask `/` dapat dibuka tanpa token, tetapi memerlukan `BOT_API_TOKEN` untuk membaca status atau menjalankan kontrol. Flask meneruskan header bearer ke API FastAPI:

```text
Authorization: Bearer <BOT_API_TOKEN>
```

| API FastAPI | Fungsi |
| --- | --- |
| `GET /status` | Status bot, kuota, dan mode simulasi. |
| `GET /runs` | Riwayat percobaan. |
| `POST /run` | Meminta satu percobaan; tetap simulasi jika `BOT_DRY_RUN=true`. |
| `POST /pause` | Menghentikan loop sementara. |
| `POST /resume` | Melanjutkan loop dan mengosongkan penghitung kegagalan. |
| `GET /health` | Health check tanpa autentikasi untuk platform deployment. |

Browser menyimpan token di `sessionStorage` untuk tab saat ini saja. Flask hanya mem-proxy rute API yang diizinkan dan tidak menyediakan proxy URL arbitrer. Jika `BOT_API_TOKEN` kosong, API menolak akses. Saat startup menemukan run lama yang belum selesai, bot tidak menutup PR atau menghapus branch secara otomatis; bot berhenti sementara dan mencatat `recovery_required` agar repositori dapat diperiksa manual.

## Deploy ke Railway

Deploy sebagai **dua service terpisah** dari repo aplikasi yang sama. Konfigurasikan `BOT_OWNER`, `BOT_REPO`, dan token GitHub agar mengarah ke repo staging terlebih dahulu:

1. **Bot API:** gunakan Dockerfile root. Tambahkan Volume dengan mount path **`/app/data`**, karena SQLite berada di `/app/data/bot.db`. Jangan buat domain publik untuk service ini; gunakan private networking.
2. **Dashboard:** tambahkan service kedua dari repo yang sama dan set Dockerfile path ke **`frontend/Dockerfile`**. Generate domain publik hanya untuk service dashboard.
3. Isi variabel di tab **Variables** masing-masing service. Jangan mengandalkan `.env` lokal, karena `.env` diabaikan Git:
   - Service bot memerlukan `BOT_GH_TOKEN`, `BOT_OWNER`, `BOT_REPO`, `BOT_API_TOKEN`, `BOT_DRY_RUN`, serta batas/jadwal yang diinginkan.
   - Service dashboard memerlukan nilai `BOT_API_TOKEN` yang sama dan `BOT_API_URL` yang menunjuk ke alamat private service bot, misalnya `http://<nama-private-service-bot>:8000`.
4. Biarkan `BOT_DRY_RUN=true` selama verifikasi. Untuk pengujian operasi GitHub live, pertahankan repo staging dan token yang dibatasi ke repo itu. Bot memerlukan branch dasar yang sudah ada di GitHub.
5. Untuk health check, gunakan `/health` pada service bot dan `/` pada dashboard. Kedua Dockerfile bind ke `0.0.0.0` dan menggunakan `PORT` yang diberikan Railway.

`docker-compose.yml` ditujukan untuk lokal; kedua port hanya dipublikasikan pada localhost. Jangan membuat service bot publik. Mengubah `BOT_DRY_RUN=false` mengizinkan loop otomatis dan kontrol manual untuk melakukan operasi GitHub serta mencoba merge otomatis. Sebelum melakukannya, pastikan service bot masih menunjuk ke repo staging dan pahami bahwa bot akan mencoba merge PR.

## Menjalankan test

Di Windows PowerShell, buat virtual environment dan pasang dependensi aplikasi serta frontend:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt -r frontend/requirements.txt
python -m unittest discover -s tests -v
```

Jika PowerShell menolak aktivasi virtual environment, jalankan perintah aktivasi yang sesuai dengan kebijakan eksekusi lokal Anda atau gunakan terminal lain. Perintah ini hanya untuk test; untuk menjalankan aplikasi lokal, ikuti alur Docker Compose di atas.
