# AMBA — Rekomendasi Film dengan RAG

AMBA adalah chatbot Streamlit untuk membantu pengguna menemukan film dan serial dari basis data CSV. Aplikasi menggunakan **Retrieval-Augmented Generation (RAG)**: mencari informasi yang cocok dari data film terlebih dahulu, lalu mengirimkan potongan hasil pencarian bersama pertanyaan ke model AI.

## Struktur proyek

```text
.
├── app.py                         # Aplikasi Streamlit, chat, pengaturan model, dan alur RAG
├── pages/
│   └── 1_Dashboard.py             # Dashboard pemakaian token dan aktivitas RAG
├── data/
│   ├── film/
│   │   └── movies.csv             # Basis pengetahuan film dan serial
│   ├── dokumen/                   # Teks dokumen yang diunggah, tersimpan per obrolan
│   ├── log.csv                    # Log request dan hasil eksperimen (dibuat aplikasi)
│   └── pemakaian.csv              # Catatan token request (dibuat aplikasi)
├── evaluasi_rag.py                # Evaluasi retrieval tanpa memanggil model untuk jawaban
├── tes_rag.py                     # Tes unit parser CSV, BM25, semantik, dan dokumen
├── gambar/
│   └── logo_amba.png              # Logo AMBA
├── .streamlit/
│   └── config.toml                # Konfigurasi tampilan Streamlit
├── .env                           # API key lokal, tidak dimasukkan ke Git
└── requirements.txt               # Dependensi Python
```

## Bentuk data film

Basis pengetahuan utama adalah `data/film/movies.csv`. Setiap baris yang memiliki `title` menjadi satu potongan RAG. Kolom yang digunakan:

| Kolom CSV | Isi |
|---|---|
| `title` | Judul film atau serial; dipakai sebagai judul potongan |
| `type` | Jenis tayangan, seperti Movie atau TV Show |
| `director` | Sutradara |
| `cast` | Pemeran |
| `country` | Negara |
| `release_year` | Tahun rilis |
| `rating` | Rating usia |
| `duration` | Durasi film atau jumlah musim |
| `listed_in` | Genre/kategori |
| `description` | Sinopsis |

Saat CSV dibaca, kolom metadata tersebut disusun menjadi teks yang bisa dicari. Kolom kosong dilewati; baris tanpa judul tidak dimasukkan. Perubahan file dikenali dari waktu modifikasinya dan indeks RAG dibangun ulang saat aplikasi memerlukannya.

## Alur kerja RAG dari awal

```mermaid
flowchart TD
    A[Permintaan pengguna] --> B{RAG aktif?}
    B -- Tidak --> M[Susun prompt tanpa konteks CSV]
    M --> K[Model AI]
    B -- Ya --> C[Coba ubah pertanyaan menjadi vektor<br/>Embedding Jina, lalu Gemini]
    C --> D{Embedding berhasil?}
    D -- Ya --> G[Hybrid retrieval: BM25 + semantik<br/>gabungkan peringkat dengan RRF]
    D -- Tidak --> H[Pencarian kata kunci BM25 saja]
    F[Data movies.csv] --> F1[Ubah setiap baris menjadi potongan film]
    F1 --> F2[Normalisasi teks dan bangun indeks BM25]
    F1 --> F3[Buat/cache vektor dokumen,<br/>jika embedding tersedia]
    F3 --> G
    F2 --> G
    F2 --> H
    G --> J[Ambil potongan relevan]
    H --> J
    J --> L[Tambahkan konteks film ke prompt]
    L --> K
    K --> N[Tampilkan jawaban dan sumber,<br/>catat pemakaian]
```

Pada jalur **Ya**, bentuknya mengikuti diagram contoh: pertanyaan diubah menjadi vektor sebelum pencarian semantik. Implementasi proyek ini menggunakan embedding Jina atau Gemini melalui API, bukan pustaka Sentence Transformers lokal. Jika embedding tidak tersedia atau gagal, pencarian tetap berjalan menggunakan BM25.

### 1. Persiapan dan pengindeksan data

