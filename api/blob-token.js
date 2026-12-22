const { generateClientTokenFromReadWriteToken } = require('@vercel/blob/client');

function sanitizePathname(bookId, filename) {
  const safeId = String(bookId || '').replace(/[^a-zA-Z0-9_-]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 80) || 'book';
  const base = String(filename || 'book.pdf').replace(/\.pdf$/i, '');
  const safeStem = base.replace(/[^a-zA-Z0-9._-]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 60) || 'book';
  return `books/${safeId}/${safeStem}.pdf`;
}

module.exports = async function handler(req, res) {
  if (req.method !== 'POST') {
    res.setHeader('Allow', 'POST');
    return res.status(405).json({ error: 'Method Not Allowed' });
  }

  const token = (process.env.BLOB_READ_WRITE_TOKEN || '').trim();
  if (!token) {
    return res.status(200).json({
      configured: false,
      cloud_required: true,
      missing_env: ['BLOB_READ_WRITE_TOKEN'],
      detail: 'Brak zmiennej środowiskowej BLOB_READ_WRITE_TOKEN na Vercel.',
    });
  }

  try {
    const body = typeof req.body === 'string' ? JSON.parse(req.body || '{}') : (req.body || {});
    const pathname = sanitizePathname(body.book_id, body.filename);
    const clientToken = await generateClientTokenFromReadWriteToken({
      token,
      pathname,
      allowedContentTypes: ['application/pdf'],
      maximumSizeInBytes: 250 * 1024 * 1024,
      validUntil: Date.now() + 15 * 60 * 1000,
      addRandomSuffix: true,
    });
    return res.status(200).json({
      configured: true,
      cloud_required: true,
      client_token: clientToken,
      pathname,
      upload_url: `https://blob.vercel-storage.com/${pathname}`,
    });
  } catch (err) {
    console.error('[api/blob-token] Error:', err);
    return res.status(500).json({
      configured: false,
      cloud_required: true,
      error: err?.message || String(err),
    });
  }
};
