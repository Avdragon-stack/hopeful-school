# Hopeful Generation Academy
## Phase 1 — System plan, RBAC, schema, screen inventory and wireframes

**Status:** Approved 2026-09-27
**Current decisions:** Phase 2 authorized; Telebirr, CBE Birr and Awash are primary payment targets (Chapa optional); English + Amharic; official Academy crest supplied and installed with configurable branding.
**Prepared:** 2026-09-27

---

## 1. Executive plan

Hopeful Generation Academy will be a mobile-first, API-first school identity, security and fee-management platform. The existing Next.js/Django foundation in this repository will be retained where it is sound, then rebranded and extended rather than replaced wholesale.

The three highest-risk workflows are designed to **fail closed**:

1. A user cannot enter the main portal until email/account, required guardian consent, live photo/liveness, photo review and administrator approval are complete.
2. A digital payment cannot become `successful` from the browser or an uploaded screenshot. The server must validate a signed webhook and reconfirm the transaction with the provider API.
3. A student photo is never public. Access requires authorization and produces a short-lived signed URL; teacher access is restricted to assigned classes.

### Success outcomes

- Google and email/password users converge on one onboarding and approval state machine.
- Every activated person has an approved, current live-capture photo and auditable review history.
- Every digital ID QR resolves to an authenticated gate-verification result, not to public personal data.
- Provider-confirmed payments update balances exactly once, issue a receipt and notify administrators within seconds.
- Parents see and pay only for linked children; teachers see only assigned classes; security staff see only the minimum gate-verification view.

---

## 2. Proposed architecture

```mermaid
flowchart LR
  Browser[Next.js responsive PWA] -->|HTTPS, HttpOnly session cookies| BFF[Next.js BFF]
  BFF -->|JWT service request| API[Django REST API]
  API --> DB[(PostgreSQL)]
  API --> Redis[(Redis)]
  API --> Store[(Private encrypted object storage)]
  API --> Queue[Celery workers]
  API --> Realtime[Django Channels / WebSocket]
  Browser -->|camera frames/video only| Capture[Capture session API]
  Capture --> Live[Liveness provider adapter]
  API --> Pay[Payment provider adapter]
  Pay -->|signed webhook| Webhook[Webhook ingress]
  Queue --> Mail[Email provider]
  Queue --> SMS[SMS provider]
  Queue --> PDF[Receipt and ID PDF renderer]
  API --> Audit[(Append-only audit events)]
```

### Technology decisions

| Layer | Decision | Reason |
|---|---|---|
| Web | Next.js, React, TypeScript, Tailwind | Existing foundation; responsive PWA and server-side BFF |
| API | Django + Django REST Framework | Mature auth/admin/ORM and transaction handling |
| Primary data | PostgreSQL | Relational constraints, transactions, JSON webhook evidence |
| Realtime | Django Channels + Redis | Live admin notification bell/toasts; reconnectable event stream |
| Jobs | Celery + Redis | Email, SMS, PDFs, reminders, cleanup and retries |
| Private media | S3-compatible object storage + KMS/SSE | Encryption, lifecycle, private signed access |
| Authentication | Google OpenID Connect + email/password | One internal user identity regardless of sign-in method |
| API sessions | Short access JWT + rotating refresh token in HttpOnly cookies | Browser tokens remain inaccessible to JavaScript |
| Liveness | Vendor-neutral `LivenessProvider` interface | A certified provider can replace a sandbox adapter without rewriting onboarding |
| Payments | Provider-neutral `PaymentProvider` interface | Supports chosen Ethiopian bank/gateway with verified webhook flow |
| PDF | Server-side HTML-to-PDF service | Deterministic ID cards and receipts |
| Observability | Structured logs, metrics, traces and error monitoring | Production incident response and payment auditability |

### Important liveness limitation

