import { getReportErrorMessage } from './reportMessages.js';

async function reportRequest(path, options = {}) {
  const isTracking = path.includes('/track/');

  let response;

  try {
    response = await fetch(path, {
      ...options,
      cache: 'no-store',
      credentials: 'omit',
      headers: {
        Accept: 'application/json',
        ...options.headers,
      },
    });
  } catch {
    throw new Error(
      'Sistem tidak dapat terhubung ke server. Periksa koneksi internet Anda, kemudian coba kembali.'
    );
  }

  const body = await response.json().catch(() => null);

  if (!response.ok) {
    throw new Error(
      getReportErrorMessage(
        response.status,
        body?.detail,
        response.headers.get('Retry-After'),
        isTracking
      )
    );
  }

  if (!body?.report) {
    throw new Error(
      'Respons layanan belum dapat diproses. Silakan coba kembali nanti.'
    );
  }

  return body.report;
}

async function compressReportPhoto(file) {
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
    throw new Error('Format foto tidak didukung.');
  }

  if (file.size > 5 * 1024 * 1024) {
    throw new Error('Ukuran foto maksimal 5 MB.');
  }

  const image = await createImageBitmap(file);

  try {
    const scale = Math.min(
      1,
      1600 / Math.max(image.width, image.height)
    );

    const canvas = document.createElement('canvas');

    canvas.width = Math.max(1, Math.round(image.width * scale));
    canvas.height = Math.max(1, Math.round(image.height * scale));

    const context = canvas.getContext('2d');

    if (!context) {
      throw new Error('Foto tidak dapat diproses.');
    }

    context.fillStyle = '#ffffff';
    context.fillRect(0, 0, canvas.width, canvas.height);

    context.drawImage(
      image, 0, 0, canvas.width, canvas.height
    );

    const blob = await new Promise(resolve => {
      canvas.toBlob(resolve, 'image/jpeg', 0.8);
    });

    if (!blob || blob.size > 3 * 1024 * 1024) {
      throw new Error('Foto terlalu besar untuk dikirim.');
    }

    return blob;

  } finally {
    image.close();
  }
}

export async function submitCitizenReport(payload, photo = null) {
  if (!photo) {
    return reportRequest('/api/reports/', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload),
    });
  }

  let compressed;

  try {
    compressed = await compressReportPhoto(photo);
  } catch {
    throw new Error(
      'Foto tidak dapat diproses. Silakan pilih foto lain dengan format dan ukuran yang sesuai.'
    );
  }
  const form = new FormData();

  for (const [key, value] of Object.entries(payload)) {
    if (value !== null && value !== undefined) {
      form.append(key, String(value));
    }
  }

  form.append('foto', compressed, 'laporan.jpg');

  return reportRequest('/api/reports/', {
    method: 'POST',
    body: form,
  });
}

export function trackCitizenReport(code) {
  return reportRequest(
    `/api/reports/track/${encodeURIComponent(code)}/`,
    { method: 'GET' }
  );
}
