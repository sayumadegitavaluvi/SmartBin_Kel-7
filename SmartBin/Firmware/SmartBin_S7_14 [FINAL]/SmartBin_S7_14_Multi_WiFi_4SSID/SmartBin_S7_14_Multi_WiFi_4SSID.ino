#include <TinyGPSPlus.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <time.h>
#include <HTTPClient.h>
#include <math.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <freertos/semphr.h>
#include <string.h>

// ========================================================
// SMARTBIN S7-14 - MULTI-WIFI 4 SSID + HTTPS BACKEND VERCEL (FINAL FIX)
// Berbasis firmware Vercel Test (S6-28) yang sudah berhasil kirim sensor.
// GPS UART2 dibaca pada task FreeRTOS khusus agar tidak tertahan oleh HTTPS/NTP.
// S7-14: mencoba empat SSID satu per satu dengan WiFi.begin().
// Jika jaringan terputus, mencoba SSID alternatif otomatis tanpa upload ulang.
// Jaringan yang berhasil terhubung dipertahankan selama tetap tersedia.
// S6-23: POST 5 menit. S6-24: reconnect. S6-25: identitas. S6-27: gagal request.
// S6-28: latitude dan longitude hanya dikirim jika fix GPS AKTUAL masih segar.
// Validasi sensor, kalibrasi, payload API dan pin tetap mengikuti kode sebelumnya.
// Posisi GPS lama TIDAK pernah dianggap fix terbaru.
// Peningkatan buffering tidak menjamin kualitas sinyal satelit/GNSS.
// ========================================================

// GPS NEO-6M (UART2: RX2 = GPIO16, TX2 = GPIO17)
TinyGPSPlus gps;
HardwareSerial gpsSerial(2);
TinyGPSCustom satelitTerdeteksi(gps, "GPGSV", 3);
#define GPS_RX 16
#define GPS_TX 17
// Cadangan buffer UART untuk mengurangi data NMEA hilang saat loop sibuk.
// Tidak mengubah baud 9600 atau frekuensi pembaruan GNSS asli.
const size_t BUFFER_GPS_RX_BYTES = 4096;

// Diagnostik UART/NMEA per 10 detik, agar mudah melihat gangguan kabel/data.
const unsigned long INTERVAL_DIAG_GPS_MS = 10000UL;
unsigned long waktuDiagGPSTerakhir = 0;
unsigned long karakterGPSTerakhir = 0;
unsigned long kalimatGPSTerakhir = 0;
unsigned long checksumGagalTerakhir = 0;

// Mengurai GPS di task mandiri mengurangi hilangnya kalimat NMEA ketika
// HTTPS, DNS, atau sinkronisasi NTP menahan loop(). Bukan penguat sinyal satelit.
SemaphoreHandle_t mutexGPS = nullptr;
TaskHandle_t handlePembacaGPS = nullptr;

struct SnapshotGPS {
  bool tersedia = false;
  bool lokasiValid = false;
  double latitude = 0.0;
  double longitude = 0.0;
  unsigned long usiaLokasiMs = 0;
  bool satelitValid = false;
  unsigned long usiaSatelitMs = 0;
  unsigned long satelitDigunakan = 0;
  bool satelitTerdeteksiValid = false;
  unsigned long usiaSatelitTerdeteksiMs = 0;
  char satelitTerdeteksiValue[24] = {0};
  bool hdopValid = false;
  unsigned long usiaHdopMs = 0;
  double hdop = 0.0;
  bool altitudeValid = false;
  unsigned long usiaAltitudeMs = 0;
  double altitudeMeter = 0.0;
  unsigned long chars = 0;
  unsigned long passed = 0;
  unsigned long failed = 0;
};

// S6-28: Struktur hasil payload didefinisikan di awal sketch supaya
// generator prototipe Arduino mengenalinya sebelum fungsi pembuat payload.

struct PayloadMonitoringS628 {
  String json;
  bool gpsDikirim = false;
  bool snapshotGPSAda = false;
  unsigned long usiaGPSMs = 0;
  double latitude = 0.0;
  double longitude = 0.0;
};

// Prototipe eksplisit untuk tipe khusus (hindari masalah auto-prototype Arduino).
PayloadMonitoringS628 buatPayloadMonitoringS628(float jarakCM, float kepenuhanPersen);
void tampilkanRingkasanPayloadS628(const PayloadMonitoringS628 &hasil);

// HANYA task ini yang memanggil gps.encode(). Snapshot dilindungi mutex.
// Batasi batch untuk memberi kesempatan task Wi-Fi dan proses lain berjalan.
void taskBacaGPS(void *parameter) {
  (void)parameter;
  for (;;) {
    if (xSemaphoreTake(mutexGPS, portMAX_DELAY) == pdTRUE) {
      int jumlahByte = 0;
      while (jumlahByte < 128 && gpsSerial.available() > 0) {
        gps.encode((char)gpsSerial.read());
        jumlahByte++;
      }
      xSemaphoreGive(mutexGPS);
    }
    vTaskDelay(1); // Minimal satu tick RTOS; tidak membebani core Wi-Fi.
  }
}

SnapshotGPS bacaSnapshotGPS() {
  SnapshotGPS s;
  if (mutexGPS == nullptr || xSemaphoreTake(mutexGPS, pdMS_TO_TICKS(100)) != pdTRUE) {
    return s;
  }
  s.tersedia = true;
  s.lokasiValid = gps.location.isValid();
  if (s.lokasiValid) {
    s.latitude = gps.location.lat();
    s.longitude = gps.location.lng();
    s.usiaLokasiMs = gps.location.age();
  }
  s.satelitValid = gps.satellites.isValid();
  if (s.satelitValid) {
    s.usiaSatelitMs = gps.satellites.age();
    s.satelitDigunakan = gps.satellites.value();
  }
  s.satelitTerdeteksiValid = satelitTerdeteksi.isValid();
  if (s.satelitTerdeteksiValid) {
    s.usiaSatelitTerdeteksiMs = satelitTerdeteksi.age();
    strncpy(s.satelitTerdeteksiValue, satelitTerdeteksi.value(),
            sizeof(s.satelitTerdeteksiValue) - 1);
    s.satelitTerdeteksiValue[sizeof(s.satelitTerdeteksiValue) - 1] = '\0';
  }
  s.hdopValid = gps.hdop.isValid();
  if (s.hdopValid) {
    s.usiaHdopMs = gps.hdop.age();
    s.hdop = gps.hdop.hdop();
  }
  s.altitudeValid = gps.altitude.isValid();
  if (s.altitudeValid) {
    s.usiaAltitudeMs = gps.altitude.age();
    s.altitudeMeter = gps.altitude.meters();
  }
  s.chars = gps.charsProcessed();
  s.passed = gps.passedChecksum();
  s.failed = gps.failedChecksum();
  xSemaphoreGive(mutexGPS);
  return s;
}

// AJ-SR04M (pin tidak diubah)
#define TRIG_PIN 18
#define ECHO_PIN 19

// ========================================================
// S7-14: URUTAN JARINGAN (pilih satu yang tersedia)
// 1. SmartBin-Test: hotspot Windows saat uji di rumah.
// 2. Hotspot HP: jaringan alternatif saat SmartBin-Test mati.
// 3. Wi-Fi prodi: uji Sprint 8 di kampus.
// 4. kelompok7: jaringan tambahan kelompok untuk SmartBin.
// Isi hanya pada salinan lokal; jangan upload password/token ke GitHub.
// Hotspot harus 2.4 GHz dengan WPA2-Personal yang kompatibel.
// ========================================================
const char* SSID_ROUTER_RUMAH = "ISI_NAMA_WIFI";
const char* PASS_ROUTER_RUMAH = "ISI_PASSWORD_WIFI";

const char* SSID_HOTSPOT_HP = "ISI_NAMA_WIFI";
const char* PASS_HOTSPOT_HP = "ISI_PASSWORD_WIFI";

const char* SSID_WIFI_PRODI = "ISI_NAMA_WIFI";
const char* PASS_WIFI_PRODI = "ISI_PASSWORD_WIFI";

const char* SSID_KELOMPOK7 = "ISI_NAMA_WIFI";
const char* PASS_KELOMPOK7 = "ISI_PASSWORD_WIFI";

struct JaringanS714 {
  const char* ssid;
  const char* sandi;
  const char* nama;
  bool aktif;
};

JaringanS714 jaringanS714[] = {
  {SSID_ROUTER_RUMAH, PASS_ROUTER_RUMAH, "Hotspot laptop", false},
  {SSID_HOTSPOT_HP, PASS_HOTSPOT_HP, "Hotspot HP", false},
  {SSID_WIFI_PRODI, PASS_WIFI_PRODI, "Wi-Fi prodi", false},
  {SSID_KELOMPOK7, PASS_KELOMPOK7, "Wi-Fi Kelompok 7", false}
};
const byte TOTAL_JARINGAN_S714 = sizeof(jaringanS714) / sizeof(jaringanS714[0]);
byte jumlahJaringanTerdaftar = 0;
String namaJaringanTerakhir = "";