`getUserMedia()` proves that a camera supplied frames; it does **not** by itself prove that a live person is present. Blink/head-turn checks implemented only in browser JavaScript can be bypassed by sophisticated replay. Production acceptance therefore requires either:

- a certified liveness/face-presence provider with server-verifiable results, or
- an independently security-tested server-side challenge/video pipeline.

The app will not label a photo “liveness verified” merely because one still image was captured.

---

## 3. Core workflow state machines

### 3.1 Account activation

```mermaid
stateDiagram-v2
  [*] --> Registered
  Registered --> EmailVerified: email link or verified Google OIDC
  EmailVerified --> ProfileComplete
  ProfileComplete --> ConsentRequired: user is a minor
  ProfileComplete --> CaptureRequired: adult
  ConsentRequired --> CaptureRequired: guardian consent recorded
  CaptureRequired --> LivenessReview: live capture submitted
  LivenessReview --> PhotoReview: liveness passed
  LivenessReview --> RetakeRequired: failed/inconclusive
  PhotoReview --> PhotoApproved: admin approves
  PhotoReview --> RetakeRequired: reject/request retake
  PhotoApproved --> AdminApproval
  AdminApproval --> Active: role and account approved
  Active --> Suspended: admin action
  Suspended --> Active: admin reactivation
  Active --> RecaptureRequired: policy/admin request
  RecaptureRequired --> Active: new photo approved
```

**Portal gate:** only `Active` users with an unexpired approved photo may access role dashboards. Onboarding, privacy, help and sign-out remain available while pending.

**Role requests are requests only.** The requester cannot write a `UserRole`; only authorized administrators can approve/assign a role.

### 3.2 Live photo capture

1. Server creates a short-lived one-time `CaptureSession` and randomized challenge.
2. Browser requests camera access with `navigator.mediaDevices.getUserMedia`; there is no gallery/file picker.
3. On-device guidance checks frame quality, one face, pose, lighting and obstruction.
4. User performs randomized liveness prompts (for example blink, turn left, turn right) while frames/video are captured.
5. Capture is uploaded directly to private quarantine storage using the session token.
6. Server verifies session freshness, challenge completion, liveness result and media metadata.
7. The best frame is encrypted and moved to private approved/review storage; raw liveness video follows a short retention policy.
8. Administrator approves, rejects or requests retake with a required reason.
9. User is notified; approval may issue/renew a digital ID card.

The backend will not expose a general “upload profile photo” endpoint for protected roles.

### 3.3 Digital payment

```mermaid
sequenceDiagram
  participant P as Parent/Student
  participant A as HGA API
  participant G as Bank/Gateway
  participant D as PostgreSQL
  participant Q as Outbox/Workers
  participant Admin as Admin portal

  P->>A: Create payment intent (idempotency key)
  A->>D: Create pending Payment + Attempt
  A->>G: Initiate payment server-to-server
  G-->>P: Hosted checkout/authorized payment UI
  G->>A: Signed webhook
  A->>A: Validate signature, timestamp and replay key
  A->>G: Re-query transaction status
  G-->>A: Canonical confirmed status
  A->>D: Atomic lock, apply payment once, update invoice/ledger
  A->>D: Create receipt + audit + notification outbox
  A-->>G: 2xx acknowledgement
  Q->>Admin: WebSocket notification/toast
  Q->>Q: Email/SMS + PDF receipt with retry
```

**Duplicate defense:** unique provider event ID, unique provider transaction reference, unique idempotency key, row lock, legal state-transition validation and an immutable transaction/event record.

**Manual payments:** cash/deposit records are clearly marked `manual`, include collector and proof metadata, require finance permission, and never masquerade as provider-confirmed payments.

---

## 4. Roles and permissions matrix

Legend: **F** full/manage, **A** assigned/linked/self scope, **V** minimum verification view, **—** denied.

