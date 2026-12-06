# Secure Development Standard

This standard applies to every change in this repository. It is enforced by
review and, where possible, by automated tests.

## 1. Secure defaults

- Production-like profiles (`production`, `staging`) **refuse to start** when
  configuration is unsafe. Enforcement lives in
  `backend/core/config_validation.py` and runs inside `create_app()`.
- Rejected in production-like profiles:
  - empty, short (< 32 chars) or known-placeholder `SECRET_KEY`;
  - `RATE_LIMIT_PER_MINUTE=0`;
  - `DEBUG=true` or `TESTING=true`;
  - non-positive or oversized `MAX_CONTENT_LENGTH`;
  - upload extensions other than `csv`.
- Rejected in **every** profile:
  - wildcard `CORS_ORIGINS=*`;
  - negative rate limits;
  - invalid `ALLOWED_EXTENSIONS`.
- Development/testing log the same findings as warnings so they are visible
  without blocking local work.

Generate a secret with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## 2. Secrets

- Never commit `.env`, credentials, tokens or private keys. `.env` is ignored;
  `.env.example` documents names only.
- Secrets come from the environment (or a secret manager when one is adopted).
- Do not log secrets, request bodies containing secrets, or full connection
  strings.
- Rotate the secret key and any credential immediately if exposure is suspected
  (procedure: `docs/security/incident_response.md`, added in M2.5).
- Startup validation only checks strength/presence; it is not a secret manager.

## 3. Input handling

- Validate on the server; client validation is convenience only.
- Allow-list expected values where possible (extensions, enums, methods).
- Never build SQL with string interpolation. Use the helpers in
  `backend/core/database.py`, which bind parameters.
- Never build a shell command from user input. Hadoop commands are argument
  arrays in `backend/integrations/hadoop/`.
- Bound resource use: upload size, preview limits, history limits, analysis
  sampling.
- Treat filenames as untrusted display data; storage names are generated.
- Uploads are content-checked, not just extension-checked
  (`backend/core/upload_validation.py`). Rejected before storage:
  - empty files and NUL bytes (binary);
  - HTML/XML/PDF/ZIP/gzip/ELF/JPEG/PNG signatures masquerading as CSV;
  - samples where more than 1% of bytes are binary control characters;
  - filenames that are empty, contain control characters, or exceed 255 chars.
  Path components are stripped from filenames before display/storage.

## 4. Output handling

- Return the standard JSON envelope; never return stack traces, SQL, or server
  filesystem paths to clients.
- Serializers strip `raw_path`, `stored_filename`, `output_path`,
  `quarantine_path` and report `path`.
- React escapes output by default. Jinja templates must be audited for `|safe`
  before new use; prefer explicit escaping.
- Set security headers and `Cache-Control: no-store` on API responses.
- **Spreadsheet formula injection:** any CSV a human may open in Excel/Sheets
  is neutralised with a leading `'` when a cell starts with `=`, `+`, `-`, `@`,
  tab or CR (`backend/core/csv_safety.py`). This applies to report and lineage
  exports at generation time, and to cleaned/job downloads at stream time.
  Stored data products keep their exact values so server-side analysis is not
  altered.
- **CSP:** `script-src 'self'` (no external script hosts), `object-src 'none'`,
  `default-src 'self'`, `frame-ancestors 'self'`. The legacy Jinja screens still
  require `'unsafe-inline'`; removing it is tracked as frontend debt. New
  templates must not add inline handlers or external scripts.
- **Request IDs:** client-supplied `X-Request-Id` values are accepted only if
  they match `[A-Za-z0-9._:-]{1,128}`; otherwise a fresh UUID is generated.
  Arbitrary header bytes are never reflected.

## 5. Authentication and authorization

Authentication uses Supabase Auth (ADR-0007). Every `/api/v1/*` route requires
a bearer access token; the backend verifies the signature against the project
JWKS and checks issuer, audience and expiry. Authorisation is a server-side
allow-list of Supabase user IDs, with `admin` derived only from
`AUTH_ADMIN_USER_IDS`. Token claims such as `role` and `user_metadata` are never
trusted.

Rules for contributors:

- never trust client-supplied identity, roles or tenant IDs;
- never add an `/api/*` route that bypasses the global guard;
- never log access tokens or refresh tokens;
- never put the Supabase `service_role` key in the frontend or templates;
- keep the testing bypass out of production and staging;
- until dataset ownership exists, every allow-listed user can read every
  dataset, so keep the allow-list small and trusted.

See [Authentication](authentication.md) for configuration and troubleshooting.

## 6. Dependency and supply chain

- Prefer maintained, pinned dependencies. Ranges must be reviewed at upgrade
  time.
- Run `pip check` and the test suite before merging.
- Security scanning (SAST, SCA, secret scanning) runs in CI (M2.3/M5).
- Do not add a dependency for something the standard library or an existing
  dependency already does.
- Review GitHub Actions changes like code; pin major versions and avoid
  `pull_request_target` with untrusted checkout.

## 7. Error handling and logging

- Fail closed on security decisions.
- Return generic errors to clients; log detail server-side with a correlation
  ID.
- Never swallow an exception that indicates a security control failed.
- Do not log dataset row contents by default.

## 8. Testing requirements

Every security control needs a test that proves it rejects what it should
reject, not only that the happy path works:

- configuration validation (`tests/security/test_config_validation.py`);
- upload content sniffing and filename sanitisation
  (`tests/security/test_upload_content.py`);
- spreadsheet formula neutralisation in reports, lineage and downloads
  (`tests/security/test_csv_injection.py`);
- headers, CSP, request-ID validation, upload rejection and path stripping
  (`tests/security/test_security.py`);
- SQL injection and IDOR-style access (`tests/security/test_security.py`);
- architecture constraints (`tests/architecture/`);
- future: authn/authz, CSRF, dependency and secret scans.

## 9. Review checklist

- [ ] No secret, credential or real dataset committed.
- [ ] Inputs validated and bounded on the server.
- [ ] SQL parameterised; no shell interpolation.
- [ ] Errors do not leak internals or paths.
- [ ] New route documented in `docs/api/openapi.yaml`.
- [ ] New dependency justified and checked for known issues.
- [ ] Security-relevant behaviour has a rejection test.
- [ ] Threat model updated if a trust boundary changed.
