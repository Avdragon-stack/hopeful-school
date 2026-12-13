# Hopeful Generation Academy delivery roadmap

The detailed approved architecture, workflows, schema, role matrix, screens, wireframes, and acceptance criteria are in [`HGA_PHASE_1_PLAN.md`](HGA_PHASE_1_PLAN.md).

1. **Plan and design — approved**
   - System architecture, role matrix, data model, account/payment/identity workflows, screen inventory, wireframes, and security boundaries.
   - Decisions: Telebirr/CBE Birr/Awash primary (Chapa optional), English and Amharic, supplied Academy crest with configurable blue/gold branding.

2. **Authentication, roles, and approval — implemented**
   - Email and Google registration, verification/reset, secure tracked sessions, lockout/history, logout-all, optional TOTP, onboarding, role requests, administrator review, suspension/reactivation, and activation gates.
   - Responsive bilingual login/signup/onboarding/approval interfaces and automated backend/build validation.
   - Remaining provider validation: live Google credentials and production SMTP delivery.

3. **Live capture, liveness, review, IDs, and gate QR — application workflow implemented; provider acceptance pending**
   - In-app camera capture with no gallery upload, one-time sessions, image validation, encryption, access logging, and administrator review.
   - Verified guardian relationship and immutable versioned consent before capturing minors.
   - Fail-closed liveness-provider interface. The development adapter is explicitly non-biometric and production approval rejects it when production evidence is required.
   - Approved-photo activation gate, expiry/recapture model, printable digital IDs, private QR generation, authenticated/rate-limited online gate verification, and invalid results for inactive/revoked/expired identities.
   - Remaining: select/integrate/certify a production liveness vendor, move encrypted blobs to production private object storage, and complete real Android/iPhone/desktop camera and accessibility acceptance.

4. **Fees and digital payments — secure connector boundary implemented; full fee lifecycle pending**
   - Implemented baseline: fee structures, fixed-precision invoices/balances, scoped payments, authorized cash confirmation, receipts, and audit boundaries.
   - Implemented connectors: Telebirr, CBE Birr, Awash, and optional Chapa initiation adapters, signature-verified webhooks, provider API reconfirmation, replay/idempotency controls, immutable encrypted evidence, and atomic balance/receipt/notification updates. Browser claims and screenshots never mark a payment successful.
   - Remaining: provider-specific merchant sandbox certification and credentials; complete discounts/scholarships, installment schedules, penalties, combined-child checkout, allocation/ledger, refund approval/provider execution, reconciliation, reminders, and operational reports.

5. **Realtime communications**
   - Transactional outbox/workers, in-app administrator alerts, email/SMS adapters, templates, retries/dead letters, payment reminders, and delivery history.

6. **Dashboards, reports, and exports**
   - Role-scoped operational dashboards, aging/collection reports, reconciliation, student statements, saved filters, and asynchronous PDF/XLSX exports.

7. **Production hardening and deployment**
   - PostgreSQL and object-storage validation, performance/load tests, dependency/SAST/DAST and penetration testing, accessibility audit, provider certification, monitoring/alerts, backup restore rehearsal, incident/runbook completion, and acceptance testing.

A phase is not accepted until migrations, permission/object-scope tests, API tests, UI error states, audit behavior, accessibility checks, and operational documentation pass. External services remain fail-closed adapters; no integration reports success until authoritative evidence is verified.
