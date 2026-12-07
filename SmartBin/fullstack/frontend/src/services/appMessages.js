const contexts = {
  auth: 'Verifikasi akun',
  monitoring: 'Data monitoring',
  history: 'Riwayat pembacaan',
  report: 'Laporan',
  photo: 'Lampiran foto',
  clustering: 'Analisis AI',
  publicClustering: 'Ringkasan analisis AI',
};

export function getAppMessage(status, context, detail = '') {
  const subject = contexts[context] || 'Layanan SMARTBIN';
  const text = typeof detail === 'string'
    ? detail.toLowerCase()
    : '';

  if (status === 400) {
    if (context === 'report') {
      if (text.includes('catatan')) {
        return 'Periksa catatan penanganan. Gunakan 10 sampai 1000 karakter jika catatan diperlukan.';
      }
      if (text.includes('kategori')) {
        return 'Silakan pilih kategori penanganan yang sesuai.';
      }
      return 'Periksa kembali informasi penanganan laporan.';
    }

    return 'Periksa kembali informasi yang dimasukkan sebelum melanjutkan.';
  }

  if (status === 401) {
    return 'Sesi Anda tidak tersedia atau telah berakhir. Silakan masuk kembali.';
  }

  if (status === 403) {
    return 'Anda tidak memiliki izin untuk mengakses fitur atau melakukan tindakan ini.';
  }

  if (status === 404) {
    if (context === 'photo') {
      return 'Lampiran foto tidak ditemukan atau tidak dapat diakses.';
    }

    if (context === 'report') {
      return 'Laporan tidak ditemukan atau tidak dapat diakses.';
    }

    return `${subject} yang diminta tidak ditemukan.`;
  }

  if (status === 409) {
    if (text.includes('status akhir')) {
      return 'Laporan sudah memiliki status akhir dan tidak dapat diubah kembali.';
    }

    return 'Kondisi data tidak memungkinkan tindakan ini. Silakan perbarui halaman dan periksa status terbaru.';
  }

  if (status === 429) {
    return 'Terlalu banyak permintaan dalam waktu singkat. Silakan tunggu beberapa saat sebelum mencoba kembali.';
  }

  if (status === 408 || status === 504) {
    return 'Layanan membutuhkan waktu lebih lama dari biasanya. Silakan coba kembali.';
  }

  return `${subject} sementara tidak dapat diproses. Silakan coba kembali nanti.`;
}

export function getAuthMessage(error, action = 'login') {
  const code = String(error?.code || '');
  const message = String(error?.message || '').toLowerCase();
  const status = Number(error?.status || 0);

  if (code === 'invalid_credentials' ||
      message.includes('invalid login credentials')) {
    return 'Email atau kata sandi tidak sesuai. Silakan periksa kembali.';
  }

  if (code === 'email_not_confirmed') {
    return 'Email akun belum dikonfirmasi. Silakan hubungi Admin.';
  }

  if (status === 429 ||
      code.includes('rate_limit')) {
    return 'Terlalu banyak percobaan masuk. Silakan tunggu beberapa saat sebelum mencoba kembali.';
  }

  if (message.includes('fetch') ||
      message.includes('network')) {
    return 'Tidak dapat terhubung ke layanan SMARTBIN. Periksa koneksi internet Anda.';
  }

  if (action === 'logout') {
    return 'Proses keluar belum berhasil. Silakan coba kembali.';
  }

  if (action === 'session') {
    return 'Sesi pengguna tidak dapat diverifikasi. Silakan masuk kembali.';
  }

  return 'Proses masuk belum berhasil. Silakan coba kembali atau hubungi Admin.';
}

export async function safeFetch(path, options) {
  try {
    return await fetch(path, options);
  } catch (error) {
    if (error?.name === 'AbortError') throw error;

    throw new Error(
      'Sistem tidak dapat terhubung ke server. Periksa koneksi internet Anda, kemudian coba kembali.',
      { cause: error }
    );
  }
}

export async function safeJson(response, context) {
  try {
    return await response.json();
  } catch (error) {
    if (error?.name === 'AbortError') throw error;

    throw new Error(
      getAppMessage(503, context),
      { cause: error }
    );
  }
}