1. Aplikasi membaca `data/film/movies.csv`.
2. Setiap baris diubah menjadi potongan berisi judul, tipe, sutradara, pemeran, negara, tahun, rating, durasi, genre, dan sinopsis.
3. Kata dinormalisasi menjadi huruf kecil; kata umum dibuang dan sebagian imbuhan bahasa Indonesia disederhanakan.
4. Indeks BM25 dan informasi frekuensi kata dibangun. Indeks disimpan di cache Streamlit selama proses aplikasi berjalan.
5. Jika embedding tersedia, representasi semantik potongan juga dibuat dan dicache. Embedding tidak melatih ulang model AI.

### 2. Pencarian saat pengguna bertanya

1. Jika RAG aktif, AMBA mencari potongan dari CSV yang relevan dengan pertanyaan. Jika RAG tidak aktif, data CSV tidak ditambahkan ke prompt.
2. **BM25** mencari kecocokan kata kunci.
3. Pencarian semantik membandingkan embedding pertanyaan dengan embedding potongan, sehingga kecocokan makna masih mungkin ditemukan meski kata-katanya berbeda.
4. Hasil BM25 dan semantik digabung memakai **Reciprocal Rank Fusion (RRF)**. Hasil yang muncul tinggi pada kedua pencarian akan lebih diutamakan.
5. Pencarian semantik memakai Jina jika `JINA_API_KEY` tersedia, lalu Gemini sebagai cadangan. Jika embedding gagal atau tidak tersedia, RAG tetap berjalan dengan BM25.
6. Ambang skor dan kecocokan kata menyaring hasil yang kurang relevan. Maksimal **3 potongan film/serial** dikirim untuk satu pertanyaan chat.

### 3. Menyusun prompt dan menghasilkan jawaban

Potongan yang terpilih ditempel ke prompt sebagai konteks, diikuti pertanyaan pengguna. Model menerima prompt tersebut bersama instruksi AMBA untuk mengutamakan data yang ditemukan dan tidak mengarang metadata yang tidak tersedia. Model tidak dilatih ulang; RAG hanya memberikan informasi terpilih pada saat pertanyaan dikirim.

Jawaban, judul sumber yang digunakan, metode retrieval, dan pemakaian token ditampilkan atau dicatat oleh aplikasi. Jika tidak ada potongan yang cukup cocok, tidak ada konteks film yang ditempel dan AMBA menjawab tanpa mengklaim bahwa informasi itu berasal dari CSV.

## Menjalankan aplikasi

Dari PowerShell di folder proyek:

```powershell
py -3 -m pip install -r requirements.txt
py -3 -m streamlit run app.py
```

Buat atau lengkapi `.env` di folder yang sama dengan `app.py`:

```env
GEMINI_API_KEY=isi_api_key_gemini_kamu
# Opsional untuk embedding semantik utama:
# JINA_API_KEY=isi_api_key_jina_kamu
```

Ganti nilai contoh dengan key milik sendiri, simpan file, lalu jalankan ulang Streamlit. `.env` sudah diabaikan Git; jangan unggah atau bagikan file tersebut. Jina opsional: tanpa Jina, Gemini dapat dipakai untuk embedding jika Gemini API key tersedia. Tanpa embedding, RAG menggunakan BM25.

Di aplikasi, buka **Preferensi → Model** untuk memilih model, aktifkan **Pakai RAG**, lalu ajukan pertanyaan seperti “Rekomendasikan film horor” atau “Film apa yang dibintangi Adam Sandler?”. Untuk mendapatkan konteks dari CSV, toggle RAG harus aktif.

PDF juga bisa diunggah lewat bagian **Gambar dan PDF**. Batas ukuran dokumen adalah **10 MB per file**. PDF berbasis teks akan diekstrak menjadi dokumen sesi dan dipakai sebagai konteks saat RAG aktif; PDF hasil pindai yang hanya berisi gambar belum didukung. Gambar tetap dikirim bersama pesan berikutnya dan memerlukan model Gemini.

## Tes dan evaluasi

Tes unit menggunakan korpus kecil buatan dan tidak mengirim API request:

```powershell
py -3 -m unittest tes_rag -v
```

Evaluasi retrieval pada daftar pertanyaan di `evaluasi_rag.py`:

```powershell
py -3 evaluasi_rag.py
py -3 evaluasi_rag.py --csv
```

Evaluasi mengukur apakah judul yang diharapkan ditemukan dan seberapa tinggi peringkatnya. Hasil evaluasi retrieval bukan penilaian otomatis atas kualitas jawaban model.
