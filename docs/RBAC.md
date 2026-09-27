# Authentication and RBAC

## Authentication

The application uses a custom Django user and SimpleJWT. Access tokens are short-lived; refresh tokens rotate and are blacklisted after use. Every access token is bound to a tracked database session, allowing immediate revocation. The Next.js BFF stores tokens in HttpOnly, SameSite cookies and attaches them to server-side API calls; localStorage is not an authentication source.

Email/password registration, verified password reset, and Google OIDC converge on the same onboarding state machine. Failed authentication is rate-limited, increments a temporary lock counter, and creates login history. Administrators and teachers can enable encrypted TOTP after activation.

## Role assignment rule

A user can request a role but can never assign one to themselves. Only an active administrator with both approval and role-assignment permission may approve a request. `super-administrator` and `admin` are protected and not self-requestable. Approving a role advances an applicant to `approved`; live-photo review in Phase 3 must still advance the account to `active` before ordinary platform APIs are available.

## Authorization

Authorization is deny-by-default. Roles aggregate granular permission codes; users may have multiple active, optionally expiring assignments. Endpoint actions check permissions and querysets enforce object scope.

Representative permission families include:

- `accounts.approve`, `roles.assign`, `users.manage`
- `students.{view,create,update,delete}`
- `grades.{view,enter,approve}` and `attendance.manage`
- `payments.{view,create,refund}` and `reports.view`
- `settings.manage`, `discipline.manage`, `counseling.manage`, `payroll.manage`
- identity/photo review and security-gate permissions introduced in Phase 3

## Object scope

- **Super Administrator / Administrator:** school-wide access only to explicitly granted modules; protected assignment actions remain separately audited.
- **Teacher:** assigned classes, subjects, attendance, assignments, and marks only; no finance, salary, settings, or unrelated student records.
- **Student:** their own profile, class, timetable, attendance, work, results, documents, and permitted balances.
- **Parent/Guardian:** linked children only; no unrelated family or student data.
- **Finance roles:** detailed billing/payment data; no confidential counseling or unrestricted academic administration.
- **Security staff:** Phase 3 gate verification only; no broad student, academic, or finance browsing.
- **Registrar:** admissions/enrollment scope without counseling, payroll, or unrestricted finance access.

The development seed creates the configured roles and permissions. `Super Administrator` receives wildcard permissions. Seed accounts are labeled as demo accounts and must never be created in production.
