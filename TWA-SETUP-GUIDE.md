# Panduan Setup Trusted Web Activity (TWA) — Gowesan

TWA membungkus PWA menjadi APK Android tanpa harus rewrite native.
User akan lihat Gowesan seperti aplikasi native, **tanpa address bar Chrome**.

---

## ✅ SKEMA ARSITEKTUR

```
┌─────────────────────────────────────────┐
│  APK TWA (Android)                      │
│  ┌───────────────────────────────────┐  │
│  │  Chrome Custom Tab (headless)     │  │
│  │  ┌─────────────────────────────┐  │  │
│  │  │  https://gowesan.com        │  │  │
│  │  │  (PWA manifest + SW)        │  │  │
│  │  └─────────────────────────────┘  │  │
│  └───────────────────────────────────┘  │
│  ❌ NO address bar (via Digital Assets) │
└─────────────────────────────────────────┘
```

---

## LANGKAH 1: Generate Ikon & Deploy PWA files

```bash
cd ~/gowesan
source venv/bin/activate
python generate_icons.py
# Restart gowesan-app
docker compose build app && docker compose up -d app
```

Verifikasi:
- https://gowesan.com/manifest.json (harus ada, 200)
- https://gowesan.com/sw.js (harus ada, 200)
- https://gowesan.com/static/icons/icon-512.png (harus ada)
- Lighthouse audit >90 PWA score

---

## LANGKAH 2: Setup TWA Project di Android

### 2a. Install bubblewrap CLI di Mac

```bash
npm install -g @bubblewrap/cli
```

### 2b. Inisialisasi TWA project

```bash
bubblewrap init --manifest=https://gowesan.com/manifest.json
```

Ikuti wizard, jawab semua prompt. Ini akan generate folder `app-release/` berisi project Android (Gradle).

### 2c. Setelah generate, masuk ke folder:

```bash
cd app-release
```

---

## LANGKAH 3: Dapatkan SHA256 Fingerprint

### 3a. Debug key (untuk testing lokal)

```bash
cd app-release
./gradlew signingReport
```

Cari `SHA-256:` di output. Copy nilainya.

### 3b. Release key (untuk Play Store)

Saat siap upload ke Play Store, generate release key:

```bash
keytool -genkey -v -keystore gowesan-release.keystore \
  -alias gowesan -keyalg RSA -keysize 2048 -validity 10000
```

Lalu dapatkan fingerprint:

```bash
keytool -list -v -keystore gowesan-release.keystore -alias gowesan | grep SHA-256
```

---

## LANGKAH 4: Update `assetlinks.json` di Server

Edit file di server:
```
app/static/.well-known/assetlinks.json
```

Ganti `REPLACE_WITH_YOUR_DEBUG_KEY_SHA256` dengan SHA256 dari langkah 3.

Contoh final:
```json
[
  {
    "relation": ["delegate_permission/common.handle_all_urls"],
    "target": {
      "namespace": "android_app",
      "package_name": "com.gowesan.app.twa",
      "sha256_cert_fingerprints": [
        "AA:BB:CC:DD:EE:FF:11:22:33:44:55:66:77:88:99:00:AA:BB:CC:DD:EE:FF:00:11:22:33:44:55:66:77:88:99"
      ]
    }
  }
]
```

Simpan, commit, deploy ulang ke VPS.

Verifikasi: **https://gowesan.com/.well-known/assetlinks.json** harus return 200.

Google akan otomatis memverifikasi ini setiap kali TWA app dijalankan.

---

## LANGKAH 5: Build APK

```bash
cd app-release
./gradlew assembleRelease
```

APK jadi di: `app/build/outputs/apk/release/app-release.apk`

---

## LANGKAH 6: Install & Test

Copy APK ke HP Android, install, buka.

✅ Yang benar: Gowesan tampil **tanpa address bar Chrome**
❌ Yang salah: Masih ada address bar → cek `assetlinks.json` atau SHA256 mismatch

---

## LANGKAH 7 (Opsional): Upload ke Google Play Store

1. Gunakan release signing key (bukan debug key)
2. Bundle jadi `.aab`:
   ```bash
   ./gradlew bundleRelease
   ```
3. Upload `.aab` ke Google Play Console
4. Pastikan `assetlinks.json` berisi release SHA256 fingerprint

---

## 📋 CHECKLIST

- [ ] `manifest.json` terverifikasi (Lighthouse PWA >90)
- [ ] `sw.js` terdaftar di browser
- [ ] Ikon semua ukuran tersedia
- [ ] `assetlinks.json` berisi SHA256 fingerprint yang benar
- [ ] APK terinstall di device
- [ ] Address bar Chrome TIDAK MUNCUL saat buka app
- [ ] Sign in / dashboard berfungsi normal
- [ ] Deep link WhatsApp buka di WhatsApp native (bukan web)
