# Incident Response

## 1. Severity

| Severity | Examples | Response target |
| --- | --- | --- |
| SEV1 | Confirmed data breach, leaked production secret, remote code execution | Contain within 1 hour |
| SEV2 | Unauthenticated destructive access, known exploited dependency, data corruption | Contain within 4 hours |
| SEV3 | Limited exposure, failed control, suspicious upload | Triage within 1 business day |
| SEV4 | Low-risk finding, policy deviation | Next maintenance window |

The API requires a Supabase access token and an allow-listed account. An
unexpected anonymous `200` from `/api/v1/*`, a `403` for a known user, or an
authentication bypass in the environment is at least SEV2.

## 2. Roles

| Role | Responsibility |
| --- | --- |
| Incident lead | Coordinates, decides containment, owns communications |
| Operator | Applies changes, rotates secrets, restores service |
| Scribe | Keeps a timestamped log of actions and evidence |
| Maintainer of record | Approves disclosure and postmortem |

One person may hold multiple roles on a small team, but the incident lead must
not be the only person reviewing their own actions.

## 3. Lifecycle

1. **Detect** — alert, user report, scan finding, or anomalous behaviour.
2. **Triage** — assign severity, open an incident log, preserve evidence.
3. **Contain** — stop the harm without destroying evidence.
4. **Eradicate** — remove the cause (patch, rotate, delete malicious data).
5. **Recover** — restore service, verify health and data integrity.
6. **Postmortem** — blameless review within 5 business days for SEV1/SEV2.

## 4. Evidence preservation

Before deleting anything:

- copy relevant logs (`logs/`, reverse-proxy logs) to a separate location;
- record the affected dataset/job/report IDs;
- keep the uploaded file if it is malicious (move to quarantine, do not run it);
- note timestamps in UTC and the request IDs from `X-Request-Id`;
- do not modify the database directly unless containment requires it.

## 5. Playbooks

### 5.1 Leaked secret

1. Rotate and revoke per `docs/security/secrets_management.md` §4.
2. Revoke CI tokens, deploy keys, and any credential stored near the secret.
3. Search logs for use of the old value.
4. If Supabase signing keys or the anon key are involved, rotate them in the
   Supabase project and remove the affected user IDs from the allow-list.
5. Record scope and notify affected parties.

### 5.2 Vulnerable dependency

1. Confirm the advisory applies to the resolved version.
2. Upgrade or patch; if impossible, disable the affected feature and document a
   compensating control with an expiry date.
3. Re-run `python scripts/security_scan.py` and the test suite.
4. Publish a patched release; mention the advisory without exploit details until
   users can upgrade.

### 5.3 Malicious upload

1. Do not open the file. Move it out of the processing path.
2. Identify the dataset/job/report records and quarantine or delete them.
3. Check whether the file was processed, downloaded, or exported.
4. If the parser or processing engine crashed or executed content, treat as
   SEV1 and isolate the host.
5. Add a regression test for the payload.

### 5.4 Unauthorised access / data exposure

1. Restrict network access to the service (firewall / stop the listener).
2. Preserve logs and request IDs.
3. Determine which datasets were read or changed.
4. Rotate secrets if credentials may be involved.
5. Revoke the affected Supabase sessions, rotate signing keys if necessary, and
   review the allow-list before restoring access.

### 5.5 Container/host compromise

1. Stop the container; do not redeploy the same image.
2. Preserve the image and logs for analysis.
3. Rebuild from a clean base, rotate all secrets, and restore data from a
   verified backup.
4. Scan the new image with Trivy before redeploying.

## 6. Communication and disclosure

- Internal updates at a fixed cadence (for example every 2 hours for SEV1).
- External disclosure follows `SECURITY.md` coordinated-disclosure policy.
- Do not publish exploit steps while users are still exposed.
- Credit reporters unless they ask to remain anonymous.

## 7. Postmortem template

```markdown
# Incident <id> — <short title>
- Severity:
- Detected at / resolved at (UTC):
- Impact (data, users, duration):
- Trigger:
- Detection gap:
- Timeline (UTC):
- Root cause:
- What worked:
- What did not:
- Corrective actions (owner, due date):
- Tests/monitoring added:
```

## 8. Access reviews

Quarterly, confirm:

- [ ] repository and CI access still matches the team;
- [ ] production `.env`/secret-store readers are current;
- [ ] no shared accounts;
- [ ] old deploy keys and tokens are revoked;
- [ ] incident actions from the last review are closed.

## 9. Known gaps

- No 24/7 on-call rotation or automated paging yet (M6 observability).
- No durable actor audit log (M6); attribution is manual and log-based.
- The service is single-host; there is no automatic failover (M7/M9).