bool konfigurasiJaringanValidS714(const char* ssid, const char* sandi) {
  return ssid != nullptr && sandi != nullptr && strlen(ssid) > 0 &&
         strlen(sandi) >= 8 && strlen(sandi) <= 63 &&
         strncmp(ssid, "YOUR_", 5) != 0 &&
         strncmp(sandi, "YOUR_", 5) != 0;
}

void daftarkanWiFiS714() {
  jumlahJaringanTerdaftar = 0;
  Serial.println("===== S7-14: DAFTAR JARINGAN =====");
  for (byte i = 0; i < TOTAL_JARINGAN_S714; i++) {
    JaringanS714 &j = jaringanS714[i];
    j.aktif = konfigurasiJaringanValidS714(j.ssid, j.sandi);
    Serial.print(j.nama);
    Serial.print(" : ");
    if (j.aktif) {
      Serial.println(j.ssid);  // Hanya nama, bukan password.
      jumlahJaringanTerdaftar++;
    } else {
      Serial.println("BELUM DIKONFIGURASI / PASSWORD <8 KARAKTER");
    }
  }
  Serial.print("Total SSID siap: ");
  Serial.println(jumlahJaringanTerdaftar);
  Serial.println("===================================");
}

// ========================================================
// PENGUJIAN VERCEL (belum pengalihan production).
// ESP32 -> HTTPS Vercel -> Django API -> Supabase Edge Function.
// Ganti SSID/password dan token HANYA di salinan lokal untuk upload.
// JANGAN unggah kredensial atau token asli ke GitHub.
// ========================================================
const char* API_URL_HTTPS = "https://smartbin-backend.vercel.app/api/monitoring/";
const char* DEVICE_TOKEN_UJI = "ISI_TOKEN_PERANGKAT";


// ========================================================
// S6-25: identitas unik untuk SATU tong fisik SmartBin.
// Rujukan data master yang sudah diperiksa oleh tim Full Stack:
// device_iot.id_perangkat = ESP32-001 -> tong_sampah.id_tong = 1
// tong_sampah.kode_tong  = SB-F001 (jenis_tong = fisik)
// Delapan tong virtual memakai identitas tersendiri di backend.
// ID_TONG_MASTER dan KODE_TONG_MASTER HANYA untuk pemeriksaan lokal.
// Jangan tambahkan kedua field ke payload tanpa persetujuan kontrak API.
// ========================================================
const char* DEVICE_ID = "ESP32-001";
const int ID_TONG_MASTER = 1;
const char* KODE_TONG_MASTER = "SB-F001";
const char* JENIS_TONG_MASTER = "fisik";

// S6-27: HANYA untuk tes kegagalan DNS/transport saat tombol F ditekan.
// Domain .invalid memang tidak dapat di-resolve pada DNS publik.
// URL API asli untuk tombol P dan timer 5 menit TIDAK diubah.
const char* URL_UJI_GAGAL_S627 = "https://smartbin-s6-27.invalid/api/monitoring/";

// Root CA Google Trust Services R1 (sertifikat publik, bukan kunci privat).
// SHA256: D9:47:43:2A:BD:E7:B7:FA:90:FC:2E:6B:59:10:1B:12:
//         80:E0:E1:C7:E4:E4:0F:A3:C6:88:7F:FF:57:A7:F4:CF
// CA ini digunakan untuk verifikasi TLS endpoint Vercel sesuai info Full Stack.
// Jika rantai sertifikat server berubah, CA harus diperiksa ulang.
static const char GTS_ROOT_R1[] = R"GTSR1(-----BEGIN CERTIFICATE-----
MIIFVzCCAz+gAwIBAgINAgPlk28xsBNJiGuiFzANBgkqhkiG9w0BAQwFADBHMQsw
CQYDVQQGEwJVUzEiMCAGA1UEChMZR29vZ2xlIFRydXN0IFNlcnZpY2VzIExMQzEU
MBIGA1UEAxMLR1RTIFJvb3QgUjEwHhcNMTYwNjIyMDAwMDAwWhcNMzYwNjIyMDAw
MDAwWjBHMQswCQYDVQQGEwJVUzEiMCAGA1UEChMZR29vZ2xlIFRydXN0IFNlcnZp
Y2VzIExMQzEUMBIGA1UEAxMLR1RTIFJvb3QgUjEwggIiMA0GCSqGSIb3DQEBAQUA
A4ICDwAwggIKAoICAQC2EQKLHuOhd5s73L+UPreVp0A8of2C+X0yBoJx9vaMf/vo
27xqLpeXo4xL+Sv2sfnOhB2x+cWX3u+58qPpvBKJXqeqUqv4IyfLpLGcY9vXmX7w
Cl7raKb0xlpHDU0QM+NOsROjyBhsS+z8CZDfnWQpJSMHobTSPS5g4M/SCYe7zUjw
TcLCeoiKu7rPWRnWr4+wB7CeMfGCwcDfLqZtbBkOtdh+JhpFAz2weaSUKK0Pfybl
qAj+lug8aJRT7oM6iCsVlgmy4HqMLnXWnOunVmSPlk9orj2XwoSPwLxAwAtcvfaH
szVsrBhQf4TgTM2S0yDpM7xSma8ytSmzJSq0SPly4cpk9+aCEI3oncKKiPo4Zor8
Y/kB+Xj9e1x3+naH+uzfsQ55lVe0vSbv1gHR6xYKu44LtcXFilWr06zqkUspzBmk
MiVOKvFlRNACzqrOSbTqn3yDsEB750Orp2yjj32JgfpMpf/VjsPOS+C12LOORc92
wO1AK/1TD7Cn1TsNsYqiA94xrcx36m97PtbfkSIS5r762DL8EGMUUXLeXdYWk70p
aDPvOmbsB4om3xPXV2V4J95eSRQAogB/mqghtqmxlbCluQ0WEdrHbEg8QOB+DVrN
VjzRlwW5y0vtOUucxD/SVRNuJLDWcfr0wbrM7Rv1/oFB2ACYPTrIrnqYNxgFlQID
AQABo0IwQDAOBgNVHQ8BAf8EBAMCAYYwDwYDVR0TAQH/BAUwAwEB/zAdBgNVHQ4E
FgQU5K8rJnEaK0gnhS9SZizv8IkTcT4wDQYJKoZIhvcNAQEMBQADggIBAJ+qQibb
C5u+/x6Wki4+omVKapi6Ist9wTrYggoGxval3sBOh2Z5ofmmWJyq+bXmYOfg6LEe
QkEzCzc9zolwFcq1JKjPa7XSQCGYzyI0zzvFIoTgxQ6KfF2I5DUkzps+GlQebtuy
h6f88/qBVRRiClmpIgUxPoLW7ttXNLwzldMXG+gnoot7TiYaelpkttGsN/H9oPM4
7HLwEXWdyzRSjeZ2axfG34arJ45JK3VmgRAhpuo+9K4l/3wV3s6MJT/KYnAK9y8J
ZgfIPxz88NtFMN9iiMG1D53Dn0reWVlHxYciNuaCp+0KueIHoI17eko8cdLiA6Ef
MgfdG+RCzgwARWGAtQsgWSl4vflVy2PFPEz0tv/bal8xa5meLMFrUKTX5hgUvYU/
Z6tGn6D/Qqc6f1zLXbBwHSs09dR2CQzreExZBfMzQsNhFRAbd03OIozUhfJFfbdT
6u9AWpQKXCBfTkBdYiJ23//OYb2MI3jSNwLgjt7RETeJ9r/tSQdirpLsQBqvFAnZ
0E6yove+7u7Y/9waLd64NnHi/Hm3lCXRSHNboTXns5lndcEZOitHTtNCjv0xyBZm
2tIMPNuzjsmhDYAPexZ3FL//2wmUspO8IFgV6dtxQ/PeEMMA3KgqlbbC1j+Qa3bb
bP6MvPJwNQzcmRk13NfIRmPVNnGuV/u3gm3c
-----END CERTIFICATE-----
)GTSR1";

// ========================================================
// S5-19 - Batas validasi hasil kesepakatan tim
// ========================================================
const float TINGGI_TONG_CM = 55.0f; // Penggaris
const float MARGIN_CM = 2.0f;
const float JARAK_MIN_VALID_CM = 20.0f; // Sementara, sesuai varian sensor
const float JARAK_MAX_VALID_CM = TINGGI_TONG_CM + MARGIN_CM; // 57 cm

// ========================================================
// S5-20 - Acuan kalibrasi pembacaan SENSOR
// ========================================================
const float JARAK_KOSONG_CM = 54.8f; // 0%, hasil uji tong kosong
const float JARAK_PENUH_CM = 21.6f;  // 100%, hasil uji batas penuh

