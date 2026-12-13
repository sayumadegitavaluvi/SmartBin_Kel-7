# Firmware SmartBin

**SmartBin — Sistem Monitoring Kondisi Tempat Sampah Berbasis IoT**

Folder `SmartBin/Firmware` berisi source code ESP32 dari **Sprint 5–7** untuk membaca tingkat kepenuhan sampah dan koordinat GPS, mengelola koneksi Wi-Fi, serta mengirim data monitoring ke backend secara berkala.

> **Firmware final:** `SmartBin_S7_14_Multi_WiFi_4SSID.ino` (**S7-14**). File `SmartBin_Vercel_Test.ino` (**S7-19**) digunakan untuk pengujian komunikasi dengan backend Vercel.

## 1. Perkembangan Firmware

Terdapat **15 file `.ino`** yang mendokumentasikan perkembangan firmware:

| Sprint | Jumlah file | Fokus pekerjaan |
| --- | ---: | --- |
| **Sprint 5** | 7 | Pembacaan dan kalibrasi sensor ultrasonik, koneksi Wi-Fi, serta pengujian awal HTTPS POST. |
| **Sprint 6** | 6 | Integrasi dan validasi GPS, identitas tong, pengiriman otomatis lima menit, serta penanganan gangguan jaringan/server. |
| **Sprint 7** | 2 | Firmware final **S7-14** dengan Multi-WiFi empat SSID dan pengujian backend Vercel melalui **S7-19**. |

SmartBin memiliki **satu tong fisik** (`SB-F001`, perangkat `ESP32-001`) dan **delapan titik virtual** yang menggunakan data simulasi.

## 2. Perangkat dan Konfigurasi Utama

| Komponen / parameter | Konfigurasi |
| --- | --- |
| Mikrokontroler | ESP32 DevKit V1 |
| Sensor ultrasonik | JSN-SR04T — Trigger GPIO 18, Echo GPIO 19 |
| GPS | NEO-6M — UART2, RX GPIO 16, TX GPIO 17, 9600 baud |
| Daya | Battery Shield V8 dengan dua baterai Li-ion 18650 |
| Kalibrasi kepenuhan | Kosong: **54,8 cm (0%)**; penuh: **21,6 cm (100%)** |
| Pembacaan sensor | Sekitar **1 detik**; menggunakan validasi kestabilan sampel |
| Pengiriman monitoring | Setiap **300.000 ms (5 menit)** |
| Jaringan dalam konfigurasi | `SmartBin-Test`, `khansaaa`, `IET VER 2`, `kelompok7` |

Keempat SSID merupakan jaringan yang dikonfigurasi. Ketika jaringan terputus, firmware mencoba jaringan alternatif yang tersedia.

## 3. Alur Monitoring dan Pengiriman Data

1. ESP32 membaca jarak dari JSN-SR04T, memvalidasi hasilnya, lalu menghitung persentase kepenuhan (0–100%).
2. GPS NEO-6M memberikan koordinat jika fix valid dan masih baru (kurang dari lima detik). Jika tidak valid, data sensor tetap dapat dikirim tanpa koordinat.
3. Setiap lima menit, firmware mencoba mengirim data melalui Wi-Fi menggunakan **HTTPS POST** dalam format JSON.
4. Backend Django di **Vercel** menerima data dan meneruskannya ke **Supabase PostgreSQL**, kemudian hasil monitoring tersedia pada dashboard SmartBin.

**Endpoint:** `https://smartbin-backend.vercel.app/api/monitoring/`  
**Autentikasi perangkat:** header `x-device-token` (nilai token tidak dipublikasikan).

## 4. Hasil Pengujian dan Keterbatasan

- Pembacaan sensor, perhitungan kepenuhan, dan validasi koordinat GPS telah diuji. Salah satu hasil perbandingan GPS dengan titik referensi menunjukkan selisih sekitar **2,28 meter**.
- Pengiriman berkala lima menit dan pemulihan koneksi Wi-Fi melalui jaringan alternatif telah diuji.
- Pengiriman HTTPS ke backend Vercel memperoleh respons **HTTP 201**, dan data tong fisik telah tampil pada dashboard.
- Perangkat telah dipasang pada tong sampah fisik dan diuji secara mandiri di kampus menggunakan baterai, tanpa sambungan USB ke laptop.

**Keterbatasan daya:** Saat baterai habis, ESP32 berhenti mengirim data. Setelah baterai diisi ulang, perangkat masih memerlukan pengoperasian sakelar **ON/OFF secara manual** agar monitoring kembali berjalan. Kondisi ini merupakan kendala operasional catu daya; penyebab teknisnya belum dipastikan sebagai bug firmware.

## 5. Menjalankan dan Memantau Firmware

1. Buka `SmartBin_S7_14_Multi_WiFi_4SSID.ino` di **Arduino IDE** dengan dukungan board ESP32 dan library **TinyGPSPlus**.
2. Pada **salinan lokal**, sesuaikan SSID, password, dan device token; periksa sambungan sensor/GPS, lalu lakukan **Verify** dan **Upload**.
3. Saat ESP32 terhubung ke laptop, log dapat diperiksa melalui **Serial Monitor (115200 baud)**. Saat perangkat beroperasi mandiri di kampus, pantau data melalui **dashboard SmartBin**.
4. Jika data berhenti diperbarui, periksa daya baterai, koneksi Wi-Fi, dan ketersediaan backend. Setelah pengisian ulang baterai, lakukan ON/OFF manual sesuai prosedur pengoperasian perangkat.

> **Keamanan:** Source code di repository menggunakan **placeholder**. Jangan mengunggah password Wi-Fi atau device token asli ke GitHub.

**Riwayat integrasi Sprint 7:** [Pull Request #63](https://github.com/sayumadegitavaluvi/SmartBin_Kel-7/pull/63) (merged).
