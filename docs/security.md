# Local backend security and privacy

## Request boundary

The local startup command binds to `127.0.0.1` and disables proxy headers and access logging. The application verifies the peer address and request Host are loopback. It accepts same-origin browser requests and optionally configured, exact HTTP(S) loopback origins. Cross-origin access is disabled by default. An approved development origin can read and clear history, so allow only origins you control.

Set `PHISHLENS_EXTENSION_ORIGIN` to the exact installed Chrome extension origin to allow requests bearing that origin only on `POST /analyze/url` and its CORS preflight. Leave it unset if you use the web dashboard only. See the [extension?s permission and data boundary](extension.md#data-and-permission-boundary).

The API is a single-user local service. Any local process can access it. Keep it on loopback. Public exposure requires authentication, authorization, and secure deployment. A public reverse proxy would remove the intended local boundary.

URL analysis only parses and scores the submitted text using the offline feature extractor and JSON model. It performs no DNS lookup, URL fetch, or browser navigation. The server accepts uncompressed JSON, checks declared and actual body size, and times out body reads. The default 60-request limit is shared per process over a 60-second window. Health checks and CORS preflights are exempt. The limit resets on restart and is shared by clients of that process.

Application errors return fixed messages. Request bodies, submitted URL strings, and filesystem error details are excluded from application logs and errors. Scan and history responses specify `Cache-Control: no-store`. Local API clients receive explanation text for their own analysis request and can choose whether to retain it.

Email analysis processes the submitted subject and body as text. It drops script and style contents and represents URLs and email addresses in the text with generic markers. It does not fetch remote content or load attachments. Email requests create no history rows or content logs. Sender values are validated and excluded from scoring.

## Scan storage and key management

On first startup the application runs Alembic migrations against `data/backend/scan_history.sqlite3` and creates a separate `data/backend/url-hmac.key` if it is absent. Both files are under the ignored `data/` directory. The key is 32 random bytes stored as a private local file. Keep the database and key in a directory restricted to the account running PhishLens. On Windows, file access inherits the directory ACL.

The stored `url_id` is an HMAC-SHA256 of the canonical URL. The database also stores a scan UUID, score, risk category, model version, and UTC timestamp. Raw URL text, query or credential values, and feature or explanation text are absent from the schema. Equal canonical URLs scanned under the same key share an identifier, which permits correlation by someone with database access. Possession of the key permits candidate URL matching. Treat the key and scan metadata as private.

History is kept until cleared. `DELETE /history` deletes all active records in a transaction. SQLite secure deletion is enabled on application connections. Filesystem copies, backups, and operating-system snapshots follow their own retention rules. For key rotation, clear history and stop the API, then replace the key with a new private 32-byte file or remove it so startup generates a new key. Identifiers before and after rotation differ.

Use the signed feature contributions as evidence about the model's behavior. The model sees only URL syntax and has measured calibration within PhiUSIIL. See the [model card](model-card.md) for the measured operating points.
