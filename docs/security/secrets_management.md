# Secrets Management

## 1. Inventory

| Secret | Used for | Where it lives | Rotation impact |
| --- | --- | --- | --- |
| `SECRET_KEY` | Flask request/session signing (no server-side sessions yet) | `.env` / deployment environment | Restart required; future sessions/CSRF tokens invalidated |
| CI repository secrets (future) | Deployment credentials | GitHub repository settings | Re-issue at the provider, then update GitHub |
| Database credentials (future) | External DB | Secret store / environment | Requires coordinated app + DB change |

The current app stores no user passwords and no third-party API tokens. That
changes in M3; revisit this document before M3 ships.

**Never** commit a real secret. `.env` is git-ignored; `.env.example` documents
names and safe placeholders only. Secret scanning in
`scripts/security_scan.py` enforces this for tracked files.

## 2. Requirements

- Production/staging `SECRET_KEY` must be at least 32 characters, random, and
  not a known placeholder. Startup refuses to run otherwise
  (`backend/core/config_validation.py`).
- Generate with:

  ```bash
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```

- Store secrets in the deployment platform's secret mechanism, not in
  `docker-compose.yml`, the Dockerfile, or source control.
- Do not log secrets. Do not print them in error messages or CI output.
- Give each environment (dev/staging/prod) a distinct secret.

## 3. Planned rotation

Perform at least every 180 days, and immediately when someone with access
leaves the project.

1. Generate a new value.
2. Record the change (date, environment, operator) in the team change log.
3. Update the secret in the environment/secret store.
4. Restart the backend so the new value is loaded.
5. Verify `/health`, `/ready`, `/api/v1/system/status` and a real upload/job.
6. Once authentication exists (M3), invalidate all sessions/CSRF tokens so the
   old key cannot validate them.
7. Revoke the old value after the rollback window (suggested 24 hours).

Rollback: restore the previous value from the secret store and restart. Never
keep the old value in a file in the repository.

## 4. Emergency revocation

If a secret may have leaked (committed, pasted in chat, exposed in logs):

1. Treat it as compromised; do not wait to confirm exploitation.
2. Rotate immediately using the planned procedure.
3. Revoke the old value at the provider (CI token, cloud key, database user).
4. Search the repository history and logs for the value:
   `git log -S '<old-prefix>' --all` (do not paste the full secret).
5. Review access logs for use of the old credential.
6. Open an incident using `docs/security/incident_response.md`.
7. If it reached a public remote, assume public disclosure and force-push/history
   rewrite only with owner approval; rotate regardless.

## 5. Access review

Quarterly, the maintainer of record reviews:

- who can read the production `.env` / secret store;
- who has repository admin/write access and CI secret access;
- active tokens and deploy keys;
- whether any secret is duplicated across environments.

Remove stale access immediately; record the review date.

## 6. Known limitations

- No external secret manager (Vault/Key Vault) is integrated; secrets are
  environment variables. This is **optional** in the checklist and acceptable
  for a single-host deployment.
- Rotation is manual. There is no automatic rotation or short-lived credential
  issuance yet.
- `SECRET_KEY` currently has limited blast radius because there are no sessions
  or auth cookies. Do not rely on that after M3.