// Aturan status tong:
//   jarak < 21.6 cm  -> INDIKASI OVERLOAD, terlalu dekat dengan sensor
//   jarak == 21.6 cm -> PENUH (100%)
//   jarak > 21.6 cm  -> NORMAL, hitung persen seperti kode S5-20 lama
// Tidak ada kunci pasca penuh: pembacaan 22/23/29 cm yang STABIL
// kembali diproses seperti sebelumnya. Kesalahan yang tampak stabil
// masih bisa lolos filter, jadi bukan bukti pasti kondisi fisik tong.

// Setiap 1 detik membaca sensor; BUKAN setiap 1 detik POST API.
const unsigned long INTERVAL_BACA_MS = 1000UL;
unsigned long waktuBacaTerakhir = 0;

// ========================================================
// S6-23 - Kirim monitoring berkala setiap 5 menit.
// Tidak memengaruhi pembacaan ultrasonik / GPS.
// ========================================================
const unsigned long INTERVAL_KIRIM_MS = 300000UL;
unsigned long waktuKirimTerakhir = 0;
unsigned long jumlahPercobaanOtomatis = 0;

// ========================================================
// S7-14: percobaan bergilir tanpa scan otomatis.
// Menghindari kegagalan memilih AP hanya karena RSSI/hotspot tersembunyi.
// Tiap SSID diberi waktu hingga 15 detik, lalu coba yang berikutnya.
// Ini state machine nonblocking (GPS dan sensor tetap diproses di loop).
// ========================================================
const unsigned long INTERVAL_CEK_WIFI_MS = 250UL;
const unsigned long BATAS_KONEKSI_WIFI_MS = 15000UL;
const unsigned long JEDA_SIKLUS_WIFI_MS = 5000UL;
unsigned long waktuCekWiFiTerakhir = 0;
unsigned long waktuMulaiKoneksiS714 = 0;
unsigned long waktuSiklusSelesaiS714 = 0;
unsigned long jumlahPercobaanReconnect = 0;
bool wifiStatusTerakhir = false;
bool wifiPernahTerhubung = false;
bool wifiSudahDilaporkan = false;
bool sedangMencobaWiFiS714 = false;
byte posisiBerikutS714 = 0;
byte jumlahDicobaS714 = 0;
int8_t indeksSsidTerhubungS714 = -1;
int8_t indeksSsidSedangDicobaS714 = -1;
volatile uint8_t alasanTerputusS714 = 0;
volatile bool adaAlasanTerputusS714 = false;

// Callback dari event Wi-Fi hanya menyimpan angka (tidak Serial dari task event).
void tanganiEventWiFiS714(WiFiEvent_t event, WiFiEventInfo_t info) {
  if (event == ARDUINO_EVENT_WIFI_STA_DISCONNECTED) {
    alasanTerputusS714 = info.wifi_sta_disconnected.reason;
    adaAlasanTerputusS714 = true;
  }
}

// Filter konsistensi awal: sedikitnya 4 dari 5 pembacaan
// dalam kelompok yang rentangnya <= 1.5 cm.
// Angka filter ini PARAMETER UJI, bukan kalibrasi final sensor.
const byte JUMLAH_SAMPEL = 5;
const byte MIN_SAMPEL_STABIL = 4;
const float RENTANG_STABIL_CM = 1.5f;
float riwayatJarak[JUMLAH_SAMPEL];
byte posisiRiwayat = 0;
byte jumlahTercatat = 0;

// Nilai TERAKHIR yang pernah terkonfirmasi; bukan keadaan terbaru
// apabila pembacaan saat ini tidak stabil.
bool adaDataTerakhir = false;
float jarakTerakhirValid = NAN;
float persenTerakhirValid = NAN;

enum StatusJarak {
  SENSOR_VALID,
  SENSOR_TIMEOUT,
  SENSOR_INVALID
};

// Deklarasi eksplisit agar Arduino tidak membuat prototipe otomatis
// sebelum enum StatusJarak dikenal oleh compiler.
StatusJarak cekStatusJarak(float jarak);

StatusJarak cekStatusJarak(float jarak) {
  if (jarak == -1.0f) return SENSOR_TIMEOUT;
  if (!isfinite(jarak) ||
      jarak < JARAK_MIN_VALID_CM ||
      jarak > JARAK_MAX_VALID_CM) {
    return SENSOR_INVALID;
  }
  return SENSOR_VALID;
}

float bacaJarak() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);

  unsigned long durasi = pulseIn(ECHO_PIN, HIGH, 30000UL);
  if (durasi == 0) return -1.0f; // TIMEOUT
  return durasi * 0.0343f / 2.0f;
}

// S5-20: nilai tidak valid harus dicek TERLEBIH DAHULU.
float hitungKepenuhan(float jarak) {
  if (cekStatusJarak(jarak) != SENSOR_VALID) return NAN;

  // Toleransi khusus kondisi kosong: abaikan fluktuasi <= 0.3 cm.
  // Berbeda dari MARGIN_CM 2 cm pada batas maksimum validasi.
  if (jarak >= JARAK_KOSONG_CM - 0.3f) return 0.0f;

  float persen = (JARAK_KOSONG_CM - jarak) /
                 (JARAK_KOSONG_CM - JARAK_PENUH_CM) * 100.0f;
  // 0% <= hasil <= 100%.
  if (persen < 0.0f) persen = 0.0f;
  if (persen > 100.0f) persen = 100.0f;
  return persen;
}

// S6-28: Hanya koordinat aktual dari GPS NEO-6M yang boleh dikirim.
// Ambang ini membedakan koordinat baru dari koordinat historis.
// Toleransi status display 30 detik TIDAK boleh dijadikan syarat pengiriman.
const unsigned long BATAS_USIA_FIX_GPS_MS = 5000UL;
const unsigned long BATAS_TRANSISI_GPS_MS = 30000UL;

// Definisi fungsi lengkap berada pada bagian validasi GPS S6-21 di bawah.
bool koordinatDalamRentang(double latitude, double longitude);

// S6-28: bentuk payload dari sensor terbaru dan SATU snapshot GPS.
// Tidak pernah menggunakan koordinat simulasi maupun koordinat lama.
// Format 3 field jika GPS belum fix; 5 field jika fix terbaru valid.
PayloadMonitoringS628 buatPayloadMonitoringS628(float jarakCM,
                                                 float kepenuhanPersen) {
  PayloadMonitoringS628 hasil;
  if (!isfinite(jarakCM) || !isfinite(kepenuhanPersen)) return hasil;

  hasil.json.reserve(192);
  hasil.json += "{\"device_id\":\"";
  hasil.json += DEVICE_ID;
  hasil.json += "\",\"distance_cm\":";
  hasil.json += String(jarakCM, 2);
  hasil.json += ",\"fill_percent\":";
  hasil.json += String(kepenuhanPersen, 2);

  const SnapshotGPS s = bacaSnapshotGPS();
  hasil.snapshotGPSAda = s.tersedia;
  if (s.tersedia && s.lokasiValid &&
      s.usiaLokasiMs < BATAS_USIA_FIX_GPS_MS &&
      koordinatDalamRentang(s.latitude, s.longitude)) {
    hasil.gpsDikirim = true;
    hasil.latitude = s.latitude;
    hasil.longitude = s.longitude;
    hasil.usiaGPSMs = s.usiaLokasiMs;
    hasil.json += ",\"latitude\":";
    hasil.json += String(s.latitude, 7);
    hasil.json += ",\"longitude\":";
    hasil.json += String(s.longitude, 7);
  }

  hasil.json += "}";
  return hasil;
}

// Kompatibilitas dengan perintah J dan bagian Sprint sebelumnya.
String buatPayloadJSON(float jarakCM, float kepenuhanPersen) {
  return buatPayloadMonitoringS628(jarakCM, kepenuhanPersen).json;
}

void tampilkanRingkasanPayloadS628(const PayloadMonitoringS628 &hasil) {
  Serial.println("===== S6-28: VERIFIKASI PAYLOAD =====");
  Serial.print("ID perangkat   : "); Serial.println(DEVICE_ID);
  Serial.print("Tong master    : "); Serial.print(ID_TONG_MASTER);
  Serial.print(" / "); Serial.println(KODE_TONG_MASTER);
  if (hasil.gpsDikirim) {
    Serial.println("GPS payload    : VALID - koordinat GPS aktual ikut dikirim");
    Serial.print("Latitude GPS   : "); Serial.println(hasil.latitude, 7);
    Serial.print("Longitude GPS  : "); Serial.println(hasil.longitude, 7);
    Serial.print("Usia fix       : "); Serial.print(hasil.usiaGPSMs);
    Serial.println(" ms");
  } else {
    Serial.println("GPS payload    : TIDAK ADA FIX SEGAR");
    Serial.println("Keterangan     : latitude/longitude DIHILANGKAN dari JSON");
    Serial.println("Koordinat lama/simulasi tidak dikirim ke backend");
  }
  Serial.println("====================================");
}

