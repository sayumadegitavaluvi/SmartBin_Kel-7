# Firmware SmartBin

**SmartBin — Sistem Monitoring Kondisi Tempat Sampah Berbasis IoT**

Folder `Firmware` berisi source code ESP32 yang dikembangkan selama **Sprint 5, Sprint 6, dan Sprint 7** pada proyek SmartBin. Firmware bertugas membaca tingkat kepenuhan tempat sampah melalui sensor ultrasonik, memperoleh koordinat GPS, menjaga koneksi Wi-Fi, dan mengirim data monitoring secara berkala ke backend.

> **Firmware final:** `SmartBin_S7_14_Multi_WiFi_4SSID.ino` (S7-14). File-file sebelumnya merupakan dokumentasi tahapan pengembangan dan pengujian, sedangkan `SmartBin_Vercel_Test.ino` (S7-19) digunakan untuk pengujian komunikasi ke backend Vercel.

## 1. Ruang Lingkup Firmware

- Mengendalikan **satu prototipe tong sampah fisik** menggunakan ESP32 DevKit V1.
- Membaca jarak permukaan sampah dengan sensor ultrasonik **JSN-SR04T** dan menghitung persentase kepenuhan.
- Membaca **latitude** dan **longitude** dari modul GPS **NEO-6M**, serta memvalidasi data lokasi sebelum dikirim.
- Mendukung hingga **empat konfigurasi jaringan Wi-Fi** dan mencoba jaringan alternatif saat koneksi terputus.
- Mengirim data melalui **HTTPS REST API** ke backend SmartBin yang di-deploy di **Vercel** dan terintegrasi dengan **Supabase PostgreSQL**.
- Menjalankan pengiriman monitoring otomatis setiap **5 menit** ketika data dan koneksi memenuhi persyaratan.

> Dalam sistem SmartBin terdapat satu tong fisik (`SB-F001`) dan delapan tong virtual. **Delapan tong virtual menggunakan data simulasi, bukan hasil pembacaan delapan ESP32 fisik.**

## 2. Perangkat dan Konfigurasi

| Komponen / parameter | Konfigurasi |
| --- | --- |
| Mikrokontroler | ESP32 DevKit V1 |
| Sensor jarak | JSN-SR04T |
| Trigger / Echo | GPIO 18 / GPIO 19 |
| Modul lokasi | GPS NEO-6M |
| UART GPS ESP32 | RX GPIO 16 / TX GPIO 17 |
| Baud rate GPS | 9600 |
| Serial Monitor | 115200 baud |
| Sumber daya mandiri | Battery Shield V8 dengan dua baterai Li-ion 18650 |
| Device ID | `ESP32-001` |
| ID / kode tong fisik | `1` / `SB-F001` |

### Parameter pembacaan dan kalibrasi

| Parameter | Nilai |
| --- | --- |
| Tinggi tong acuan | 55 cm |
| Jarak kondisi kosong (0%) | 54,8 cm |
| Jarak kondisi penuh (100%) | 21,6 cm |
| Rentang validasi jarak | 20–57 cm |
| Pemeriksaan kestabilan | Minimal 4 dari 5 sampel dalam rentang 1,5 cm |
| Interval pembacaan sensor | 1 detik |
| Batas usia fix GPS untuk payload | Kurang dari 5 detik |
| Interval pengiriman otomatis | 300.000 ms (5 menit) |

Persentase kepenuhan dihitung dari jarak terfilter menggunakan rumus:

```text
Kepenuhan (%) = ((54,8 - jarak_terfilter_cm) / (54,8 - 21,6)) × 100
```

Hasilnya dibatasi pada rentang **0–100%**. Jarak yang lebih kecil menunjukkan permukaan sampah lebih dekat ke sensor. Jika jarak terfilter kurang dari 21,6 cm, firmware menampilkan **indikasi overload**; pembacaan di dekat batas sensor tetap perlu ditafsirkan dengan hati-hati.

## 3. Perkembangan Source Code per Sprint

Terdapat **15 file `.ino`** di folder ini: 7 file Sprint 5, 6 file Sprint 6, dan 2 file Sprint 7.

### Sprint 5 — Dasar firmware dan komunikasi awal

