# Security remediation and validation report

**Review date:** 2026-09-27

**Scope:** Django API, Next.js browser/server boundary, PostgreSQL-ready data model, identity/media handling, payment evidence, RBAC, deployment configuration, and dependencies.

## Remediation completed

- Persisted failed-login counters outside the rejected authentication transaction and retained row locking so concurrent guesses cannot lose increments.
- Hardened session rotation/revocation, Google OIDC state/nonce/PKCE handling, password reset and email verification, optional TOTP/recovery codes, throttles, trusted-proxy handling, and production secret/origin checks.
- Enforced object-scoped querysets for students, guardians, enrollments, teachers, academics, attendance, counseling, documents, invoices, payments, receipts, and identity photos.
- Reduced serializer exposure: protected national identifiers, legacy student/staff photo URLs, payment provider payloads, staff personal data, transport driver licence data, calculated finance fields, and server-controlled account links are not returned or writable where inappropriate.
- Minimized audit snapshots to operational state only. Dashboard activity uses a separate summary serializer and does not include before/after evidence, IP addresses, user agents, resource IDs, or request IDs.
- Moved student documents to a separate private storage backend with no public URL. Downloads require authentication, `documents.view`, object scope, a clean malware-scan state, and return `private, no-store` with attachment disposition.
- Validated document and assignment uploads by size, extension, magic bytes, and DOCX container structure. School logos are bounded and decoded as PNG, JPEG, or WebP.
- Enforced attendance enrollment/class consistency, a 200-record bulk limit, protected recorder/provenance fields, and server-controlled manual source.
- Added transactional assignment grading and library loan/return lifecycles with row locks and publication/deadline/ownership checks.
- Protected invoice totals and payment status/evidence fields. Invoice issuance calculates line totals server-side. Manual identifiers are server-generated.
- Digital providers remain fail-closed. A digital balance credit requires a valid signed webhook, provider API reconfirmation, exact merchant reference/amount/currency matching, immutable evidence, row locks, and idempotent atomic receipt/balance updates.
- Bounded payment webhook bodies at 64 KiB and applied dedicated throttling.
- Replaced unfinished portal placeholders with role-scoped, bilingual, paginated operational views and a live reports workspace. The finance page now issues calculated invoices rather than exposing a nonfunctional button.
- Corrected production-origin parsing so a standard origin whose URL pathname is `/` is accepted while paths, credentials, queries, and fragments are rejected.

## Validation results

The following commands passed after remediation:

- Backend test suite: **32 tests passed**.
- Django system check and migration drift check: **passed; no model drift**.
- OpenAPI generation and validation: **passed with no warnings or errors**.
- Django deployment check with HTTPS, HSTS, explicit hosts/origins, and production-grade secret settings: **passed with no issues**.
- Frontend ESLint with zero warnings allowed: **passed**.
- TypeScript typecheck: **passed**.
- Next.js optimized production build: **passed**.
- Bandit static security analysis: **no findings**.
- `pip-audit`: **no known vulnerabilities**.
- `npm audit`: **0 vulnerabilities**.
- Runtime smoke check: health endpoint, login page, authenticated login, and dashboard API all responded successfully.

## Deliberate fail-closed external boundaries

The repository is ready for credentialed acceptance, but the following cannot truthfully be certified from source code alone:

1. Telebirr, CBE Birr, Awash, and optional Chapa remain disabled until the Academy supplies genuine merchant credentials and current signed provider contracts. No provider is represented as live.
2. Production liveness remains disabled until a certified vendor, data-processing terms, and production evidence are configured. Browser camera checks are not described as certified liveness.
3. Google OIDC and SMTP require real tenant/domain credentials and end-to-end acceptance.
4. PostgreSQL runtime, private object storage, restore rehearsal, mobile/browser camera behavior, accessibility, load testing, and penetration testing require the target infrastructure. The sandbox did not provide Docker or a browser executable.

These boundaries are documented in `DEPLOYMENT.md`, `PAYMENT_PROVIDERS.md`, and `SECURITY.md`. They must remain fail-closed until the corresponding production acceptance evidence exists.