// Ambil nilai teks/numeric/bool dari sub-objek gps pada respons JSON.
// Digunakan hanya untuk LOG, bukan sebagai dasar menentukan keberhasilan POST.
// Jika respons tidak memuat gps.status / gps.updated, laporkan apa adanya.
String nilaiFieldJSONRingkas(const String &obj, const char* namaField) {
  String kunci = String("\"") + namaField + "\"";
  int posisi = obj.indexOf(kunci);
  if (posisi < 0) return "(tidak ada)";
  int titikDua = obj.indexOf(':', posisi + kunci.length());
  if (titikDua < 0) return "(tidak terbaca)";
  int awal = titikDua + 1;
  while (awal < (int)obj.length() &&
         (obj[awal] == ' ' || obj[awal] == '\n' || obj[awal] == '\r')) awal++;
  if (awal >= (int)obj.length()) return "(tidak terbaca)";
  if (obj[awal] == '"') {
    int akhir = obj.indexOf('"', awal + 1);
    if (akhir < 0) return "(tidak terbaca)";
    return obj.substring(awal + 1, akhir);
  }
  int akhir = awal;
  while (akhir < (int)obj.length() && obj[akhir] != ',' &&
         obj[akhir] != '}' && obj[akhir] != ' ') akhir++;
  return obj.substring(awal, akhir);
}

void tampilkanRingkasanResponsGpsS628(const String& body) {
  const int kunciGps = body.indexOf("\"gps\"");
  if (kunciGps < 0) {
    Serial.println("S6-28 gps.status  : tidak ada di respons API");
    Serial.println("S6-28 gps.updated : tidak ada di respons API");
    return;
  }
  const int titikDua = body.indexOf(':', kunciGps + 5);
  int buka = titikDua + 1;
  while (titikDua >= 0 && buka < (int)body.length() &&
         (body[buka] == ' ' || body[buka] == '\n' || body[buka] == '\r')) buka++;
  // gps:null atau gps tanpa objek bukan bukti pembaruan koordinat.
  if (titikDua < 0 || buka >= (int)body.length() || body[buka] != '{') buka = -1;
  const int tutup = buka >= 0 ? body.indexOf('}', buka + 1) : -1;
  if (buka < 0 || tutup < 0) {
    Serial.println("S6-28 gps.status  : objek gps tidak tersedia");
    Serial.println("S6-28 gps.updated : objek gps tidak tersedia");
    return;
  }
  const String objekGps = body.substring(buka + 1, tutup);
  Serial.print("S6-28 gps.status  : ");
  Serial.println(nilaiFieldJSONRingkas(objekGps, "status"));
  Serial.print("S6-28 gps.updated : ");
  Serial.println(nilaiFieldJSONRingkas(objekGps, "updated"));
}

// JSON hanya mengambil pembacaan TERBARU yang lolos filter.
// Jangan gunakan data terakhir yang sudah stale.
bool dataJsonTersedia = false;
float jarakUntukJson = NAN;
float persenUntukJson = NAN;

void simpanRiwayat(float jarak) {
  riwayatJarak[posisiRiwayat] = jarak; // Termasuk INVALID/TIMEOUT
  posisiRiwayat = (posisiRiwayat + 1) % JUMLAH_SAMPEL;
  if (jumlahTercatat < JUMLAH_SAMPEL) jumlahTercatat++;
}

// Ambil kelompok empat pembacaan yang saling dekat.
// Sampel INVALID/TIMEOUT tidak dihitung.
// Pembacaan TERBARU juga wajib mendekati kelompok tersebut,
// supaya satu angka bias (misalnya 56 cm) tidak langsung
// dianggap valid meskipun empat data lama masih normal.
bool ambilJarakStabil(float jarakTerbaru, float &jarakStabil) {
  if (jumlahTercatat < JUMLAH_SAMPEL ||
      cekStatusJarak(jarakTerbaru) != SENSOR_VALID) return false;

  float dataValid[JUMLAH_SAMPEL];
  byte n = 0;
  for (byte i = 0; i < JUMLAH_SAMPEL; i++) {
    if (cekStatusJarak(riwayatJarak[i]) == SENSOR_VALID) {
      dataValid[n++] = riwayatJarak[i];
    }
  }
  if (n < MIN_SAMPEL_STABIL) return false;

  // Urutkan nilai valid kecil ke besar (hanya maksimal 5 nilai).
  for (byte i = 1; i < n; i++) {
    float x = dataValid[i];
    int j = (int)i - 1;
    while (j >= 0 && dataValid[j] > x) {
      dataValid[j + 1] = dataValid[j];
      j--;
    }
    dataValid[j + 1] = x;
  }

  bool ditemukan = false;
  float rentangTerbaik = INFINITY;
  float rataTerbaik = NAN;

  for (byte awal = 0; awal + MIN_SAMPEL_STABIL <= n; awal++) {
    byte akhir = awal + MIN_SAMPEL_STABIL - 1;
    float rentang = dataValid[akhir] - dataValid[awal];
    if (rentang <= RENTANG_STABIL_CM && rentang < rentangTerbaik) {
      float jumlah = 0.0f;
      for (byte i = awal; i <= akhir; i++) jumlah += dataValid[i];
      rataTerbaik = jumlah / MIN_SAMPEL_STABIL;
      rentangTerbaik = rentang;
      ditemukan = true;
    }
  }

  if (!ditemukan) return false;
  if (fabsf(jarakTerbaru - rataTerbaik) > RENTANG_STABIL_CM) return false;

  jarakStabil = rataTerbaik;
  return true;
}

void tampilkanHasilJarak(float jarak) {
  StatusJarak status = cekStatusJarak(jarak);
  if (status == SENSOR_TIMEOUT) {
    Serial.println("Jarak mentah  : Tidak terbaca");
    Serial.println("Status Sensor: TIMEOUT");
  } else if (status == SENSOR_INVALID) {
    Serial.print("Jarak mentah  : ");
    Serial.print(jarak, 1);
    Serial.println(" cm");
    Serial.println("Status Sensor: INVALID");
  } else {
    Serial.print("Jarak mentah  : ");
    Serial.print(jarak, 1);
    Serial.println(" cm");
    if (jarak < JARAK_PENUH_CM) {
      Serial.println("Status Sensor: TERLALU DEKAT (indikasi overload)");
    } else {
      Serial.println("Status Sensor: VALID (rentang)");
    }
  }
}

// Pengujian S5-19 terdahulu. Tidak memengaruhi buffer sensor fisik.
void ujiSimulasiS519(char perintah) {
  float jarak;
  switch (perintah) {
    case 'V': case 'v': jarak = 35.0f; break;
    case 'I': case 'i': jarak = 10.0f; break;
    case 'A': case 'a': jarak = 100.0f; break;
    case 'T': case 't': jarak = -1.0f; break;
    default: return;
  }
  Serial.println("=== SIMULASI S5-19, BUKAN DATA SENSOR ===");
  tampilkanHasilJarak(jarak);
  Serial.println("========================================");
}

// Pengujian rumus S5-20 tanpa mengubah buffer pembacaan fisik.
void ujiSimulasiKalibrasi() {
  const float uji[] = {54.8f, 45.33f, 37.3f, 29.7f,
                      23.0f, 22.0f, 21.6f, 20.2f,
                      56.0f, 70.0f, -1.0f};
  Serial.println("=== SIMULASI RUMUS S5-20 ===");
  Serial.println("BUKAN HASIL SENSOR FISIK");
  for (byte i = 0; i < sizeof(uji) / sizeof(uji[0]); i++) {
    float persen = hitungKepenuhan(uji[i]);
    Serial.print("Jarak ");
    if (uji[i] < 0) Serial.print("TIMEOUT");
    else { Serial.print(uji[i], 2); Serial.print(" cm"); }
    Serial.print(" => ");
    if (isnan(persen)) Serial.println("PERSENTASE TIDAK TERSEDIA");
    else {
      Serial.print(persen, 2); Serial.print("%");
      if (uji[i] < JARAK_PENUH_CM) Serial.print(" | INDIKASI OVERLOAD");
      else if (uji[i] <= JARAK_PENUH_CM) Serial.print(" | PENUH");
      Serial.println();
    }
  }
  Serial.println("=============================");
}