| Sub-issue | Source code | Fokus pekerjaan |
| --- | --- | --- |
| S5-16 | `SmartBin_S5_16_Firmware_Dasar.ino` | Inisialisasi dan dasar program ESP32. |
| S5-18 | `SmartBin_S5_18_Pembacaan_Jarak_Sensor.ino` | Pembacaan jarak sensor ultrasonik. |
| S5-19 | `SmartBin_S5_19_Final_Uji.ino` | Validasi pembacaan jarak sensor. |
| S5-20 | `SmartBin_S5_20_Hasil_Kalibrasi.ino` | Kalibrasi jarak kosong/penuh dan persentase kepenuhan. |
| S5-21 | `S5-21_Koneksi_WiFi.ino` | Koneksi ESP32 ke jaringan Wi-Fi. |
| S5-22 | `SmartBin_S5_22_Uji_JSON_Tanpa_POST.ino` | Berkas dokumentasi tahap uji JSON tanpa POST; **isi file pada arsip yang diperiksa identik dengan S5-20**, sehingga tidak dianggap sebagai implementasi kode terpisah. |
| S5-23 | `SmartBin_S5_23_Uji_HTTPS.ino` | Pengujian awal komunikasi HTTPS POST. |

### Sprint 6 — GPS, identitas perangkat, dan integrasi

| Sub-issue | Source code | Fokus pekerjaan |
| --- | --- | --- |
| S6-21 | `SmartBin_S6_21_Validasi_Koordinat_GPS.ino` | Pembacaan dan validasi koordinat GPS. |
| S6-23 | `SmartBin_S6_23_Pengiriman_Otomatis_5_Menit.ino` | Penjadwalan pengiriman data setiap lima menit. |
| S6-24 | `SmartBin_S6_24_Koneksi_Wi-Fi_Terputus.ino` | Penanganan gangguan koneksi Wi-Fi. |
| S6-25 | `SmartBin_S6_25_Identitas_Unik_Tong_Fisik.ino` | Penggunaan identitas perangkat dan tong fisik. |
| S6-27 | `SmartBin_S6_27_Penanganan_Kegagalan_Server_Dari_S6_25.ino` | Penanganan kegagalan permintaan ke server. |
| S6-28 | `SmartBin_S6_28_Integrasi_GPS_Ke_Backend.ino` | Integrasi pembacaan sensor dan GPS dalam payload monitoring. |

### Sprint 7 — Finalisasi dan pengujian backend Vercel

| Sub-issue | Source code | Fokus pekerjaan |
| --- | --- | --- |
| **S7-14** | **`SmartBin_S7_14_Multi_WiFi_4SSID.ino`** | **Firmware final:** integrasi sensor, GPS, empat konfigurasi Wi-Fi, pemulihan koneksi, serta komunikasi HTTPS ke Vercel. |
| S7-19 | `SmartBin_Vercel_Test.ino` | Penyesuaian dan pengujian komunikasi HTTPS POST ke backend Vercel. |

**Catatan:** Tidak semua sub-issue menghasilkan file `.ino` baru. Beberapa pekerjaan Sprint 7 berfokus pada operasi mandiri, verifikasi identitas dan lokasi, serta dokumentasi hasil pengujian.

## 4. Mekanisme Kerja Firmware Final

```text
Sensor JSN-SR04T ──> pembacaan jarak ──> validasi dan filter ──> kepenuhan (%)
                                                                    │
GPS NEO-6M ────────> validasi fix dan usia koordinat ────────────────┤
                                                                    ▼
ESP32 + Multi-WiFi ──> JSON ──> HTTPS POST ──> Django/Vercel ──> Supabase
                                                                    │
                                                                    ▼
                                                         Dashboard SmartBin
```

1. ESP32 membaca sensor ultrasonik setiap satu detik dan memeriksa kestabilan data.
2. Firmware menghitung persentase kepenuhan dari jarak terfilter.
3. GPS dibaca melalui UART2; koordinat **hanya disertakan apabila fix aktual valid dan berusia kurang dari lima detik**. Jika GPS belum valid, data sensor tetap dapat dikirim tanpa koordinat.
4. Firmware mencoba jaringan Wi-Fi yang telah dikonfigurasi. Jika terputus, ESP32 mencoba jaringan alternatif secara bergiliran.
5. Setiap lima menit, selama data terbaru valid dan koneksi tersedia, ESP32 mencoba mengirim data monitoring melalui HTTPS POST.
6. Backend memproses data agar dapat disimpan di Supabase dan digunakan oleh dashboard SmartBin.

### Konfigurasi Multi-WiFi

Firmware S7-14 menyediakan empat slot jaringan:

1. `SmartBin-Test` — jaringan pengujian.
2. `khansaaa` — hotspot alternatif.
3. `IET VER 2` — jaringan Wi-Fi program studi.
4. `kelompok7` — access point MikroTik kelompok.

Pemilihan jaringan dilakukan **secara bergiliran berdasarkan konfigurasi firmware**, bukan otomatis memilih sinyal terkuat. Koneksi ke Wi-Fi juga tidak langsung menjamin akses internet atau API berhasil; keberhasilan HTTPS tetap diperiksa melalui respons server.

