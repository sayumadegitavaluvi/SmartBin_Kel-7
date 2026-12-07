/**
 * Pesan laporan warga berdasarkan kondisi API.
 * Informasi teknis server tidak ditampilkan.
 */

function formatWaitingTime(retryAfter) {
  if (!retryAfter) return '';

  const seconds = Number(retryAfter);

  if (!Number.isFinite(seconds) || seconds <= 0) {
    return '';
  }

  if (seconds < 60) {
    return `${Math.ceil(seconds)} detik`;
  }

  return `${Math.ceil(seconds / 60)} menit`;
}

export function getReportErrorMessage(
  status,
  detail,
  retryAfter,
  isTracking = false
) {
  const wait = formatWaitingTime(retryAfter);

  switch (status) {
    case 400: {
      const message = typeof detail === 'string'
        ? detail.toLowerCase()
        : '';

      if (message.includes('foto') ||
          message.includes('gambar')) {
        return 'Foto tidak dapat diproses. Pastikan ukuran dan format foto sesuai ketentuan.';
      }

      if (message.includes('deskripsi')) {
        return 'Deskripsi masalah harus terdiri dari 10–1000 karakter.';
      }

      if (message.includes('kategori')) {
        return 'Silakan pilih jenis masalah yang tersedia.';
      }

      if (message.includes('nama')) {
        return 'Nama pelapor maksimal 100 karakter.';
      }

      if (message.includes('id_tong') ||
          message.includes('tempat sampah')) {
        return 'Silakan pilih tempat sampah yang tersedia.';
      }

      return isTracking
        ? 'Periksa kembali kode pelacakan Anda.'
        : 'Periksa kembali informasi laporan dan pastikan seluruh data wajib telah diisi.';
    }

    case 401:
    case 403:
      return 'Permintaan belum dapat diproses. Silakan muat ulang halaman dan coba kembali.';

    case 404:
      return isTracking
        ? 'Laporan tidak ditemukan. Pastikan kode pelacakan Anda sudah benar.'
        : 'Tempat sampah yang dipilih tidak ditemukan. Silakan pilih kembali tempat sampah.';

    case 408:
      return 'Permintaan membutuhkan waktu terlalu lama. Silakan periksa koneksi Anda dan coba kembali.';

    case 413:
      return 'Ukuran lampiran foto terlalu besar. Silakan pilih foto dengan ukuran yang lebih kecil.';

    case 415:
      return 'Format lampiran tidak didukung. Gunakan foto JPG, PNG, atau WebP.';

    case 429:
      return isTracking
        ? `Anda terlalu sering melakukan pelacakan laporan. ${wait ? `Silakan coba kembali dalam ${wait}.` : 'Silakan tunggu beberapa saat sebelum mencoba kembali.'}`
        : `Batas pengiriman laporan tercapai. ${wait ? `Silakan coba kembali dalam ${wait}.` : 'Silakan tunggu beberapa saat sebelum mengirim laporan kembali.'}`;

    default:
      if (status >= 500) {
        return 'Layanan SMARTBIN sedang mengalami gangguan sementara. Silakan coba kembali nanti.';
      }

      return 'Permintaan belum dapat diproses. Silakan coba kembali.';
  }
}