// ========================================================
// Sinkronisasi waktu harus berhasil sebelum validasi sertifikat TLS.
// Hanya dipanggil saat pengiriman manual; pembacaan sensor tak diubah.
bool pastikanWaktuNTP() {
  const time_t BATAS_WAKTU_MASUK_AKAL = 1735689600; // 2025-01-01 UTC
  time_t sekarang = time(nullptr);
  if (sekarang < BATAS_WAKTU_MASUK_AKAL) {
    Serial.println("Sinkronisasi waktu ESP32 via NTP ...");
    configTime(0, 0, "pool.ntp.org", "time.google.com");
    unsigned long mulai = millis();
    while (time(nullptr) < BATAS_WAKTU_MASUK_AKAL &&
           millis() - mulai < 20000UL) {
      delay(250);
    }
    sekarang = time(nullptr);
  }
  if (sekarang < BATAS_WAKTU_MASUK_AKAL) {
    Serial.println("GAGAL: waktu NTP belum sinkron; HTTPS dibatalkan.");
    return false;
  }

  struct tm waktuUTC;
  gmtime_r(&sekarang, &waktuUTC);
  char bufferWaktu[32];
  strftime(bufferWaktu, sizeof(bufferWaktu), "%Y-%m-%d %H:%M:%S UTC", &waktuUTC);
  Serial.print("Waktu NTP    : "); Serial.println(bufferWaktu);
  return true;
}

// S6-25: bukti identitas pada Serial Monitor (perintah D lalu Enter).
// Ini verifikasi KONFIGURASI LOKAL berdasarkan data master yang diberikan,
// bukan query langsung ke Supabase dan bukan bukti monitoring tersimpan.
void tampilkanIdentitasS625() {
  Serial.println();
  Serial.println("===== S6-25: IDENTITAS SMARTBIN =====");
  Serial.print("ID Perangkat : "); Serial.println(DEVICE_ID);
  Serial.print("ID Tong      : "); Serial.println(ID_TONG_MASTER);
  Serial.print("Kode Tong    : "); Serial.println(KODE_TONG_MASTER);
  Serial.print("Jenis Tong   : "); Serial.println(JENIS_TONG_MASTER);
  Serial.println("Sumber       : konfigurasi lokal, cocokkan dengan master Supabase");
  Serial.println("Payload API  : device_id, distance_cm, fill_percent (+ GPS jika valid)");
  Serial.println("Catatan      : id_tong ditentukan backend, BUKAN dikirim oleh ESP32");
  Serial.println("====================================");
  Serial.println();
}

// ========================================================
// HTTPS POST ESP32 -> Django API melalui Vercel (MODE PENGUJIAN).
// Dipanggil saat input P maupun oleh timer S6-23.
// Tidak mengirim jika Wi-Fi putus atau data sensor tidak valid.
// ========================================================
void kirimMonitoringHTTPSManual() {
  Serial.println();
  Serial.println("===== HTTPS POST MONITORING S6-28 =====");
  Serial.println("TLS         : menggunakan CA GTS Root R1 untuk Vercel");

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("GAGAL: ESP32 belum terhubung Wi-Fi.");
    Serial.println("====================================");
    return;
  }

  if (strlen(DEVICE_TOKEN_UJI) == 0 ||
      strcmp(DEVICE_TOKEN_UJI, "YOUR_DEVICE_TOKEN") == 0 ||
      strcmp(DEVICE_TOKEN_UJI, "ISI_TOKEN_ASLI_DARI_FULLSTACK") == 0) {
    Serial.println("GAGAL: isi DEVICE_TOKEN_UJI dengan token tes dari Full Stack.");
    Serial.println("Jangan cetak atau bagikan token di log.");
    Serial.println("====================================");
    return;
  }

  if (!dataJsonTersedia || !isfinite(jarakUntukJson) ||
      !isfinite(persenUntukJson)) {
    Serial.println("DIBATALKAN: pembacaan sensor terbaru tidak stabil/valid.");
    Serial.println("Data lama tidak dikirim.");
    Serial.println("====================================");
    return;
  }

  const PayloadMonitoringS628 hasilPayload =
      buatPayloadMonitoringS628(jarakUntukJson, persenUntukJson);
  const String payload = hasilPayload.json;
  if (payload.length() == 0) {
    Serial.println("GAGAL: JSON tidak bisa dibuat.");
    Serial.println("====================================");
    return;
  }

  // TAHAP C: Verifikasi DNS sebelum HTTPS; DNS gagal tidak mematikan ESP32.
  IPAddress ipVercel;
  if (WiFi.hostByName("smartbin-backend.vercel.app", ipVercel) != 1) {
    Serial.println("GAGAL DNS   : domain Vercel tidak dapat di-resolve.");
    Serial.println("Periksa Wi-Fi, DNS router/hotspot, dan akses internet.");
    Serial.println("====================================");
    return;
  }
  Serial.print("DNS Vercel  : OK, IP ");
  Serial.println(ipVercel);

  if (!pastikanWaktuNTP()) {
    Serial.println("====================================");
    return;
  }

  WiFiClientSecure client;
  client.setCACert(GTS_ROOT_R1); // CA diverifikasi; DILARANG setInsecure()
  HTTPClient http;
  http.setConnectTimeout(15000);
  http.setTimeout(15000);

  if (!http.begin(client, API_URL_HTTPS)) {
    Serial.println("GAGAL: URL HTTPS tidak dapat diinisialisasi.");
    Serial.println("====================================");
    return;
  }

  http.addHeader("Content-Type", "application/json");
  http.addHeader("x-device-token", DEVICE_TOKEN_UJI);

  tampilkanRingkasanPayloadS628(hasilPayload);
  Serial.print("Endpoint    : "); Serial.println(API_URL_HTTPS);
  Serial.print("Payload     : "); Serial.println(payload);
  Serial.println("Mengirim POST ...");

  unsigned long mulaiPOST = millis();
  int httpCode = http.POST(payload);
  unsigned long durasiPOST = millis() - mulaiPOST;
  Serial.print("S6-27 Durasi request : ");
  Serial.print(durasiPOST);
  Serial.println(" ms");
  if (httpCode > 0) {
    Serial.println("HTTPS/TLS   : Respons diterima lewat koneksi terverifikasi CA");
    Serial.print("HTTP Status : "); Serial.println(httpCode);
    String body = http.getString();
    Serial.print("Respons API : "); Serial.println(body);
    tampilkanRingkasanResponsGpsS628(body);
    if (httpCode == 201) {
      Serial.println("HASIL       : HTTPS 201; DITERIMA BACKEND; CEK SUPABASE");
    } else if (httpCode == 400) {
      Serial.println("HASIL       : PAYLOAD DITOLAK (400)");
    } else if (httpCode == 401) {
      Serial.println("HASIL       : TOKEN TIDAK VALID (401)");
    } else if (httpCode == 403) {
      Serial.println("HASIL       : DEVICE TIDAK TERDAFTAR (403)");
    } else if (httpCode >= 500) {
      Serial.println("S6-27 HASIL : BACKEND/GATEWAY MENGEMBALIKAN ERROR 5xx");
      Serial.println("Sistem tetap berjalan. POST selanjutnya sesuai jadwal 5 menit.");
    } else {
      Serial.println("HASIL       : RESPON LAIN, PERIKSA LOG DJANGO");
    }
  } else {
    Serial.print("GAGAL TRANSPORT: ");
    Serial.println(http.errorToString(httpCode));
    Serial.println("S6-27 HASIL : REQUEST GAGAL, KODE ERROR DITANGANI");
    Serial.println("Cek Wi-Fi, DNS, NTP, CA GTS Root R1, atau akses Vercel.");
    Serial.println("Jika TLS gagal, koordinasikan pemeriksaan rantai sertifikat dengan Full Stack.");
  }

  http.end();
  Serial.println("====================================");
  Serial.println();
}

// ========================================================
// S6-27 - TES NEGATIF OPSIONAL, tekan F lalu Enter.
// Menggunakan .invalid untuk sengaja memicu kegagalan DNS/transport.
// Tidak menghubungi endpoint asli, tidak mengirim token, tidak menulis
// data ke Supabase. Ini BUKAN tes timeout aplikasi Django.
// ========================================================
void ujiGagalRequestS627() {
  Serial.println();
  Serial.println("===== S6-27: PENGUJIAN KEGAGALAN REQUEST =====");
  Serial.println("MODE          : SIMULASI DNS/TRANSPORT GAGAL");
  Serial.println("Wi-Fi         : tetap harus TERHUBUNG");
  Serial.println("Backend asli  : TIDAK DIHUBUNGI");

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("DIBATALKAN    : Wi-Fi ESP32 tidak terhubung");
    Serial.println("Ini bukan pengujian server tidak tersedia.");
    Serial.println("===========================================");
    return;
  }

  WiFiClientSecure client;
  client.setCACert(GTS_ROOT_R1);
  HTTPClient http;
  http.setConnectTimeout(15000);
  http.setTimeout(15000);
  if (!http.begin(client, URL_UJI_GAGAL_S627)) {
    Serial.println("GAGAL        : URL tes tidak bisa diinisialisasi");
    Serial.println("===========================================");
    return;
  }
  http.addHeader("Content-Type", "application/json");
  // Nilai contoh, tidak berasal dari sensor dan tidak dikirim ke backend asli.
  const char* payloadUji = "{\"device_id\":\"ESP32-001\",\"distance_cm\":54.54,\"fill_percent\":0.0}";
  Serial.print("Endpoint tes  : ");
  Serial.println(URL_UJI_GAGAL_S627);
  Serial.println("Mengirim POST tes tanpa token ...");
  unsigned long awal = millis();
  int status = http.POST(payloadUji);
  unsigned long durasi = millis() - awal;
  Serial.print("Durasi request: ");
  Serial.print(durasi);
  Serial.println(" ms");
  if (status < 0) {
    Serial.print("GAGAL TRANSPORT: ");
    Serial.println(http.errorToString(status));
    Serial.println("HASIL         : GAGAL REQUEST DITANGANI TANPA RESET ESP32");
    Serial.println("KETERANGAN    : Gagal DNS/transport, BUKAN timeout Django");
  } else {
    Serial.print("HTTP Status   : ");
    Serial.println(status);
    Serial.println("KETERANGAN    : Ada respons, periksa DNS/proxy jaringan");
  }
  http.end();
  Serial.println("Sensor/GPS dan jadwal POST normal tetap berjalan.");
  Serial.println("===========================================");
  Serial.println();
}

