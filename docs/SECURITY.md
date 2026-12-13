# Security operations guide

## Before production

1. Generate independent `DJANGO_SECRET_KEY`, `SENSITIVE_DATA_KEY` (`Fernet.generate_key()`), database, SMTP, SMS, Google, Telebirr, CBE Birr, Awash, optional Chapa, liveness, and storage credentials in a managed secret store.
2. Set `DEBUG=false`, exact host/origin allowlists, HSTS, TLS 1.2+, and secure cookies. Keep all provider secrets server-side.
3. Use PostgreSQL least-privilege roles. Deny application-role UPDATE/DELETE on `core_auditlog`; use separate migration and backup roles.
4. Put protected photos/documents in encrypted private object storage. Return short-lived signed URLs only after object-level authorization, and scan eligible documents for malware.
5. Configure production SMTP/SMS, workers, retry/dead-letter monitoring, and account recovery procedures.
6. Certify Google, each enabled payment provider, and the liveness adapter. Validate signatures/claims, timestamps, nonce/state, replay controls, and provider reconfirmation. Never trust browser success state, a screenshot, or camera capture as payment/liveness evidence.
7. Complete dependency/secret/SAST/DAST scans, accessibility review, penetration testing, threat models, load tests, and a backup restore exercise.

## Implemented controls

- Argon2-first password hashing, Django password validation, generic recovery responses, and one-time expiring verification tokens.
- Rate-limited authentication and temporary lockout after five failed sign-ins; success/failure history includes IP and user agent.
- Google OIDC authorization code flow with server-side state, nonce, PKCE, issuer/audience/signature/expiry checks, and verified-email requirement.
- Short access JWTs, rotated/blacklisted refresh tokens, and server-tracked sessions. Logout, logout-all, password reset, suspension, and rejection immediately revoke bound access.
- HttpOnly/SameSite BFF cookies and same-origin rejection for state-changing requests; no localStorage authentication.
- Optional TOTP for activated teachers/administrators with encrypted secrets and recovery-code hashes.
- Protected/self-requestable role separation, administrator-only role assignment, granular permission codes, object-scoped querysets, and a mandatory activation state gate.
- Application-layer encryption for sensitive values, bounded uploads, strict response headers, and exact CORS/CSRF configuration.
- Structured errors with request IDs and no production stack traces.
- Immutable application audit records and idempotency boundaries for attendance/financial operations.

## Phase 3 identity/photo requirements

- Protected account photos must come from live in-app capture; gallery/file upload is forbidden.
- A minor's verified guardian must consent before capture.
- Capture quality checks are not liveness. Only a configured production provider may return liveness evidence.
- Raw provider payloads, consent, capture, review, expiry, and revocation events must be auditable and access-restricted.
- Gate QR verification must be online/short-lived and return invalid for suspended, revoked, unapproved, or expired identities.

## Payment requirements

Digital payment success requires a signature-verified webhook followed by server-to-server transaction reconfirmation. Provider references and idempotency keys are unique. Confirmed payment allocation, balance update, receipt, audit event, and notification outbox record must commit atomically. Duplicate/replayed evidence must not create credit.

## Incident response

Revoke affected sessions, disable the account/provider, preserve audit/proxy/provider logs, rotate exposed secrets, assess record access, notify leadership/data owners, and follow applicable Ethiopian legal and contractual requirements. Never alter original audit evidence. Record a timeline, impact, decisions, and remediation owner.

## Data minimization and retention

Collect only data required for an approved school purpose. Restrict photo/identity, medical, counseling, discipline, payroll, and payment records independently. Define retention and recapture rules by data class; purge or anonymize through approved audited jobs. Backups inherit the same encryption, retention, and access policy.