## 5. Komunikasi HTTPS dan Struktur Data

| Parameter | Keterangan |
| --- | --- |
| Metode / protokol | `POST` / `HTTPS` |
| Endpoint | `https://smartbin-backend.vercel.app/api/monitoring/` |
| Format | JSON |
| Header | `Content-Type: application/json` dan `x-device-token` |
| Verifikasi TLS | CA GTS Root R1, dengan sinkronisasi waktu NTP |
| Respons berhasil pada pengujian | `HTTP 201` |

**Contoh struktur data (nilai ilustrasi, bukan data pengukuran baru):**

```json
{
  "device_id": "ESP32-001",
  "distance_cm": 42.94,
  "fill_percent": 35.74
}
```

Apabila GPS valid, payload juga menyertakan field `latitude` dan `longitude` dari pembacaan aktual. Firmware **tidak menggunakan koordinat simulasi sebagai pengganti GPS yang belum mendapatkan fix**.

Apabila koneksi gagal atau pembacaan sensor terbaru tidak valid, pengiriman pada jadwal tersebut dilewati. Firmware ini **belum menjamin pengiriman ulang semua data yang terlewat menggunakan antrean permanen**.

## 6. Hasil Pengujian yang Terdokumentasi

- **Sensor dan kalibrasi:** pembacaan jarak, validasi sampel, dan perhitungan kepenuhan berhasil diuji.
- **GPS:** koordinat aktual berhasil dibaca dan dibandingkan dengan titik referensi; salah satu pengujian menghasilkan selisih sekitar **2,28 meter**.
- **Pengiriman terjadwal:** pembacaan monitoring dapat dikirim secara otomatis dengan interval lima menit.
- **Multi-WiFi:** pemulihan koneksi telah diuji dengan jaringan alternatif; pengujian setiap jaringan perlu dibedakan dari sekadar tersedianya konfigurasi empat SSID.
- **Operasi mandiri:** perangkat dijalankan dengan Battery Shield V8 tanpa koneksi USB ke laptop.
- **Backend Vercel:** pengujian HTTPS POST memperoleh respons **HTTP 201**; data tong fisik juga pernah teramati pada dashboard SmartBin.

> Pengamatan telemetri berkelanjutan sekitar satu jam dilakukan pada tahap pengujian backend sebelumnya. Jangan menyamakannya dengan pengujian Vercel satu jam tanpa bukti tambahan.

## 7. Cara Membuka dan Menjalankan Firmware

1. Install **Arduino IDE** dan dukungan board **ESP32** yang kompatibel.
2. Install library **TinyGPSPlus**. Library Wi-Fi, HTTPClient, WiFiClientSecure, dan FreeRTOS digunakan dari lingkungan ESP32 Arduino yang sesuai.
3. Buka folder firmware final S7-14, kemudian buka file `SmartBin_S7_14_Multi_WiFi_4SSID.ino` di Arduino IDE.
4. Pada **salinan lokal** (bukan versi yang akan diunggah ke GitHub), isi konfigurasi SSID, password Wi-Fi, dan device token sesuai perangkat serta backend yang digunakan.
5. Pastikan sambungan sensor dan GPS sesuai tabel konfigurasi, lalu pilih board dan port ESP32 yang benar.
6. Lakukan **Verify/Compile** dan **Upload** ke ESP32.
7. Jika ingin melihat log, buka **Serial Monitor pada 115200 baud**. Periksa hasil sensor, GPS, SSID yang terhubung, serta respons HTTPS.

Pada firmware final, beberapa perintah pengujian melalui Serial Monitor meliputi `J` (pratinjau payload tanpa POST), `P` (uji POST manual), `W` (diagnostik Wi-Fi), dan `D` (identitas perangkat).

> **Penting:** File di repository sengaja menggunakan **placeholder** untuk kredensial. Jangan memasukkan password, token perangkat, atau informasi autentikasi asli ke dalam commit publik.

## 8. Repository dan Riwayat Integrasi

- **Repository proyek:** [SmartBin Kelompok 7](https://github.com/sayumadegitavaluvi/SmartBin_Kel-7)
- **Folder firmware:** `SmartBin/Firmware`
- **Pull request Sprint 7:** [PR #63 — Add Sprint 7 Source Code](https://github.com/sayumadegitavaluvi/SmartBin_Kel-7/pull/63) (**merged**)

Dokumentasi ini menjelaskan tanggung jawab dan perkembangan **divisi Firmware dan Komunikasi Data**. Pengembangan API, basis data, dashboard, dan model clustering dikerjakan oleh divisi terkait dalam proyek SmartBin.