// ========================================================
// S6-21: validasi format decimal degrees.
// Batas: latitude [-90, 90], longitude [-180, 180].
// Koordinat GPS lama HANYA untuk tampilan, tidak pernah dikirim pada S6-28.
// ========================================================
// Usia <= 5 dtk = pembaruan GPS masih segar.
// Koordinat terakhir tetap ditampilkan jika terlambat, TAPI jelas dilabeli
// sebagai data historis, bukan posisi terkini. Ini bukan memperkuat sinyal RF.
bool koordinatDalamRentang(double latitude, double longitude) {
  return isfinite(latitude) && isfinite(longitude) &&
         latitude >= -90.0 && latitude <= 90.0 &&
         longitude >= -180.0 && longitude <= 180.0;
}

bool koordinatGPSSiap() {
  const SnapshotGPS s = bacaSnapshotGPS();
  return s.tersedia && s.lokasiValid &&
         s.usiaLokasiMs < BATAS_USIA_FIX_GPS_MS &&
         koordinatDalamRentang(s.latitude, s.longitude);
}

// G di Serial Monitor: simulasi pengujian fungsi, bukan data GPS fisik.
void ujiValidasiGPSS621() {
  struct KasusKoordinat {
    const char* nama;
    double latitude;
    double longitude;
  };
  const KasusKoordinat kasus[] = {
    {"Dalam rentang", -5.358032, 105.265155},
    {"Latitude > 90", 95.0, 105.265155},
    {"Longitude > 180", -5.358032, 190.0},
    {"Latitude bukan angka", NAN, 105.265155}
  };

  Serial.println();
  Serial.println("===== SIMULASI VALIDASI GPS S6-21 =====");
  Serial.println("HANYA PENGUJIAN FUNGSI; BUKAN GPS FISIK; TIDAK DIKIRIM");
  for (unsigned int i = 0; i < sizeof(kasus) / sizeof(kasus[0]); i++) {
    Serial.print("Kasus         : "); Serial.println(kasus[i].nama);
    if (koordinatDalamRentang(kasus[i].latitude, kasus[i].longitude)) {
      Serial.println("Status GPS    : VALID");
      Serial.println("Format        : DECIMAL DEGREES (JSON number)");
      Serial.print("Contoh JSON   : {\"latitude\":");
      Serial.print(kasus[i].latitude, 6);
      Serial.print(",\"longitude\":");
      Serial.print(kasus[i].longitude, 6);
      Serial.println("}");
    } else {
      Serial.println("Status GPS    : INVALID (rentang/angka tidak sesuai)");
      Serial.println("Koordinat     : TIDAK BOLEH DIGUNAKAN");
    }
    Serial.println("---------------------------------------");
  }
  Serial.println("Ini koordinat simulasi dan TIDAK BOLEH digunakan dalam HTTPS POST.");
  Serial.println("=======================================");
  Serial.println();
}

// Baca status FIX hanya dari data NMEA. Jika satelit/antenanya tidak siap,
// kode ini TIDAK mengarang koordinat atau memaksa status VALID.
void tampilkanGps() {
  const SnapshotGPS s = bacaSnapshotGPS();
  if (!s.tersedia) {
    Serial.println("Status GPS    : PEMBACA GPS SEDANG SIBUK");
    return;
  }
  const bool koordinatAda = s.lokasiValid &&
      koordinatDalamRentang(s.latitude, s.longitude);
  const unsigned long usiaMs = koordinatAda ? s.usiaLokasiMs : 0UL;
  const bool posisiSegar = koordinatAda && usiaMs < BATAS_USIA_FIX_GPS_MS;

  if (posisiSegar) {
    Serial.println("Status GPS    : VALID (fix baru, koordinat dalam rentang)");
  } else if (koordinatAda && usiaMs < BATAS_TRANSISI_GPS_MS) {
    Serial.println("Status GPS    : UPDATE TERLAMBAT (menunggu fix terbaru)");
    Serial.println("GPS           : Posisi terakhir, BUKAN posisi live");
  } else if (koordinatAda) {
    Serial.println("Status GPS    : FIX HILANG / BELUM PULIH");
    Serial.println("GPS           : Posisi terakhir tersimpan, BUKAN posisi live");
  } else {
    Serial.println("GPS           : Belum mendapatkan fix valid");
    Serial.println("Status GPS    : KOORDINAT BELUM TERSEDIA");
  }

  if (koordinatAda) {
    Serial.print(posisiSegar ? "Latitude      : " : "Latitude lama : ");
    Serial.println(s.latitude, 6);
    Serial.print(posisiSegar ? "Longitude     : " : "Longitude lama: ");
    Serial.println(s.longitude, 6);
    Serial.print("Usia fix      : ");
    Serial.print(usiaMs / 1000UL);
    Serial.println(" detik");
  }

  if (s.satelitValid && s.usiaSatelitMs < 10000UL) {
    Serial.print("Satelit digunakan  : ");
    Serial.println(s.satelitDigunakan);
  } else {
    Serial.println("Satelit digunakan  : Belum tersedia / data lama");
  }
  if (s.satelitTerdeteksiValid && s.usiaSatelitTerdeteksiMs < 10000UL) {
    Serial.print("Satelit terdeteksi : ");
    Serial.println(s.satelitTerdeteksiValue);
  } else {
    Serial.println("Satelit terdeteksi : Belum tersedia / data lama");
  }
  if (s.hdopValid && s.usiaHdopMs < 10000UL) {
    Serial.print("HDOP GPS      : ");
    Serial.println(s.hdop, 2);
  } else {
    Serial.println("HDOP GPS      : Belum tersedia / data lama");
  }
  if (s.altitudeValid && s.usiaAltitudeMs < 10000UL && posisiSegar) {
    Serial.print("Altitude      : ");
    Serial.print(s.altitudeMeter, 2);
    Serial.println(" meter");
  }
  if (koordinatAda) {
    Serial.print(posisiSegar ? "OpenStreetMap : " : "Peta posisi lama: ");
    Serial.print("https://www.openstreetmap.org/?mlat=");
    Serial.print(s.latitude, 6);
    Serial.print("&mlon=");
    Serial.print(s.longitude, 6);
    Serial.print("#map=18/");
    Serial.print(s.latitude, 6);
    Serial.print("/");
    Serial.println(s.longitude, 6);
  }
}

// Laporkan DELTA tiap 10 detik. Angka total checksum adalah kumulatif.
void pantauKesehatanGPS() {
  const unsigned long sekarang = millis();
  if (sekarang - waktuDiagGPSTerakhir < INTERVAL_DIAG_GPS_MS) return;
  waktuDiagGPSTerakhir = sekarang;

  const SnapshotGPS s = bacaSnapshotGPS();
  if (!s.tersedia) return;
  const unsigned long tambahKarakter = s.chars - karakterGPSTerakhir;
  const unsigned long tambahValid = s.passed - kalimatGPSTerakhir;
  const unsigned long tambahGagal = s.failed - checksumGagalTerakhir;
  karakterGPSTerakhir = s.chars;
  kalimatGPSTerakhir = s.passed;
  checksumGagalTerakhir = s.failed;

  Serial.println("===== DIAGNOSA GPS / 10 DETIK =====");
  Serial.print("Karakter NMEA baru : "); Serial.println(tambahKarakter);
  Serial.print("Kalimat valid baru : "); Serial.println(tambahValid);
  Serial.print("Checksum gagal baru: "); Serial.println(tambahGagal);
  if (tambahKarakter == 0) {
    Serial.println("INDIKASI: ESP32 tidak menerima NMEA; cek TX GPS -> RX2, daya GPS.");
  } else if (tambahValid == 0) {
    Serial.println("INDIKASI: belum ada kalimat valid, periksa UART/baud/kabel.");
  } else if (tambahGagal > tambahValid) {
    Serial.println("CATATAN: checksum gagal dominan; periksa daya, kabel, dan UART.");
  }
  Serial.println("=================================");
}

