# Hopeful Generation Academy Master Upgrade Report

**Date:** 2026-09-27  
**Branch:** `arena/01a0e097-hopeful-school`  
**Upgrade method:** Incremental changes to the existing Django/Next.js system, with the existing SQLite data backed up and migration-tested before applying schema changes.

## 1. Outcome

The existing platform now includes the requested owner control plane, centrally enforced module states, Level 1–4 authority controls, a separate public Grades 9–12 admission experience, audited admission/enrollment transitions, annual permanent Student IDs, controlled student-account activation, and printable/replacement-aware digital student cards.

Existing student records were not renamed. All 48 existing `SH-2026-*` IDs remain unchanged and were registered as legacy identity history. They do not consume the new official annual `HGA-NNNN-YY` sequence. The next confirmed 2026 enrollment will therefore begin at `HGA-0001-26`.

## 2. Backup and migration safety

- Verified pre-upgrade backup: `backups/hga-before-master-upgrade-2026-09-27.sqlite3`
- Checksum manifest: `backups/hga-before-master-upgrade-2026-09-27.sha256`
- Source database checksum was confirmed against the manifest before applying the upgrade.
- The full migration chain was first applied to a disposable copy of the backup.
- Pre/post validation preserved:
  - 48 students
  - 1 admission application
  - 18 user accounts
  - 9 audit records
  - all 48 existing Student IDs
- The migrated copy passed `PRAGMA integrity_check`.
- The same migrations were then applied to `backend/db.sqlite3`.
- Final development database state:
  - 48 students
  - 48 immutable legacy ID-history records
  - 21 registered controllable modules
  - official 2026 HGA sequence counter at 0
  - SQLite integrity check: `ok`

## 3. Implemented features

### Phase A — School Owner control plane

- Singleton global system configuration with bilingual maintenance messages.
- Module registry covering student management, admission, teachers, parents, attendance, examinations, assignments, results, timetable, finance, online payments, notifications, reports, Student IDs, documents, academics, communications, library, transport, inventory, and user management.
- Backend states: `ACTIVE`, `INACTIVE`, `LOCKED`, and `MAINTENANCE`.
- Module availability and RBAC permissions are checked independently.
- The School Owner bypasses operational module restrictions for recovery.
- Only the School Owner can apply or remove an owner lock.
- Lower administrators cannot unlock or reconfigure an owner-locked module.
- Global maintenance fails closed for non-owner operational access.
- Parent portal state is independently enforced for parent/guardian accounts.
- Immutable security events are recorded for module state changes, maintenance changes, role-permission changes, and role assignments/removals.
- Owner control center UI includes module states, maintenance, role permissions, administrator assignment, security events, audit activity, and backup-job visibility.

### Phase B — Authority and privileged authentication

- Role authority levels:
  - Level 1: School Owner / Super Administrator
  - Level 2: System Administrator
  - Level 3: principal and department/operational administrators
  - Level 4: teachers, students, parents/guardians, and ordinary users
- Self role assignment and self role removal are rejected.
- System Administrators cannot assign, remove, suspend, or reactivate equal/higher-authority roles.
- Level 1 roles must retain mandatory owner-control permissions.
- Approval and role-assignment permissions were removed from lower roles.
- Production defaults require MFA for authority Levels 1–3 before operational actions.
- Enabling MFA revokes existing sessions and requires reauthentication.

### Phase C — Public online admission

- Separate public routes that do not require or grant internal-dashboard access:
  - `/apply`
  - `/track-application`
  - `/student-activation`
- Mobile-friendly English/Amharic admission UI.
- Configurable admission window, instructions, global limit, required fields, grade options, stream options, per-grade limits, and required documents.
- Default Grades 9–12 options:
  - Grades 9–10: General
  - Grades 11–12: Natural Science or Social Science
- Required-document defaults for student photo, previous academic document, and identity document.
- Secure application reference plus a separately hashed random tracking token.
- Tracking credentials are not stored in local storage or embedded in status URLs.
- Private, validated, versioned document uploads and authenticated staff-only document retrieval.
- Applicant correction and document-replacement flow.
- State history for Draft → Submitted → Under Review → More Information/Correction Required → Approved/Rejected → Enrolled.
- Staff decision notes, actors, timestamps, immutable status events, and audit entries.

### Phase D — Enrollment, permanent IDs, and activation