| Capability | Super Admin | Admin | Teacher | Student | Parent/Guardian | Security Staff |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| School/security settings and integrations | F | Configurable; no secret export | — | — | — | — |
| Create/approve/suspend/delete users | F | F | — | — | — | — |
| Assign/change roles | F | F, except protected Super Admin policy | — | — | — | — |
| Request a role for own account | — | — | Request only | Request only | Request only | Request only |
| View all profiles | F | F | — | Self | Linked children + self | — |
| View student photo/ID details | F | F | A: assigned classes | Self | Linked children | V: scan result only |
| Capture own live photo | Self | Self | Self | Self after consent | Self | Self |
| Approve/reject/request photo retake | F | F | — | — | — | — |
| Record/revoke guardian consent | Override/audit | Override/audit | — | — | A: linked child | — |
| Issue/revoke digital ID | F | F | — | View self | View linked child | V: verify only |
| Scan QR at gate | F | F | Optional | — | — | F |
| View assigned classes/student roster | F | F | A | Self only | Linked children | — |
| Configure fee types/structures/plans | F | F | — | — | — | — |
| View invoices and balances | F | F | — | Self | Linked children | — |
| Initiate digital payment | Optional | Optional | — | Self | Linked/combined | — |
| Record manual cash/deposit | F | Finance-authorized Admin | — | — | — | — |
| Refund/void payment | F | Permission + approval policy | — | — | — | — |
| View payment reports/export | F | F | — | Self history | Linked history | — |
| View audit logs | F | F, redacted secrets | — | Own login history | Own login history | Own login history |
| Delete/export data request | F + dual confirmation | Initiate/fulfil by policy | Own request | Own request | Linked child request | Own request |

### Permission codes

- `accounts.approve`, `accounts.suspend`, `accounts.delete`, `roles.assign`
- `profiles.view_all`, `profiles.view_self`, `profiles.view_linked`, `profiles.view_assigned`
- `photos.capture_self`, `photos.review`, `photos.retake_require`, `photos.view_assigned`
- `consents.record_linked`, `consents.override`
- `idcards.issue`, `idcards.revoke`, `idcards.view_self`, `idcards.verify_gate`
- `fees.configure`, `invoices.view_all`, `invoices.view_linked`, `payments.initiate`
- `payments.manual_record`, `payments.refund`, `payments.export`
- `notifications.manage`, `audit.view`, `privacy.export`, `privacy.delete`

All permissions are checked at both API permission and queryset/object scope. Hiding a navigation item is only a UX aid, never an authorization control.

---

## 5. Proposed normalized database schema

All business tables use UUID primary keys, UTC timestamps, creator/updater metadata where applicable and indexed foreign keys. Money uses `numeric(14,2)` plus ISO currency. Ordinary deletion is soft deletion where retention/audit requires it; financial and audit records are never hard-deleted through normal application APIs.

### Identity, authentication and authorization

| Table | Important fields and constraints |
|---|---|
| `users` | email unique (case-insensitive), password hash, Google subject unique nullable, account status, email verified, lockout, last login |
| `profiles` | user one-to-one, legal/preferred names, DOB, phone, address, school ID number unique, profile type/status |
| `roles` | code unique, name, protected flag |
| `permissions` | code unique, module, description |
| `user_roles` | user, role, assigned_by, assigned_at, expires_at; unique active pair |
| `role_permissions` | unique role + permission |
| `role_requests` | requester, requested role, reason, status, reviewed_by/reason |
| `login_sessions` | user, hashed refresh/session ID, device/IP/user-agent, expiry, revoked timestamp |
| `login_events` | user/email attempted, provider, success/failure, IP, device, timestamp |
| `email_verification_tokens` | hashed token, user, expiry, consumed timestamp |
| `password_reset_tokens` | hashed token, user, expiry, consumed timestamp |
| `mfa_methods` | user, type, encrypted secret/public credential, active/recovery metadata |

### School relationships and academics

