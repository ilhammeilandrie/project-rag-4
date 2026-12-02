"""Tes unit RAG rekomendasi film AMBA: pemotongan CSV, BM25, semantik, dan saran dokumen.

Jalankan dari folder proyek (yang berisi app.py):
    python -m unittest tes_rag -v        # bawaan Python, tanpa library tambahan
    python -m pytest tes_rag.py          # kalau kamu memakai pytest

Tanpa API, tanpa Streamlit, dan tanpa membaca data/film: semua tes memakai korpus kecil buatan di bawah, jadi hasilnya tidak berubah
ketika isi data/film kamu ubah. (Kualitas pengambilan pada data sungguhan diukur terpisah oleh evaluasi_rag.py.)
Fungsinya dimuat dari app.py lewat muat_rag() di evaluasi_rag.py.
"""
import unittest
import tempfile
import os
import pandas as pd

from evaluasi_rag import muat_rag

rag = muat_rag()


def potongan(judul, teks, file="movies_test.csv", kunci=""):
    return {"judul": judul, "teks": teks, "file": file, "tambahan": f"{kunci} {kunci}"}


KORPUS = [
    potongan("Titanic", "A romantic drama about passengers aboard an ocean liner that strikes an iceberg."),
    potongan("Dark Skies", "A science fiction horror film about a family facing an alien presence.", kunci="Horror Sci-Fi"),
    potongan("Grown Ups", "A comedy starring Adam Sandler about childhood friends reuniting.", kunci="Comedies"),
    potongan("Blood & Water", "A South African teen drama television series about a student investigating her family."),
    potongan("Dick Johnson Is Dead", "A documentary directed by Kirsten Johnson about a daughter and her aging father.", kunci="Documentaries"),
    potongan("My Little Pony: A New Generation", "An animated family movie about friendship between divided pony communities.", kunci="Children Family"),
]
IDX = rag._indeks_dari(KORPUS, 1)


def judul(hasil):
    return [c["judul"] for c in hasil]


class TesPotongCsv(unittest.TestCase):
    def test_satu_baris_menjadi_satu_potongan(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, newline="", encoding="utf-8") as f:
            pd.DataFrame([{
                "title": "Film Contoh",
                "type": "Movie",
                "director": "Sutradara Contoh",
                "cast": "Aktor Contoh",
                "country": "Indonesia",
                "release_year": 2026,
                "rating": "PG",
                "duration": "100 min",
                "listed_in": "Comedies",
                "description": "Sinopsis contoh.",
            }]).to_csv(f.name, index=False)
            path = f.name
        try:
            potongan = rag._potong_file(path)
            self.assertEqual(len(potongan), 1)
            self.assertEqual(potongan[0]["judul"], "Film Contoh")
            self.assertIn("Sutradara: Sutradara Contoh", potongan[0]["teks"])
            self.assertIn("Genre: Comedies", potongan[0]["teks"])
        finally:
            os.unlink(path)


class TesKataRag(unittest.TestCase):
    def test_huruf_kecil_dan_tanda_baca(self):
        self.assertEqual(rag._kata_rag("Kawah, PUTIH!"), rag._kata_rag("kawah putih"))

    def test_kata_umum_dibuang(self):
        self.assertEqual(rag._kata_rag("Apa genre drama di katalog film?"), ["genre", "drama", "katalog"])

    def test_kata_terlalu_pendek_dibuang(self):
        self.assertNotIn("x", rag._kata_rag("x ke y z Bali"))
        self.assertEqual(rag._kata_rag("a b Bali"), ["bali"])

    def test_imbuhan_disederhanakan_sama_di_pertanyaan_dan_dokumen(self):
        self.assertEqual(rag._kata_rag("menjelajahi"), rag._kata_rag("jelajah"))
        self.assertEqual(rag._kata_rag("aktornya"), rag._kata_rag("aktor"))

    def test_kata_pendek_tidak_dipotong_habis(self):
        for kata in ("genre", "aktor", "drama"):
            self.assertTrue(len(rag._kata_rag(kata)[0]) >= 3, kata)

    def test_angka_dua_digit_atau_lebih_dipertahankan(self):
        self.assertIn("2026", rag._kata_rag("liburan 2026"))

    def test_masukan_aneh_tidak_error(self):
        self.assertEqual(rag._kata_rag(""), [])
        self.assertEqual(rag._kata_rag(None), rag._kata_rag("None"))
        self.assertEqual(rag._kata_rag("?!... ---"), [])


