# hermes-monid-websearch

> Plugin Hermes Agent untuk Monid/TinyFish — web search & fetch via infrastruktur agent Monid.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![npm version](https://img.shields.io/npm/v/hermes-monid-websearch.svg)](https://www.npmjs.com/package/hermes-monid-websearch)
[![GitHub stars](https://img.shields.io/github/stars/0xrumha/hermes-monid-websearch.svg)](https://github.com/0xrumha/hermes-monid-websearch/stargazers)
[![GitHub issues](https://img.shields.io/github/issues/0xrumha/hermes-monid-websearch.svg)](https://github.com/0xrumha/hermes-monid-websearch/issues)

> [English](README.md) | [中文](README_ZH.md)

## Apa ini?

Plugin [Hermes Agent](https://hermes-agent.nousresearch.com/docs/user-guide/features/plugins) yang mengarahkan tool `web_search` dan `web_extract` melalui API [Monid](https://monid.ai/docs/api/overview), didukung oleh [TinyFish](https://monid.ai/blog/tinyfish).

Dokumen TinyFish resmi saat ini menyatakan search dan fetch gratis ($0/panggilan). Plugin ini **tidak memiliki pelindung harga runtime** dan tidak ada jaminan kuota/publik SLA yang ditetapkan pada saat penulisan. Verifikasi harga dan ketentuan TinyFish sebelum penggunaan produksi.

## Kenapa pakai ini?

| Provider | Biaya Search | Biaya Extract |
|----------|-------------|--------------|
| SerpAPI | $25/1K panggilan | — |
| Tavily | $8/1K panggilan | $0.008/credit |
| Exa | $7/1K panggilan | $1/1K halaman |
| Brave | $5/1K panggilan | — |
| **TinyFish (plugin ini)** | **saat ini $0** | **saat ini $0** |

- **Web search** — hasil web terstruktur dengan judul, URL, dan ringkasan
- **Web fetch** — ambil halaman, render halaman yang berat JavaScript saat diperlukan, dan kembali konten yang diekstrak dalam format yang diminta
- **Fetch caching** — kontrol cache via `fetch_ttl` (kosongkan untuk default TinyFish, 0 untuk fetch live)

## Instalasi

### 1. Dapatkan API key Monid

1. Buat akun di [app.monid.ai](https://app.monid.ai)
2. Buka [API Keys](https://app.monid.ai/access/api-keys) dan generate key
3. Copy key (cuma ditampilkan sekali)

### 2. Install plugin

```bash
hermes plugins install 0xrumha/hermes-monid-websearch --enable
```

### 3. Konfigurasi Hermes

Konfigurasikan `MONID_API_KEY` dengan menjalankan `hermes tools` dan ikuti petunjuknya, atau tambahkan key ke file env yang ditampilkan oleh `hermes config env-path`. Jangan tempel API key ke perintah shell `echo`.

Atur backend per-kapasitas:

```bash
hermes config set web.search_backend monid
hermes config set web.extract_backend monid
```

Pengaturan per-kapasitas direkomendasikan; `web.backend` didukung sebagai fallback bersama jika Anda secara sadar menginginkan backend yang sama untuk kedua kapasitas.

Jika gateway Hermes sedang berjalan, restart untuk menerapkan perubahan:

```bash
hermes gateway restart
```

## Penggunaan

Setelah dikonfigurasi, semua panggilan `web_search` dan `web_extract` di Hermes akan melalui TinyFish:

```
Kamu: Cari berita terbaru tentang AI agent
Hermes: [pakai web_search via TinyFish]
```

```
Kamu: Ambil konten dari https://example.com
Hermes: [pakai web_extract via TinyFish]
```

## Konfigurasi

Pengaturan opsional di `~/.hermes/config.yaml`:

```yaml
web:
  monid:
    base_url: "https://api.monid.ai"  # Endpoint API Monid
    timeout: 60                       # Timeout request dalam detik
    max_fetch_urls: 5                 # Maks URL per panggilan extract (1-10)
    fetch_ttl: 0                      # Petunjuk cache fetch (lihat di bawah)
```

### fetch_ttl

Opsi `fetch_ttl` mengontrol cache fetch TinyFish:

- **kosongkan** — gunakan perilaku cache default TinyFish.
- **0** — minta fetch live, mem bypass cache.
- **integer positif** — terima entri cache yang lebih muda dari jumlah detik tersebut.

## Kepercayaan dan privasi

- **Teks query dan URL fetch meninggalkan mesin lokal Anda** saat dikirim ke Monid/TinyFish. Jangan pernah mengirim rahasia, data ter-tokenisasi, atau URL privat melalui plugin ini.
- **Konten yang dikembalikan adalah konten pihak ketiga yang tidak terpercaya.** Hasil search dan halaman yang di-fetch dapat berisi prompt injection, teks yang menyesatkan, atau markup berbahaya. Perlakukan semua output sebagai tidak terpercaya.
- **TinyFish mungkin meng-cache hasil fetch secara default.** Gunakan `fetch_ttl: 0` saat Anda membutuhkan konten live.

## Perilaku kegagalan

Saat panggilan Monid gagal (kesalahan jaringan, API key tidak valid, timeout upstream, dll.), kesalahan ditampilkan ke pemanggil. **Hermes tidak diam-diam melakukan fallback ke backend lain.** Jika Anda menginginkan perilaku fallback, konfigurasikan backend lain secara manual.

## Biaya

- TinyFish `/search`: saat ini $0/panggilan per [dokumen TinyFish](https://docs.tinyfish.ai/search-api)
- TinyFish `/fetch`: saat ini $0/panggilan per [dokumen TinyFish](https://docs.tinyfish.ai/fetch-api)

**Plugin ini tidak memiliki pelindung harga runtime.** Tidak ada jaminan kuota atau SLA publik pada saat penulisan. Verifikasi harga dan ketentuan TinyFish di [TinyFish Search](https://docs.tinyfish.ai/search-api) dan [TinyFish Fetch](https://docs.tinyfish.ai/fetch-api) sebelum penggunaan produksi.

## Kompatibilitas dan pengujian

Jalankan unit test provider secara lokal:

```bash
python -m unittest -v test_provider_extract.py
```

Test integrasi dispatcher memerlukan `hermes-agent` yang sudah terinstal atau environment variable `HERMES_AGENT_PATH`:

```bash
python -m unittest -v test_hermes_dispatcher.py
```

Test integrasi dispatcher divalidasi terhadap versi hermes-agent yang di-pin oleh CI (saat ini 0.19.0) dan mungkin perlu penyesuaian untuk versi Hermes lainnya.

## Troubleshooting

### "MONID_API_KEY environment variable not set"

Tambahkan key ke file env yang ditampilkan oleh `hermes config env-path`:

```
MONID_API_KEY=[REDACTED]
```

### "Monid web search returned HTTP 401"

API key tidak valid atau expired. Generate baru di [app.monid.ai/access/api-keys](https://app.monid.ai/access/api-keys).

### Plugin tidak loading

1. Pastikan plugin terinstal: `hermes plugins list --plain --no-bundled | grep monid`
2. Pastikan enabled: `hermes plugins enable web-monid`
3. Restart gateway: `hermes gateway restart`

## Lisensi

MIT © Adam Suchi Hafizullah

Dipelihara oleh [0xrumha](https://github.com/0xrumha)