| Table | Important fields and constraints |
|---|---|
| `students` | profile one-to-one, student number unique, lifecycle status |
| `guardians` | profile one-to-one |
| `student_guardians` | student, guardian, relationship, legal authority, primary, can_consent; unique pair |
| `teachers` | profile one-to-one, employee number unique, department |
| `security_staff` | profile one-to-one, employee number unique |
| `academic_years` | name unique, start/end, current; one current year |
| `terms` | academic year, name, sequence, start/end; unique year + sequence |
| `grades` | code/name unique, sequence |
| `classes` | year, grade, section, advisor, capacity; unique year + grade + section |
| `enrollments` | student, year, class, status; one active enrollment per student/year |
| `teacher_class_assignments` | teacher, class, active dates; unique active assignment |

### Photo security, consent and ID cards

| Table | Important fields and constraints |
|---|---|
| `consent_documents` | version, language, purpose, text hash, effective dates |
| `consents` | guardian, student, document/version, decision, signed timestamp, IP/device, revoked timestamp; immutable evidence rows |
| `capture_sessions` | user, one-time token hash, challenge, issued/expires/consumed, device/IP, status |
| `liveness_checks` | capture session one-to-one, provider, provider reference unique, score/result, challenge evidence, raw response encrypted/redacted |
| `photos` | user, encrypted object key, checksum, capture timestamp/IP/device, quality results, status, replaces photo, retention date |
| `photo_reviews` | photo, reviewer, decision, reason, timestamp; append-only |
| `id_cards` | user, card number unique, photo, issued/valid dates, status, QR token hash unique, revoked reason |
| `id_scan_events` | card, scanner, outcome, gate/device/IP, timestamp; no public photo URL |
| `privacy_requests` | subject/requester, export/delete/correct, approval workflow, completion evidence |

### Fees and payments

| Table | Important fields and constraints |
|---|---|
| `fee_types` | code unique, name, category, active |
| `fee_structures` | academic year, term, grade, fee type, amount/currency, due policy; unique scope |
| `fee_assignments` | student, structure, original amount, discount/late fee, due date, status |
| `discounts` | type/value, eligibility, limits, valid dates |
| `scholarships` | student, year, sponsor, amount/percentage, approval evidence |
| `installment_plans` | student/invoice, schedule, status, approved_by |
| `invoices` | number unique, payer/student/year/term, totals, balance, status, due date |
| `invoice_items` | invoice, fee assignment/type, quantity/rate/adjustments/line total |
| `payment_intents` | payer, amount/currency, provider, idempotency key unique, expiry, status |
| `payments` | payment number unique, intent, amount/currency, method, source digital/manual, status |
| `payment_allocations` | payment, invoice/item, amount; allocation totals cannot exceed payment/invoice balance |
| `payment_transactions` | payment, provider reference unique, provider status, request/response metadata, reconfirmed timestamp |
| `payment_webhook_events` | provider event ID unique, payload encrypted/redacted, signature status, replay status, processing outcome |
| `manual_payment_evidence` | payment one-to-one, private proof object, entered/approved by, deposit reference |
| `refunds` | payment, amount, reason, provider reference, state/approvers |
| `receipts` | receipt number unique, payment, PDF object key, verification token hash, issued timestamp |
| `ledger_entries` | immutable debit/credit entries with transaction group; balanced group constraint validated in service |

### Notifications, audit and operations

| Table | Important fields and constraints |
|---|---|
| `notifications` | recipient, type, title/body, action URL, read timestamp |
| `notification_deliveries` | notification, channel, provider reference, attempts, status/error |
| `notification_preferences` | user + trigger/channel preferences, mandatory security events protected |
| `outbox_events` | aggregate/event/payload, available/processed timestamps, attempts; transactional outbox |
| `audit_logs` | actor, action, resource/type/ID, before/after redacted JSON, IP/device/request ID, timestamp; append-only |
| `system_settings` | namespaced validated settings, encrypted secret references only—not raw secrets |
| `backup_records` | automatic/manual, status, checksum, location reference, started/completed |
| `data_retention_jobs` | record class, policy, run status, counts and audit reference |