class TesNamaJudulDalam(unittest.TestCase):
    def test_nama_dikenal(self):
        kenal, asing = rag.tempat_dalam("Ceritakan tentang Titanic", IDX["df"])
        self.assertEqual(kenal, [set(rag._kata_rag("Titanic"))])
        self.assertFalse(asing)

    def test_judul_yang_tidak_ada_di_basis_dikenali_sebagai_asing(self):
        kenal, asing = rag.tempat_dalam("Rekomendasikan film Interstellar", IDX["df"])
        self.assertEqual(kenal, [])
        self.assertTrue(asing)

    def test_campuran_judul_dikenal_dan_asing(self):
        kenal, asing = rag.tempat_dalam("Bandingkan Titanic dengan Interstellar", IDX["df"])
        self.assertEqual(len(kenal), 1)
        self.assertTrue(asing)

    def test_huruf_besar_di_awal_kalimat_bukan_judul(self):
        self.assertEqual(rag.tempat_dalam("Rekomendasi film komedi yang seru", IDX["df"]), ([], False))
        self.assertEqual(rag.tempat_dalam("Bagaimana memilih film hari ini?", IDX["df"]), ([], False))

    def test_pemicu_di_ke_dari_mengenali_judul_huruf_kecil(self):
        kenal, asing = rag.tempat_dalam("film di interstellar", IDX["df"])
        self.assertTrue(asing)
        kenal, asing = rag.tempat_dalam("aktor di grown ups", IDX["df"])
        self.assertEqual((len(kenal), asing), (1, False))

    def test_kata_berdampingan_jadi_satu_judul(self):
        kenal, _ = rag.tempat_dalam("Cerita tentang Dark Skies", IDX["df"])
        self.assertEqual(kenal, [set(rag._kata_rag("Dark Skies"))])

    def test_kata_semua_huruf_besar_bukan_nama(self):
        self.assertEqual(rag.tempat_dalam("Apa arti PG dan TV-MA", IDX["df"]), ([], False))


class TesCariKonteksBM25(unittest.TestCase):
    def cari(self, q, k=3, **kw):
        return rag.cari_konteks(q, k, idx=IDX, **kw)

    def test_potongan_paling_relevan_di_urutan_pertama(self):
        self.assertEqual(judul(self.cari("Adam Sandler comedy"))[0], "Grown Ups")

    def test_pertanyaan_di_luar_data_kosong(self):
        self.assertEqual(self.cari("Bagaimana cara membuat nasi goreng?"), [])

    def test_pertanyaan_kosong_atau_hanya_kata_umum(self):
        self.assertEqual(self.cari(""), [])
        self.assertEqual(self.cari("apa yang dan di"), [])

    def test_batas_k(self):
        hasil = self.cari("Grown Ups Adam Sandler", k=1)
        self.assertLessEqual(len(hasil), 1)

    def test_hasil_berisi_skor_dan_isi_asli_tidak_berubah(self):
        asli = [dict(p) for p in KORPUS]
        hasil = self.cari("Titanic romantic drama")
        self.assertTrue(all("skor" in c and c["skor"] > 0 for c in hasil))
        self.assertEqual(KORPUS, asli)                         # hasil adalah salinan; korpus tidak ikut diberi skor
        self.assertTrue(all("skor" not in p for p in IDX["potongan"]))

    def test_urutan_menurun_menurut_skor(self):
        skor = [c["skor"] for c in self.cari("romantic drama horror comedy", k=5)]
        self.assertEqual(skor, sorted(skor, reverse=True))

    def test_judul_yang_disebut_membatasi_ke_film_itu(self):
        hasil = self.cari("Ceritakan tentang Dark Skies", k=5)
        self.assertEqual(judul(hasil), ["Dark Skies"])

    def test_judul_film_di_luar_data_tidak_mendapat_konteks(self):
        self.assertEqual(self.cari("Rekomendasikan film Interstellar"), [])

    def test_guard_tempat_dimatikan_untuk_dokumen(self):
        hasil = rag.cari_konteks("horror science fiction alien", 3, idx=IDX, guard_tempat=False)
        self.assertTrue(hasil)

    def test_skor_min_dihormati(self):
        self.assertEqual(self.cari("Titanic", skor_min=1e6), [])
        self.assertTrue(self.cari("Titanic", skor_min=0.0))

    def test_pertanyaan_umum_yang_kebetulan_memuat_satu_kata_data_ditolak(self):
        for q in ("Terjemahkan kata ini ke bahasa film", "Jelaskan isi dokumen tersebut", "Apa metode yang dipakai penulis?"):
            self.assertEqual(self.cari(q), [], q)

    def test_pertanyaan_satu_kata_tetap_boleh(self):
        self.assertTrue(self.cari("Titanic"))

    def test_kata_penunjuk_dokumen_bukan_topik(self):
        for kata in ("isi", "tersebut", "ringkas", "rangkum", "dokumen", "pdf", "file", "film", "movie"):
            self.assertEqual(rag._kata_rag(kata), [], kata)

    def test_judul_film_melewati_syarat_cakupan(self):
        self.assertTrue(self.cari("Apa kabar Dark Skies hari ini ya?"))

    def test_indeks_kosong(self):
        self.assertEqual(rag.cari_konteks("film", 3, idx=rag._indeks_dari([], 0)), [])


