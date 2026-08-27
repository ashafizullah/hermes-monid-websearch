# hermes-monid-websearch

> Plugin Hermes Agent untuk Monid/TinyFish — web search & fetch gratis via infrastruktur agent Monid.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![npm version](https://img.shields.io/npm/v/hermes-monid-websearch.svg)](https://www.npmjs.com/package/hermes-monid-websearch)
[![GitHub stars](https://img.shields.io/github/stars/ashafizullah/hermes-monid-websearch.svg)](https://github.com/ashafizullah/hermes-monid-websearch/stargazers)
[![GitHub issues](https://img.shields.io/github/issues/ashafizullah/hermes-monid-websearch.svg)](https://github.com/ashafizullah/hermes-monid-websearch/issues)

> 🇺🇸 [English](README.md) | 🇨🇳 [中文](README_ZH.md)

## Apa ini?

Plugin [Hermes Agent](https://hermes-agent.nousresearch.com) yang mengarahkan tool `web_search` dan `web_extract` melalui API [Monid](https://monid.ai), didukung oleh [TinyFish](https://monid.ai/blog/tinyfish).

**TinyFish 100% gratis** — baik search maupun fetch sama-sama $0/call. Tanpa langganan, tanpa biaya tersembunyi.

## Kenapa pakai ini?

| Provider | Biaya Search | Biaya Extract |
|----------|-------------|--------------|
| SerpAPI | $25/1K panggilan | — |
| Tavily | $8/1K panggilan | $0.008/credit |
| Exa | $7/1K panggilan | $1/1K halaman |
| Brave | $5/1K panggilan | — |
| **TinyFish (plugin ini)** | **$0** | **$0** |

- **Search gratis** — hasil render browser dari web live, bukan cache
- **Fetch gratis** — render URL apa saja di browser nyata, dapat Markdown bersih
- **Tanpa LLM** — TinyFish deterministik, mengembalikan konten web asli
- **Hasil fresh** — bisa set freshness window sampai 60 menit terakhir

## Instalasi

### 1. Dapatkan API key Monid

1. Buat akun gratis di [app.monid.ai](https://app.monid.ai)
2. Buka [API Keys](https://app.monid.ai/access/api-keys) dan generate key
3. Copy key (cuma ditampilkan sekali)

### 2. Install plugin

**Opsi A: npm (direkomendasikan)**

```bash
npm install -g hermes-monid-websearch
cp -r node_modules/hermes-monid-websearch ~/.hermes/plugins/web/monid
```

**Opsi B: manual**

```bash
git clone https://github.com/ashafizullah/hermes-monid-websearch.git
cp -r hermes-monid-websearch ~/.hermes/plugins/web/monid
```

### 3. Konfigurasi Hermes

```bash
# Tambahkan API key Monid
echo "MONID_API_KEY=monid_live_..." >> ~/.hermes/.env

# Enable plugin
hermes plugins enable web/monid

# Set sebagai backend default
hermes config set web.search_backend monid
hermes config set web.extract_backend monid
hermes config set web.backend monid
```

### 4. Restart gateway

```bash
hermes gateway restart
```

## Penggunaan

Setelah dikonfigurasi, semua panggilan `web_search` dan `web_extract` di Hermes akan otomatis melalui TinyFish:

```
Kamu: Cari informasi tentang AI agent terbaru
Hermes: [pakai web_search via TinyFish — gratis]
```

```
Kamu: Ambil konten dari https://example.com
Hermes: [pakai web_extract via TinyFish — gratis]
```

## Konfigurasi

Pengaturan opsional di `~/.hermes/config.yaml`:

```yaml
web:
  monid:
    base_url: "https://api.monid.ai"  # Endpoint API Monid
    timeout: 60                       # Timeout request dalam detik
    max_fetch_urls: 5                 # Maks URL per panggilan extract (1-10)
```

## Model kepercayaan

TinyFish mengembalikan **konten web asli** — URL nyata, judul dan snippet diekstrak dari halaman asli. Berbeda dengan provider search berbasis LLM (DeepSeek, xAI), tidak ada model yang membuat ringkasan atau memilih URL. Lebih aman untuk input yang tidak dipercaya.

## Biaya API

- TinyFish `/search`: **$0/panggilan**
- TinyFish `/fetch`: **$0/panggilan**
- Akun Monid: **gratis**

Anda cuma perlu akun Monid untuk dapat API key. Key-nya gratis, dan panggilan TinyFish tidak ditagih.

## Troubleshooting

### "MONID_API_KEY environment variable not set"

Tambahkan key ke `~/.hermes/.env`:
```
MONID_API_KEY=monid_live_...
```

### "Monid web search returned HTTP 401"

API key tidak valid atau expired. Generate baru di [app.monid.ai/access/api-keys](https://app.monid.ai/access/api-keys).

### Plugin tidak loading

1. Cek file plugin ada: `~/.hermes/plugins/web/monid/`
2. Cek enabled: `hermes plugins list | grep monid`
3. Clear cache: `rm -rf ~/.hermes/plugins/web/monid/__pycache__`
4. Restart gateway dari shell terpisah: `hermes gateway restart`

## Lisensi

MIT © Adam Suchi Hafizullah