### Entity relationship overview

```mermaid
erDiagram
  USER ||--|| PROFILE : has
  USER ||--o{ USER_ROLE : assigned
  ROLE ||--o{ USER_ROLE : grants
  ROLE ||--o{ ROLE_PERMISSION : contains
  STUDENT ||--o{ STUDENT_GUARDIAN : linked
  GUARDIAN ||--o{ STUDENT_GUARDIAN : cares_for
  STUDENT ||--o{ ENROLLMENT : enrolled
  CLASS ||--o{ ENROLLMENT : contains
  TEACHER ||--o{ TEACHER_CLASS_ASSIGNMENT : assigned
  CLASS ||--o{ TEACHER_CLASS_ASSIGNMENT : taught
  STUDENT ||--o{ CONSENT : subject
  GUARDIAN ||--o{ CONSENT : grants
  USER ||--o{ CAPTURE_SESSION : starts
  CAPTURE_SESSION ||--o| LIVENESS_CHECK : verifies
  USER ||--o{ PHOTO : owns
  PHOTO ||--o{ PHOTO_REVIEW : reviewed
  USER ||--o{ ID_CARD : issued
  ID_CARD ||--o{ ID_SCAN_EVENT : scanned
  STUDENT ||--o{ FEE_ASSIGNMENT : owes
  STUDENT ||--o{ INVOICE : billed
  INVOICE ||--o{ INVOICE_ITEM : contains
  PAYMENT_INTENT ||--o| PAYMENT : becomes
  PAYMENT ||--o{ PAYMENT_TRANSACTION : evidenced
  PAYMENT ||--o{ PAYMENT_ALLOCATION : allocates
  INVOICE ||--o{ PAYMENT_ALLOCATION : settled
  PAYMENT ||--o| RECEIPT : generates
  USER ||--o{ NOTIFICATION : receives
  USER ||--o{ AUDIT_LOG : acts
```

---

## 6. Page and screen inventory

### Public and authentication

1. School landing/sign-in
2. Continue with Google redirect/callback
3. Email account creation
4. Email verification sent/confirmed/expired
5. Password reset request and reset
6. Privacy notice and child-data summary
7. Public receipt/certificate verification (minimal data)
8. Invalid/suspended account page

### Onboarding and account approval

9. Onboarding stepper/status page
10. Profile details
11. Role request
12. Link child/guardian or enter invitation code
13. Guardian consent review/sign
14. Camera permission and live-photo guidance
15. Liveness challenge/capture
16. Capture quality result and retake
17. Submitted/pending review
18. Admin approval outcome/retake/rejection reason

### Admin

19. Admin overview dashboard
20. Registration approval queue
21. Account detail, role assignment and status actions
22. Photo review queue
23. Photo review detail with capture/liveness evidence
24. Require recapture dialog/history
25. User directory and scoped profile view
26. Digital ID issue/revoke/print
27. Fee types and structures
28. Grade/term fee assignment
29. Discounts, scholarships and installment plans
30. Invoice management
31. Live payment feed
32. Payment detail, webhook and allocation timeline
33. Manual payment entry/proof review
34. Refund workflow
35. Finance analytics, overdue list and exports
36. Notification templates/delivery status/reminders
37. Audit log explorer
38. Privacy export/deletion requests
39. Integrations settings/status (Google, liveness, payment, email, SMS)
40. School branding and general settings
41. Backup/retention status

### Teacher

42. Teacher dashboard
43. Assigned classes
44. Assigned class roster with protected student photos/ID details
45. Student security profile (minimum assigned-class data)
46. Announcements
47. Own profile/photo/ID/security sessions

### Student