- Approval does not create an active account.
- Confirmed enrollment is a separate authorized action.
- Enrollment confirmation atomically creates the student, guardian link, active enrollment, permanent ID, immutable ID history, and activation record.
- Permanent ID format: `HGA-NNNN-YY`.
- Numbering year comes from the approved enrollment date, including backdated enrollment.
- Counter resets by calendar year and begins at 0001.
- PostgreSQL uses transactional row locking and database uniqueness.
- SQLite development uses process-level serialization plus database uniqueness and transactions.
- IDs are not based on student counts and cannot be supplied or edited through the student API.
- ID history uses `PROTECT`, uniqueness, and immutable save/delete behavior.
- Legacy IDs remain unchanged and have nullable legacy sequence values, so they do not consume official HGA numbers.
- Student account activation uses an expiring one-time hashed token.
- Reissuing activation invalidates the previous token and is audited.
- Activation is permitted only after enrollment and permanent-ID history exist.
- Activation changes the account to the live-photo-required state; main portal access remains blocked.
- Approved live-photo review promotes both the user and student account to active.

### Phase E — Student cards

- Digital card response now includes permanent Student ID, academic year, grade, section, stream, and school details.
- Printable two-page front/back PDF with the HGA crest and protected photo.
- QR payload contains only a random verification token, not student PII.
- PDF and photo responses use private/no-store controls.
- PDF generation increments print history and records audit activity.
- Lost-card replacement requires a reason, replaces the active card atomically, rotates the QR token, and preserves replacement lineage.
- Immutable card history records issue, print, replacement, and revocation events.

### Phase F — Operational controls

- Global search now works on desktop and mobile, links to usable filtered student/finance views, and independently enforces domain permissions, module state, MFA, and object scope.
- Notifications now load from the authenticated recipient's records, display a real unread count, and support individual and bulk read actions without exposing delivery-provider internals.
- Student export now downloads a UTF-8 CSV of the caller's currently scoped/search-matched records, excludes protected identifiers, respects contact visibility, and neutralizes spreadsheet formulas.

### Phase G — Public-site SEO

- Indexable admission metadata now includes a canonical URL, focused description and keywords, Open Graph and Twitter social-card metadata, and a generated 1200 × 630 social image.
- Dynamic `robots.txt` and `sitemap.xml` publish only the public admission entry point while excluding authenticated, account, API, and sensitive workflow routes.
- School portal layouts and private routes carry `noindex`, `nofollow`, and `noarchive` directives.
- The admission page publishes schema.org `EducationalOrganization`, `WebSite`, and `WebPage` structured data without applicant or student data.
- Production canonical origins and optional Google Search Console verification are deployment-configurable through `NEXT_PUBLIC_SITE_URL` and `GOOGLE_SITE_VERIFICATION`.

## 4. Database changes

### Accounts

- `Role.authority_level`
- Data migration normalizing Level 1–4 authority assignments

### Core

- `SystemConfiguration`
- `SystemModule`
- immutable `SecurityEvent`
- data migration for module registry and owner/admin permissions

### Students and admission

- Expanded `AdmissionApplication` contact, stream, workflow, review, and token fields
- `AdmissionConfiguration`
- `AdmissionGradeOption`
- `AdmissionDocumentRequirement`
- versioned `ApplicationDocument`
- immutable `ApplicationStatusEvent`
- `Enrollment.stream`
- `Student.enrollment_year` and activation state
- annual `StudentIDCounter`
- immutable `StudentIDHistory`
- one-time `StudentAccountActivation`
- legacy-ID preservation and official-sequence release migration

### Identity

- replacement linkage and reason on `DigitalID`
- print counters and last-print timestamp
- immutable `IDCardHistory`

## 5. Main files created

- `backend/apps/core/module_control.py`
- `backend/apps/core/pagination.py`
- `backend/apps/students/admission_services.py`
- `backend/tests/test_master_upgrade.py`
- account/core/identity/student migration files numbered `0003`–`0006` as applicable
- `frontend/components/PublicAdmissionHeader.tsx`
- `frontend/lib/public-api.ts`
- `frontend/app/apply/*`
- `frontend/app/track-application/*`
- `frontend/app/student-activation/*`
- `frontend/app/(portal)/admissions/page.tsx`
- `frontend/app/(portal)/control-center/page.tsx`
- `frontend/app/robots.ts`, `frontend/app/sitemap.ts`, `frontend/app/opengraph-image.tsx`, and public-route metadata layouts
- `docs/SEO_DEPLOYMENT.md`
- this report

