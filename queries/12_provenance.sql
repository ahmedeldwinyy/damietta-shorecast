SELECT key, name, kind, resolution, status, bytes, substr(sha256, 1, 16) AS sha256_prefix
FROM sources ORDER BY key;