48. Student dashboard
49. Own profile/onboarding status
50. Digital ID card/PDF
51. Fee balance and invoice detail
52. Pay-now flow/provider redirect/status
53. Payment history and receipt download
54. Announcements
55. Privacy/consent status and own sessions

### Parent/Guardian

56. Parent dashboard and child switcher
57. Linked children and link-request workflow
58. Consent forms/history
59. Combined and per-child fee balances
60. Combined payment allocation review
61. Pay-now/provider status
62. Payment history and receipts
63. Notifications/reminders
64. Own profile/photo/ID/security sessions

### Security staff

65. Full-screen QR scanner
66. Verification result: valid/invalid, photo, name, role, grade/department, status and expiry
67. Manual ID number lookup with rate limit
68. Recent scans on the current device/shift
69. Offline/degraded state that never claims a card is valid

---

## 7. Basic wireframes

### 7.1 Sign-in

```text
┌─────────────────────────────────────────────────────────────┐
│ HGA crest  Hopeful Generation Academy        EN | አማ        │
├──────────────────────────┬──────────────────────────────────┤
│ Secure learning starts   │ Welcome back                     │
│ with trusted identity.   │                                  │
│                          │ [ Continue with Google ]          │
│ • Verified school IDs    │ ─────────── or ───────────       │
│ • Protected student data │ Email [____________________]      │
│ • Confirmed payments     │ Password [_________________] (•)  │
│                          │ [ Sign in securely          ]      │
│                          │ Create account · Forgot password  │
└──────────────────────────┴──────────────────────────────────┘
```

### 7.2 Onboarding and activation gate

```text
┌─────────────────────────────────────────────────────────────┐
│ HGA                      Account setup               Sign out│
├─────────────────────────────────────────────────────────────┤
│ ① Account ✓  ② Profile ✓  ③ Consent  ④ Live photo  ⑤ Review│
│                                                             │
│ Complete guardian consent                                   │
│ A parent/guardian must consent before camera capture.        │
│                                                             │
│ Guardian: M. Bekele      Status: Invitation sent             │
│ [ Resend invitation ]   [ Use a different guardian ]        │
│                                                             │
│ Main school features stay locked until approval.             │
└─────────────────────────────────────────────────────────────┘
```

### 7.3 Live camera and liveness

```text
┌─────────────────────────────────────────────────────────────┐
│ Step 4 of 5 · Live photo                         Need help?  │
├──────────────────────────────┬──────────────────────────────┤
│                              │ Before you begin             │
│       ┌──────────────┐       │ ✓ Face a light source       │
│       │  LIVE CAMERA │       │ ✓ Remove hats/sunglasses    │
│       │   face oval  │       │ ✓ Only one person visible   │
│       └──────────────┘       │                              │
│   Good lighting · one face   │ Challenge: Turn left, then   │
│                              │ blink when prompted.         │
│ [ Start secure capture ]     │ Photos cannot be uploaded.   │
└──────────────────────────────┴──────────────────────────────┘
```

### 7.4 Admin dashboard

```text
┌───────────────┬─────────────────────────────────────────────┐
│ HGA           │ Search                      🔔  Admin ▾      │
│ Overview      ├─────────────────────────────────────────────┤
│ Approvals  12 │ Pending users  Photo reviews  Paid today    │
│ Photo review  │     12             7          ETB 84,500    │
│ Users         ├───────────────────────┬─────────────────────┤
│ IDs           │ Live payments         │ Needs attention     │
│ Fees          │ ✓ Hanna · ETB 3,500   │ 7 photo reviews     │
│ Payments      │ ✓ Dawit · ETB 2,000   │ 4 overdue invoices  │
│ Notifications │ ⏳ Liya · Pending      │ 2 failed webhooks   │
│ Reports       ├───────────────────────┴─────────────────────┤
│ Audit         │ Collection chart · payment method breakdown │
│ Settings      │                                              │
└───────────────┴─────────────────────────────────────────────┘
```