## 6. Main files modified

- `.env.example`
- `backend/apps/accounts/{models,permissions,serializers,views}.py`
- `backend/apps/core/{models,serializers,urls,views}.py`
- `backend/apps/communications/{serializers,views}.py`
- `backend/apps/core/management/commands/seed_demo.py`
- `backend/apps/identity/{models,serializers,services,views}.py`
- `backend/apps/students/{models,serializers,views}.py`
- `backend/config/settings.py`
- `backend/requirements.txt`
- backend regression tests
- `frontend/proxy.ts`
- `frontend/components/{Sidebar,Topbar}.tsx`
- `frontend/lib/api.ts`
- portal dashboard, Student, finance, and digital-ID pages
- `frontend/public/locales/{en,am}.json`

## 7. Security considerations

- Public applicants never receive authenticated dashboard sessions.
- Tracking requires both a public reference and a high-entropy secret; only the secret hash is stored.
- Public endpoints are throttled.
- Uploaded files are extension-, MIME-, signature-, and size-validated and stored through private document storage.
- Approval, enrollment, ID generation, activation, and photo approval are separate authorization boundaries.
- Module hiding in the frontend is not treated as security; backend module state and permission checks are authoritative.
- Privileged role changes are authority-checked, audited, and represented in immutable security events.
- Protected photos remain encrypted at rest and are decrypted only inside authorized response/PDF generation paths.
- Digital ID QR codes do not expose names, Student IDs, photos, or academic placement.
- Search and export use the same object-scoped student/finance query boundaries as the underlying APIs; CSV responses are private/no-store and formula-safe.
- Notifications are recipient-scoped, and notification action URLs are accepted by the frontend only as same-site paths.
- Payment balances still change only after the existing signed webhook and provider-reconfirmation workflow; Awash, Telebirr, CBE Birr, and optional Chapa remain credential-gated.
- The demo seed command is blocked outside DEBUG mode and requires an explicit password of at least 14 characters; preview demo accounts must never be copied into production.
- Production still requires HTTPS, secure cookies, HSTS, explicit allowed hosts/origins, a unique Django secret, a Fernet data key, production-grade liveness, SMTP, and real provider credentials.

## 8. Validation results

- Backend tests: **47 passed** after focused owner-lock, MFA, public isolation/workflow, activation invalidation, annual reset, rollback, SQLite concurrency, ID non-reuse, card PDF, replacement-history, production demo-seed guards, scoped search, recipient-only notifications, and read-only CSV export coverage.
- Django system check: passed.
- Django deployment check with production-like HTTPS/security settings: passed with zero issues.
- Migration drift check: no changes detected.
- OpenAPI schema generation and validation: zero errors and zero warnings.
- Fresh SQLite migration: passed.
- Existing-backup migration rehearsal: passed; all record counts and IDs preserved; integrity `ok`.
- Fresh demo seed: passed; generated `HGA-0001-26` through `HGA-0048-26`, counter 48, four grade options, and three required documents.
- Frontend ESLint: passed with zero warnings.
- Frontend TypeScript: passed.
- Frontend production build: passed; 30 static pages generated, plus dynamic `robots.txt` and `sitemap.xml` metadata routes.
- Bandit: passed with no findings.
- `pip-audit`: no known vulnerabilities.
- `npm audit --omit=dev`: zero vulnerabilities.
- `git diff --check`: passed.
- Runtime smoke: API health, public configuration, `/apply`, authenticated search, notification listing/unread count, scoped CSV export, admission metadata/JSON-LD, `robots.txt`, `sitemap.xml`, and private-route `X-Robots-Tag` returned successfully; the persistent database checksum was unchanged across authenticated control tests.

## 9. Remaining deployment tasks and external limitations

- Run the same migrations and concurrency suite against the target PostgreSQL service; no PostgreSQL server is available in this workspace.
- Configure and validate real SMTP delivery.
- Contract and configure a production-grade liveness provider; development camera checks are not represented as certified liveness.
- Complete merchant onboarding and live certification for Awash, Telebirr, CBE Birr, and optional Chapa.
- Perform a production backup restore drill and document recovery time/recovery point objectives.
- Complete real-browser accessibility/device testing; no Chromium, Chrome, or Firefox executable is available in the workspace.
- Configure a production scheduler/worker only if future asynchronous notification, reconciliation, or backup workloads justify it.