// ========================================================
// S7-14: FAILOVER 4 SSID - WiFi.begin() bergiliran.
// Tidak mengandalkan WiFiMulti, scan otomatis, atau sinyal paling kuat.
// Setelah koneksi putus dari satu SSID, coba SSID berikutnya.
// Berhasil terhubung tidak berarti internet/API pasti tersedia;
// HTTPS POST tetap harus diperiksa dengan P atau timer lima menit.
// ========================================================
void mulaiKandidatWifiS714() {
  if (jumlahJaringanTerdaftar == 0) return;

  for (byte loncat = 0; loncat < TOTAL_JARINGAN_S714; loncat++) {
    byte i = posisiBerikutS714;
    posisiBerikutS714 = (posisiBerikutS714 + 1) % TOTAL_JARINGAN_S714;
    if (!jaringanS714[i].aktif) continue;

    indeksSsidSedangDicobaS714 = i;
    sedangMencobaWiFiS714 = true;
    waktuMulaiKoneksiS714 = millis();
    jumlahDicobaS714++;
    jumlahPercobaanReconnect++;

    Serial.println();
    Serial.println("===== S7-14: MENCOBA SSID =====");
    Serial.print("Percobaan ke : "); Serial.println(jumlahPercobaanReconnect);
    Serial.print("Jenis        : "); Serial.println(jaringanS714[i].nama);
    Serial.print("SSID dicoba  : "); Serial.println(jaringanS714[i].ssid);
    Serial.println("Menunggu sampai 15 detik (password tidak ditampilkan) ...");
    Serial.println("==============================");

    adaAlasanTerputusS714 = false;
    // WiFi.begin() menentukan AP yang ingin dicoba, tanpa scan lebih dulu.
    WiFi.begin(jaringanS714[i].ssid, jaringanS714[i].sandi);
    return;
  }
}

void tampilkanDiagnosaWiFiS714() {
  Serial.println("===== S7-14: DIAGNOSA WIFI (W) =====");
  Serial.print("WiFi.status() : "); Serial.println((int)WiFi.status());
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("SSID aktif    : "); Serial.println(WiFi.SSID());
    Serial.print("IP Address    : "); Serial.println(WiFi.localIP());
    Serial.println("Sudah terhubung; tidak melakukan scan saat online.");
  } else {
    if (sedangMencobaWiFiS714) {
      Serial.print("Sedang coba   : ");
      Serial.println(jaringanS714[indeksSsidSedangDicobaS714].ssid);
      Serial.println("Tunggu percobaan selesai sebelum scan.");
    } else {
      Serial.println("Memindai jaringan 2.4 GHz yang terlihat ...");
      int16_t n = WiFi.scanNetworks(false, true);
      if (n < 0) {
        Serial.println("Scan gagal. Coba W lagi saat jaringan offline.");
      } else {
        for (byte j = 0; j < TOTAL_JARINGAN_S714; j++) {
          if (!jaringanS714[j].aktif) continue;
          bool terlihat = false;
          int32_t rssi = -127;
          for (int16_t k = 0; k < n; k++) {
            if (WiFi.SSID(k) == jaringanS714[j].ssid) {
              terlihat = true;
              if (WiFi.RSSI(k) > rssi) rssi = WiFi.RSSI(k);
            }
          }
          Serial.print(jaringanS714[j].nama);
          Serial.print(" : "); Serial.print(jaringanS714[j].ssid);
          if (terlihat) {
            Serial.print(" | TERLIHAT, RSSI "); Serial.print(rssi);
            Serial.println(" dBm");
          } else {
            Serial.println(" | TIDAK TERLIHAT");
          }
        }
        WiFi.scanDelete();
      }
    }
  }
  Serial.println("=====================================");
}

void kelolaKoneksiWiFi() {
  unsigned long sekarang = millis();
  if (sekarang - waktuCekWiFiTerakhir < INTERVAL_CEK_WIFI_MS) return;
  waktuCekWiFiTerakhir = sekarang;

  if (WiFi.status() == WL_CONNECTED) {
    String ssidAktif = WiFi.SSID();
    if (!wifiStatusTerakhir || !wifiSudahDilaporkan ||
        namaJaringanTerakhir != ssidAktif) {
      Serial.println();
      Serial.println("===== S7-14: MULTI-WIFI SUKSES =====");
      if (wifiPernahTerhubung && namaJaringanTerakhir != ssidAktif) {
        Serial.print("PINDAH SSID  : "); Serial.print(namaJaringanTerakhir);
        Serial.print(" -> "); Serial.println(ssidAktif);
      } else {
        Serial.println(wifiPernahTerhubung ?
            "HASIL       : WI-FI TERHUBUNG KEMBALI" :
            "HASIL       : WI-FI TERHUBUNG");
      }
      Serial.print("SSID AKTIF  : "); Serial.println(ssidAktif);
      Serial.print("IP Address  : "); Serial.println(WiFi.localIP());
      Serial.println("===================================");
      wifiSudahDilaporkan = true;
      wifiPernahTerhubung = true;
      namaJaringanTerakhir = ssidAktif;
    }
    wifiStatusTerakhir = true;
    sedangMencobaWiFiS714 = false;
    jumlahDicobaS714 = 0;
    waktuSiklusSelesaiS714 = 0;
    for (byte i = 0; i < TOTAL_JARINGAN_S714; i++) {
      if (ssidAktif == jaringanS714[i].ssid) {
        indeksSsidTerhubungS714 = i;
        break;
      }
    }
    return;
  }

  // Kehilangan Wi-Fi yang sebelumnya terhubung.
  if (wifiStatusTerakhir) {
    wifiStatusTerakhir = false;
    sedangMencobaWiFiS714 = false;
    jumlahDicobaS714 = 0;
    waktuSiklusSelesaiS714 = 0;
    if (indeksSsidTerhubungS714 >= 0) {
      posisiBerikutS714 = (indeksSsidTerhubungS714 + 1) % TOTAL_JARINGAN_S714;
    }
    Serial.println();
    Serial.println("===== S7-14: WI-FI TERPUTUS =====");
    Serial.print("SSID terakhir: "); Serial.println(namaJaringanTerakhir);
    Serial.println("Mencoba jaringan berikutnya secara otomatis...");
    Serial.println("=================================");
  }

  // Sudah mencoba satu SSID, beri kesempatan hingga 15 detik.
  if (sedangMencobaWiFiS714) {
    if (sekarang - waktuMulaiKoneksiS714 < BATAS_KONEKSI_WIFI_MS) return;
    Serial.println();
    Serial.println("===== S7-14: GAGAL SSID =====");
    Serial.print("SSID gagal   : ");
    Serial.println(jaringanS714[indeksSsidSedangDicobaS714].ssid);
    Serial.print("WiFi.status  : "); Serial.println((int)WiFi.status());
    if (adaAlasanTerputusS714) {
      Serial.print("Reason ESP32 : "); Serial.println((int)alasanTerputusS714);
    }
    Serial.println("Lanjut mencoba SSID alternatif...");
    Serial.println("============================");
    sedangMencobaWiFiS714 = false;
  }

  if (jumlahJaringanTerdaftar == 0) return;
  if (jumlahDicobaS714 >= jumlahJaringanTerdaftar) {
    if (waktuSiklusSelesaiS714 == 0) {
      waktuSiklusSelesaiS714 = sekarang;
      Serial.println("[S7-14] Semua SSID sudah dicoba; jeda 5 detik lalu ulang.");
    }
    if (sekarang - waktuSiklusSelesaiS714 < JEDA_SIKLUS_WIFI_MS) return;
    jumlahDicobaS714 = 0;
    waktuSiklusSelesaiS714 = 0;
  }
  mulaiKandidatWifiS714();
}