### 7.5 Photo review

```text
┌─────────────────────────────────────────────────────────────┐
│ Photo review · HG-2026-0041                    Queue: 7      │
├──────────────────────────┬──────────────────────────────────┤
│ [ protected large photo ]│ Hanna Bekele · Student           │
│                          │ Grade 9A · captured 10:42 EAT     │
│ Liveness: Passed         │ One face: Yes · Quality: Good    │
│ Challenge: turn + blink  │ Consent: M. Bekele · valid       │
│                          │ Device/IP retained in audit       │
│                          │ Reason [____________________]      │
│                          │ [Reject] [Request retake] [Approve]│
└──────────────────────────┴──────────────────────────────────┘
```

### 7.6 Parent fees and payment

```text
┌─────────────────────────────────────────────────────────────┐
│ My children: [ Hanna ▾ ]                         🔔 Parent   │
├─────────────────────────────────────────────────────────────┤
│ Total due: ETB 7,000         Due: 10 Oct 2026                │
│ [ Pay all children ] [ Pay for Hanna ]                       │
├─────────────────────────────────────────────────────────────┤
│ Tuition Sep         ETB 3,500    Outstanding    [Pay now]    │
│ Transport Sep       ETB 1,000    Paid           [Receipt]    │
│ Registration        ETB 2,500    Outstanding    [Pay now]    │
├─────────────────────────────────────────────────────────────┤
│ Payment security: balances update only after bank confirmation│
└─────────────────────────────────────────────────────────────┘
```

### 7.7 Gate QR verification

```text
┌─────────────────────────────────────────────────────────────┐
│ HGA Gate Verification                         Security: A.G. │
├─────────────────────────────────────────────────────────────┤
│                    [ QR CAMERA ]                            │
│              Align the code inside frame                    │
├─────────────────────────────────────────────────────────────┤
│ ✓ VALID                                                    │
│ [protected photo]  Hanna Bekele · Student · Grade 9A        │
│                    ID HG-2026-0041 · Active                 │
│                    Valid through 07 Jul 2027                 │
└─────────────────────────────────────────────────────────────┘
```

---

## 8. Security and privacy design

- TLS everywhere; HSTS and strict proxy/security headers in production.
- Passwords hashed with Argon2; Google OIDC validates issuer, audience, state, nonce and PKCE.
- Secure, HttpOnly, SameSite cookies; rotating refresh sessions; logout all devices and idle/absolute timeouts.
- Rate limits by IP/account/action for login, reset, QR lookup, capture and webhooks.
- CSRF protection on cookie-authenticated state changes, strict CORS, output encoding and content security policy.
- Photos encrypted with envelope encryption, kept in private object storage, and served only by short-lived signed URLs after authorization.
- Student-photo access events are auditable; teacher URLs expire quickly and only work for active assigned classes.
- Capture uploads go to quarantine, are content-validated/scanned and are linked to a live one-time session.
- Provider secrets live in a secret manager/environment, never database JSON or frontend code.
- Raw webhook payloads are encrypted/redacted; signatures and canonical status checks are retained as evidence.
- Payment and audit tables are append-only to ordinary operators; production DB privileges enforce this.
- Consent text is versioned and the exact text hash accepted by a guardian is retained.
- Raw liveness media is deleted quickly after review/provider dispute window; approved ID photo retention follows enrollment/employment and legal policy.
- Data exports require authorization and are delivered through expiring encrypted downloads; deletion is a reviewed workflow that preserves legally required financial/audit records.
- Daily encrypted backups, off-site copies, alerting and quarterly restore drills.

---

## 9. Delivery phases and approval gates