class TesCariKonteksSemantik(unittest.TestCase):
    """Vektor buatan tangan: tiap potongan satu sumbu, supaya urutan hasil bisa diprediksi tanpa API embedding."""

    n = len(KORPUS)

    def vek_idx(self):
        return [[1.0 if j == i else 0.0 for j in range(self.n)] for i in range(self.n)]

    def vektor(self, **bobot):
        v = [0.0] * self.n
        for nama, nilai in bobot.items():
            v[[p["judul"] for p in KORPUS].index(nama.replace("_", " "))] = nilai
        return v

    def cari(self, q, v, k=3, **kw):
        return rag.cari_konteks(q, k, idx=IDX, vektor=v, vek_idx=self.vek_idx(), **kw)

    def test_urutan_menurut_kemiripan_vektor(self):
        v = self.vektor(Grown_Ups=0.9, Dark_Skies=0.5)
        self.assertEqual(judul(self.cari("film yang seru", v))[0], "Grown Ups")

    def test_di_bawah_ambang_semantik_kosong(self):
        v = self.vektor(Grown_Ups=rag.RAG_SEM_MIN - 0.05)
        self.assertEqual(self.cari("sesuatu", v), [])

    def test_batas_relatif_menyingkirkan_potongan_jauh_di_bawah_teratas(self):
        v = self.vektor(Grown_Ups=0.9, Dark_Skies=0.62)
        self.assertEqual(judul(self.cari("film yang seru", v)), ["Grown Ups"])

    def test_dua_potongan_sama_dekat_keduanya_terambil(self):
        v = self.vektor(Grown_Ups=0.9, Dark_Skies=0.88)
        self.assertEqual(sorted(judul(self.cari("film yang seru", v))), ["Dark Skies", "Grown Ups"])

    def test_pengaman_judul_film_tetap_berlaku(self):
        v = self.vektor(Dark_Skies=0.95, Titanic=0.7)
        self.assertEqual(judul(self.cari("Ceritakan tentang Dark Skies", v)), ["Dark Skies"])

    def test_judul_film_tak_dikenal_tetap_kosong_walau_vektor_mirip(self):
        v = self.vektor(Dark_Skies=0.99)
        self.assertEqual(self.cari("Film Interstellar", v), [])

    def test_jumlah_vektor_tidak_cocok_jatuh_ke_bm25(self):
        pendek = self.vek_idx()[:3]
        sem = rag.cari_konteks("Ceritakan tentang Dark Skies", 3, idx=IDX, vektor=[0.0] * self.n, vek_idx=pendek)
        self.assertEqual(judul(sem), judul(rag.cari_konteks("Ceritakan tentang Dark Skies", 3, idx=IDX)))


class TesRekomendasiFilm(unittest.TestCase):
    def cari(self, q, k=3):
        return rag.cari_konteks(q, k, idx=IDX)

    def test_genre_dan_pemeran_mengarahkan_ke_film_yang_cocok(self):
        self.assertEqual(judul(self.cari("Adam Sandler comedy"))[0], "Grown Ups")

    def test_kata_genre_mengarahkan_ke_dokumenter(self):
        self.assertEqual(judul(self.cari("Kirsten Johnson documentary"))[0], "Dick Johnson Is Dead")

    def test_rekomendasi_film_keluarga_mengambil_judul_yang_relevan(self):
        self.assertEqual(judul(self.cari("family movie"))[0], "My Little Pony: A New Generation")

    def test_batas_jumlah_hasil_rekomendasi(self):
        self.assertLessEqual(len(self.cari("drama movie", k=1)), 1)


class TesSaranDokumen(unittest.TestCase):
    def dok(self, *kata):
        return {"nama": "d.pdf", "hash": "h", "potongan": [{"judul": f"B{i}", "teks": " ".join(["kata"] * n), "file": "d.pdf", "tambahan": ""}
                                                           for i, n in enumerate(kata, 1)]}

    def test_bahan_berhenti_di_sekitar_batas_kata(self):
        self.assertEqual(len(rag.bahan_saran([self.dok(500, 500, 500, 500)], 1200)), 2)

    def test_bahan_minimal_satu_potongan(self):
        self.assertEqual(len(rag.bahan_saran([self.dok(5000)], 1200)), 1)
        self.assertEqual(rag.bahan_saran([{"potongan": []}]), [])

    def test_baca_saran_membersihkan_nomor_butir_dan_tanda_kutip(self):
        teks = '1. Apa tujuan penelitian ini?\n- Teknik apa yang dipakai?\n* **Berapa akurasinya?**\n"Apa kesimpulannya?"'
        self.assertEqual(rag.baca_saran(teks), ["Apa tujuan penelitian ini?", "Teknik apa yang dipakai?", "Berapa akurasinya?", "Apa kesimpulannya?"])

    def test_baca_saran_membuang_yang_bukan_pertanyaan_atau_duplikat(self):
        teks = "Berikut daftarnya:\nApa tujuan penelitian ini?\napa tujuan penelitian ini?\nOk?\n" + "Apa " + "x" * 200 + "?"
        self.assertEqual(rag.baca_saran(teks), ["Apa tujuan penelitian ini?"])

    def test_baca_saran_batas_jumlah(self):
        teks = "\n".join(f"Pertanyaan nomor {i} apa ini?" for i in range(10))
        self.assertEqual(len(rag.baca_saran(teks, 3)), 3)


if __name__ == "__main__":
    unittest.main()