void setup() {
  Serial.begin(115200);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  gpsSerial.setRxBufferSize(BUFFER_GPS_RX_BYTES);
  gpsSerial.begin(9600, SERIAL_8N1, GPS_RX, GPS_TX);

  mutexGPS = xSemaphoreCreateMutex();
  if (mutexGPS == nullptr ||
      xTaskCreatePinnedToCore(taskBacaGPS, "GPS_UART2", 4096, nullptr,
                              2, &handlePembacaGPS, 0) != pdPASS) {
    Serial.println("FATAL: gagal menyiapkan pembaca GPS; periksa memori ESP32.");
    while (true) delay(1000);
  }

  WiFi.mode(WIFI_STA);
  WiFi.persistent(false);
  WiFi.setAutoReconnect(false);
  WiFi.onEvent(tanganiEventWiFiS714);
  daftarkanWiFiS714();
  if (jumlahJaringanTerdaftar == 0) {
    Serial.println("[S7-14] PERINGATAN: isi SSID/password pada salinan lokal!");
  }
  waktuCekWiFiTerakhir = millis() - INTERVAL_CEK_WIFI_MS;

  Serial.println();
  Serial.println("====================================");
  Serial.println(" SMARTBIN S7-14: MULTI-WIFI + VERCEL (basis S6-28)");
  Serial.println(" S5-20: KALIBRASI KEPENUHAN TIDAK BERUBAH");
  Serial.println("====================================");
  Serial.print("Tinggi tong manual  : "); Serial.println(TINGGI_TONG_CM, 1);
  Serial.print("Margin maksimum     : "); Serial.println(MARGIN_CM, 1);
  Serial.print("Acuan kosong (0%)   : "); Serial.println(JARAK_KOSONG_CM, 1);
  Serial.print("Acuan penuh (100%)  : "); Serial.println(JARAK_PENUH_CM, 1);
  Serial.print("Batas validasi      : ");
  Serial.print(JARAK_MIN_VALID_CM, 1); Serial.print(" - ");
  Serial.println(JARAK_MAX_VALID_CM, 1);
  Serial.println("Filter: 4 dari 5 pembacaan serupa (rentang <= 1.5 cm)");
  Serial.println("<21.6 cm: INDIKASI OVERLOAD; 21.6 cm: PENUH");
  Serial.println(">21.6 cm: NORMAL lagi jika pembacaan stabil");
  Serial.println("Tanpa kunci pasca penuh / tanpa reset petugas di ESP32");
  Serial.println("Baca sensor: 1 detik; POST otomatis: setiap 5 menit");
  Serial.println("S7-14: 3 SSID, coba bergiliran otomatis bila Wi-Fi terputus");
  Serial.println("S6-25: tekan D lalu Enter untuk periksa ID perangkat/tong");
  tampilkanIdentitasS625();
  Serial.println("Uji S5-19: V/I/A/T; uji rumus S5-20: K lalu Enter");
  Serial.println("Uji S6-28: tekan J untuk melihat JSON dengan GPS opsional (tanpa POST)");
  Serial.println("Uji HTTPS POST Vercel: tekan P; GPS ikut hanya jika fix aktual valid");
  Serial.println("Uji S6-27 : tekan F lalu Enter (gagal DNS/transport, aman untuk backend)");
  Serial.println("Uji Vercel : tekan P untuk POST sensor ke endpoint Vercel");
  Serial.println("Uji S6-21: tekan G lalu Enter untuk simulasi validasi GPS");
  Serial.println("S7-14: matikan hanya Mobile Hotspot LAPTOP saat hotspot HP aktif");
  Serial.println("Diagnosa Wi-Fi: tekan W (ketika offline); POST HTTPS: tekan P");
  Serial.println("GPS UART2 dibaca di task mandiri, termasuk saat TLS/NTP aktif");
  Serial.println("Diagnosa GPS: baca karakter NMEA/10dtk, HDOP, usia fix, posisi terakhir");
  Serial.println("GPS: jika fix <5dtk dan valid, latitude/longitude ikut POST; lainnya dihilangkan");
  Serial.println();
  waktuKirimTerakhir = millis();  // S6-23: percobaan POST pertama +5 menit
}

void loop() {
  // GPS diproses terus di task mandiri; loop() tidak boleh membaca UART2 lagi.
  // Pemilihan SSID nonblocking; pembacaan sensor tetap berjalan.
  pantauKesehatanGPS(); // Diagnosis GPS tiap 10 detik, tanpa reset GPS
  kelolaKoneksiWiFi(); // S7-14: pilih jaringan alternatif jika terputus

  while (Serial.available() > 0) {
    char input = (char)Serial.read();
    if (input == 'P' || input == 'p') {
      kirimMonitoringHTTPSManual();
    } else if (input == 'F' || input == 'f') {
      ujiGagalRequestS627();
    } else if (input == 'J' || input == 'j') {
      Serial.println("=== S6-28: UJI PAYLOAD JSON TANPA POST ===");
      if (dataJsonTersedia) {
        const PayloadMonitoringS628 hasil =
            buatPayloadMonitoringS628(jarakUntukJson, persenUntukJson);
        tampilkanRingkasanPayloadS628(hasil);
        Serial.println(hasil.json);
      } else {
        Serial.println("DATA BELUM STABIL / TIDAK VALID: JSON tidak dibuat");
      }
      Serial.println("BELUM DIKIRIM KE API");
      Serial.println("==============================");
    } else if (input == 'W' || input == 'w') {
      tampilkanDiagnosaWiFiS714();
    } else if (input == 'D' || input == 'd') {
      tampilkanIdentitasS625();
    } else if (input == 'G' || input == 'g') {
      ujiValidasiGPSS621();
    } else if (input == 'K' || input == 'k') ujiSimulasiKalibrasi();
    else ujiSimulasiS519(input);
  }

  if (millis() - waktuBacaTerakhir >= INTERVAL_BACA_MS) {
    waktuBacaTerakhir = millis();

    float jarakMentah = bacaJarak();
    // Diulang setiap siklus: JSON tidak boleh mewakili data lama.
    dataJsonTersedia = false;
    simpanRiwayat(jarakMentah);

    Serial.println("===== DATA SMARTBIN =====");
    if (WiFi.status() == WL_CONNECTED) {
      Serial.println("Wi-Fi         : TERHUBUNG");
      Serial.print("IP Address    : ");
      Serial.println(WiFi.localIP());
    } else {
      Serial.println("Wi-Fi         : BELUM TERHUBUNG");
    }

    tampilkanHasilJarak(jarakMentah);

    float jarakStabil = NAN;
    bool stabil = ambilJarakStabil(jarakMentah, jarakStabil);

    if (stabil) {
      float persen = hitungKepenuhan(jarakStabil);
      if (isfinite(persen)) {
        // Tambahan S5-22 saja, tidak mengubah filter / persentase.
        jarakUntukJson = jarakStabil;
        persenUntukJson = persen;
        dataJsonTersedia = true;
        adaDataTerakhir = true;
        jarakTerakhirValid = jarakStabil;
        persenTerakhirValid = persen;
        Serial.println("Kualitas Data  : STABIL");
        Serial.print("Jarak terfilter: ");
        Serial.print(jarakStabil, 2);
        Serial.println(" cm");
        Serial.print("Kepenuhan     : ");
        Serial.print(persen, 2);
        Serial.println("%");

        // PENAMBAHAN SAJA: status tong berdasarkan nilai TERFILTER.
        // Pembacaan NORMAL 22/23/29 cm tetap diproses dan dihitung.
        if (jarakStabil < JARAK_PENUH_CM) {
          Serial.println("Status Tong   : OVERLOAD (indikasi)");
          Serial.println("Keterangan    : Melewati batas penuh 21.6 cm;");
          Serial.println("                mendekati blind zone sensor.");
          Serial.println("                Jarak fisik sebenarnya belum pasti.");
        } else if (jarakStabil <= JARAK_PENUH_CM) {
          Serial.println("Status Tong   : PENUH");
        } else if (persen <= 0.0f) {
          Serial.println("Status Tong   : KOSONG");
        } else if (persen >= 80.0f) {
          Serial.println("Status Tong   : HAMPIR PENUH");
        } else {
          Serial.println("Status Tong   : TERISI");
        }
      }
    } else {
      if (jumlahTercatat < JUMLAH_SAMPEL) {
        Serial.println("Kualitas Data  : MENUNGGU 5 PEMBACAAN");
      } else {
        Serial.println("Kualitas Data  : TIDAK STABIL / TIDAK VALID");
      }
      Serial.println("Kepenuhan     : TIDAK TERSEDIA (saat ini)");
      if (adaDataTerakhir) {
        Serial.print("Terakhir valid: ");
        Serial.print(persenTerakhirValid, 2);
        Serial.println("% (DATA LAMA, BUKAN KONDISI TERBARU)");
      }
    }

    tampilkanGps();

    const SnapshotGPS statusNMEA = bacaSnapshotGPS();
    if (statusNMEA.tersedia) {
      Serial.print("Data GPS diterima : ");
      Serial.println(statusNMEA.chars);
      Serial.print("Kalimat GPS valid : ");
      Serial.println(statusNMEA.passed);
      Serial.print("Checksum gagal    : ");
      Serial.println(statusNMEA.failed);
    }

    Serial.println("==============================");
    Serial.println();
  }

  // S6-23: pengiriman otomatis setiap 5 menit.
  // Jika Wi-Fi putus, fungsi POST akan melewati pengiriman tersebut.
  // Tidak ada pengiriman susulan instan di luar interval 5 menit.
  if (millis() - waktuKirimTerakhir >= INTERVAL_KIRIM_MS) {
    waktuKirimTerakhir = millis();
    jumlahPercobaanOtomatis++;
    Serial.println();
    Serial.println("===== S6-23: PENGIRIMAN OTOMATIS =====");
    Serial.print("Percobaan ke : ");
    Serial.println(jumlahPercobaanOtomatis);
    Serial.println("Interval    : 300 detik (5 menit)");
    Serial.println("Tanpa input P dari Serial Monitor");
    kirimMonitoringHTTPSManual();
  }
}