| Phase | Deliverable | Exit gate |
|---|---|---|
| 1 | This plan, RBAC, schema, screens, wireframes | Owner approval and provider/language/branding decisions |
| 2 | Google/email auth, session security, role requests, admin approval, activation gate | Auth/permission tests; no self-role assignment; suspended users blocked |
| 3 | Consent, camera-only capture, liveness adapter, review queue, protected photos, ID/QR | Photo/liveness/privacy acceptance tests pass on mobile and desktop |
| 4 | Fee setup, invoices, provider adapter/webhook, ledger, receipts, manual payment | Provider sandbox certification; replay/duplicate/fake webhook tests pass |
| 5 | Realtime, email/SMS, outbox/retry, reminders | Admin receives confirmed-payment event within agreed SLA |
| 6 | Role dashboards, reports, Excel/PDF exports | Object-scope and accessibility tests pass |
| 7 | Hardening, performance, backup/restore, deployment/runbooks | Security review, recovery drill and full acceptance checklist signed off |

Each phase includes migrations, API documentation, frontend states, automated tests, audit behavior and updated runbooks. “Coming soon” is shown for intentionally deferred UI; no fake success paths will be introduced.

---

## 10. Acceptance test outline

1. Pending/photo-unapproved users are redirected to onboarding and receive 403 from protected APIs.
2. No photo-gallery input or ordinary photo upload API exists; expired/replayed capture sessions fail.
3. No-face, multiple-face, failed/inconclusive liveness and missing minor consent cannot reach photo review/activation.
4. Unassigned teacher cannot retrieve student photo or signed URL; assigned teacher can, and the URL expires.
5. Suspended/revoked/expired QR returns invalid; public QR data contains no reusable photo URL.
6. Invalid signature, stale timestamp, wrong amount/currency, unknown reference and failed provider re-query never credit an invoice.
7. Replaying a valid webhook produces one payment, one allocation and one receipt.
8. Confirmed payment atomically updates balance and creates outbox, audit and receipt records.
9. Admin receives WebSocket event within seconds; email/SMS/PDF jobs retry without repeating the payment.
10. Google and email users enter the identical onboarding state machine.
11. Parent sees only linked children; student sees self; security sees only gate verification; teacher sees assigned classes.
12. Mobile camera, payment and QR flows pass current Android Chrome and iPhone Safari tests; desktop passes Chrome/Edge/Firefox/Safari support matrix.

---

## 11. Assumptions pending confirmation

1. **Currency:** ETB (Ethiopian Birr).
2. **School scope:** one school, with Grades 9–12 retained from the current system until the Academy provides its exact grade structure.
3. **Branding:** the supplied official Academy crest is installed; its blue/gold visual identity remains configurable for future official refinements.
4. **Language:** English and Amharic are approved; all interface strings remain translation-file driven.
5. **Payment:** Telebirr, CBE Birr and Awash are the primary providers; Chapa remains optional. Each adapter remains disabled and fails closed until its merchant onboarding, current sandbox contract and credentials are supplied.
6. **Liveness:** provider-neutral integration; no capture will be represented as production-grade liveness until a certified provider/security approach is selected and configured.
7. **Notifications:** email is mandatory; SMS is optional/configurable; administrators receive in-app events regardless of external delivery state.
8. **Hosting:** Linux/cloud deployment with managed PostgreSQL, Redis and private object storage. Specific cloud/vendor remains configurable.

---

## 12. Approved decisions and remaining provider inputs

- This Phase 1 plan is approved.
- Telebirr, CBE Birr and Awash are the primary payment targets; Chapa remains an optional connector.
- English and Amharic are the supported interface languages.
- The supplied Academy crest is the primary logo; blue/gold branding remains configurable.
- A certified liveness provider still needs to be selected; the implementation fails closed and labels the development adapter as non-biometric.

Production connections require current Telebirr, CBE Birr and Awash merchant onboarding contracts (and Chapa if enabled), sandbox/production API documentation, webhook-signing details, credentials/certification rules, and equivalent liveness-provider documentation and credentials. Secrets must be entered through secure deployment configuration, never chat or source control.
