const { handleUpload } = require('@vercel/blob/client');

function sanitizePathname(bookId, filename) {
  const safeId = String(bookId || '').replace(/[^a-zA-Z0-9_-]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 80) || 'book';
  const base = String(filename || 'book.pdf').replace(/\.pdf$/i, '');
  const safeStem = base.replace(/[^a-zA-Z0-9._-]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 60) || 'book';
  return `books/${safeId}/${safeStem}.pdf`;
}

function getBlobAccess() {
  return String(process.env.BLOB_ACCESS || '').trim().toLowerCase() === 'private' ? 'private' : 'public';
}

async function probeBlobMpu(token, access) {
  const url = 'https://blob.vercel-storage.com/mpu?pathname=books/_diag.pdf';
  try {
    const r = await fetch(url, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${token}`,
        'x-api-version': '10',
        'x-mpu-action': 'create',
        'x-content-type': 'application/pdf',
        'x-vercel-blob-access': access,
      },
    });
    const text = await r.text().catch(() => '');
    if (r.ok) {
      let data = null;
      try { data = JSON.parse(text); } catch {}
      if (data?.uploadId && data?.key) {
        fetch('https://blob.vercel-storage.com/mpu?pathname=books/_diag.pdf', {
          method: 'POST',
          headers: {
            Authorization: `Bearer ${token}`,
            'x-api-version': '10',
            'x-mpu-action': 'abort',
            'x-mpu-upload-id': data.uploadId,
            'x-mpu-key': data.key,
          },
        }).catch(() => {});
      }
      return { ok: true, status: r.status, detail: 'ok' };
    }
    console.error('[api/blob-token] MPU probe failed:', r.status, text);
    return { ok: false, status: r.status, detail: text.slice(0, 300) || `HTTP ${r.status}` };
  } catch (err) {
    return { ok: false, status: 0, detail: err?.message || String(err) };
  }
}

module.exports = async function handler(req, res) {
  const token = (process.env.BLOB_READ_WRITE_TOKEN || '').trim();
  const access = getBlobAccess();

  if (req.method === 'GET') {
    if (!token) {
      return res.status(200).json({ configured: false, ok: false, access, status: 503, detail: 'Brak BLOB_READ_WRITE_TOKEN.' });
    }
    const probe = await probeBlobMpu(token, access);
    return res.status(200).json({ configured: true, access, ...probe });
  }
  if (req.method !== 'POST') {
    res.setHeader('Allow', 'GET, POST');
    return res.status(405).json({ error: 'Method Not Allowed' });
  }
  if (!token) {
    return res.status(503).json({
      error: 'Brak zmiennej środowiskowej BLOB_READ_WRITE_TOKEN na Vercel.',
      access,
    });
  }

  try {
    const body = typeof req.body === 'string' ? JSON.parse(req.body || '{}') : (req.body || {});
    const jsonResponse = await handleUpload({
      token,
      body,
      request: req,
      onBeforeGenerateToken: async (pathname, clientPayload) => {
        let meta = {};
        try { meta = clientPayload ? JSON.parse(clientPayload) : {}; } catch {}
        const safePath = meta.book_id && meta.filename ? sanitizePathname(meta.book_id, meta.filename) : pathname;
        console.log('[api/blob-token] generate token:', { pathname: safePath, access });
        return {
          allowedContentTypes: ['application/pdf'],
          maximumSizeInBytes: 250 * 1024 * 1024,
          addRandomSuffix: false,
          allowOverwrite: true,
          validUntil: Date.now() + 15 * 60 * 1000,
        };
      },
      onUploadCompleted: async () => {},
    });
    return res.status(200).json({ ...jsonResponse, access });
  } catch (err) {
    const msg = err?.message || String(err);
    console.error('[api/blob-token] Error:', { access, message: msg });
    return res.status(400).json({ error: msg, access });
  }
};
