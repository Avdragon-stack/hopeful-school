from django.urls import include, path
from rest_framework.routers import DefaultRouter
from apps.accounts.views import (
    AccessPermissionViewSet, AccountAdminViewSet, GoogleCompleteView, LoginView, LogoutAllView,
    LogoutView, MeView, OnboardingProfileView, PasswordResetConfirmView, PasswordResetRequestView,
    RefreshView, ResendVerificationView, RoleAdminViewSet, RoleRequestAdminViewSet, SessionViewSet, SignupView,
    TwoFactorConfirmView, TwoFactorLoginView, TwoFactorSetupView, VerifyEmailView,
)
from apps.students.views import (
    AdmissionApplicationViewSet, AdmissionConfigurationViewSet, AdmissionDocumentContentView,
    AdmissionDocumentRequirementViewSet, AdmissionGradeOptionViewSet, EnrollmentViewSet,
    GuardianViewSet, IdentityVerificationViewSet, PublicAdmissionApplicationView,
    PublicAdmissionConfigurationView, PublicAdmissionDocumentUploadView, PublicAdmissionSubmitView,
    PublicAdmissionTrackView, PublicStudentAccountActivationView, StudentDocumentContentView,
    StudentDocumentViewSet, StudentIDHistoryViewSet, StudentViewSet,
)
from apps.identity.views import (
    CaptureSessionView, CaptureSubmitView, ConsentDocumentListView, DigitalIDAdminViewSet,
    DigitalIDPDFView, DigitalIDQRView, GateVerifyView, GuardianConsentOptionsView, GuardianConsentView, IdentityStatusView, MyDigitalIDView,
    PhotoContentView, PhotoReviewViewSet,
)
from apps.academics.views import (AcademicYearViewSet, AssignmentSubmissionViewSet, AssignmentViewSet,
                                  ClassRoomViewSet, ExamResultViewSet, ExamViewSet, GradeLevelViewSet,
                                  StaffViewSet, SubjectViewSet, TimetableViewSet)
from apps.attendance.views import AttendanceRecordViewSet, AttendanceScanView, AttendanceSessionViewSet, StaffAttendanceViewSet
from apps.finance.views import (FeeStructureViewSet, FeeTypeViewSet, InvoiceViewSet,
                                PaymentProviderStatusView, PaymentViewSet, PaymentWebhookView, ReceiptViewSet)
from apps.communications.views import AnnouncementViewSet, NotificationViewSet, SchoolEventViewSet
from apps.operations.views import (BookLoanViewSet, CounselingSessionViewSet, DisciplineRecordViewSet,
                                   InventoryItemViewSet, LibraryBookViewSet, StaffLeaveViewSet,
                                   TransportRouteViewSet, VehicleViewSet)
from .views import (AuditLogViewSet, BackupRecordViewSet, DashboardSummaryView, GlobalSearchView,
                    HealthView, PublicCertificateVerificationView, SchoolSettingViewSet,
                    SecurityEventViewSet, SystemConfigurationViewSet, SystemModuleViewSet)

router = DefaultRouter()
router.register("admin/role-requests", RoleRequestAdminViewSet)
router.register("admin/roles", RoleAdminViewSet, basename="admin-role")
router.register("admin/permissions", AccessPermissionViewSet, basename="admin-permission")
router.register("admin/accounts", AccountAdminViewSet)
router.register("identity/photo-reviews", PhotoReviewViewSet, basename="photo-review")
router.register("identity/cards", DigitalIDAdminViewSet, basename="digital-id-admin")
router.register("auth/sessions", SessionViewSet, basename="auth-session")
router.register("students", StudentViewSet)
router.register("guardians", GuardianViewSet)
router.register("enrollments", EnrollmentViewSet)
router.register("applications", AdmissionApplicationViewSet)
router.register("admission/configuration", AdmissionConfigurationViewSet, basename="admission-configuration")
router.register("admission/grade-options", AdmissionGradeOptionViewSet, basename="admission-grade-option")
router.register("admission/document-requirements", AdmissionDocumentRequirementViewSet, basename="admission-document-requirement")
router.register("student-id-history", StudentIDHistoryViewSet, basename="student-id-history")
router.register("identity-verifications", IdentityVerificationViewSet)
router.register("student-documents", StudentDocumentViewSet)
router.register("academic-years", AcademicYearViewSet)
router.register("grade-levels", GradeLevelViewSet)
router.register("classes", ClassRoomViewSet, basename="classroom")
router.register("subjects", SubjectViewSet)
router.register("staff", StaffViewSet)
router.register("timetable", TimetableViewSet)
router.register("exams", ExamViewSet)
router.register("results", ExamResultViewSet)
router.register("assignments", AssignmentViewSet)
router.register("assignment-submissions", AssignmentSubmissionViewSet)
router.register("attendance/sessions", AttendanceSessionViewSet)
router.register("attendance/records", AttendanceRecordViewSet)
router.register("attendance/staff", StaffAttendanceViewSet)
router.register("fee-types", FeeTypeViewSet)
router.register("fee-structures", FeeStructureViewSet)
router.register("invoices", InvoiceViewSet)
router.register("payments", PaymentViewSet)
router.register("receipts", ReceiptViewSet)
router.register("announcements", AnnouncementViewSet)
router.register("notifications", NotificationViewSet, basename="notification")
router.register("events", SchoolEventViewSet)
router.register("library/books", LibraryBookViewSet, basename="library-book")
router.register("library/loans", BookLoanViewSet)
router.register("transport/vehicles", VehicleViewSet)
router.register("transport/routes", TransportRouteViewSet)
router.register("inventory", InventoryItemViewSet)
router.register("discipline", DisciplineRecordViewSet)
router.register("counseling", CounselingSessionViewSet)
router.register("staff-leave", StaffLeaveViewSet)
router.register("settings", SchoolSettingViewSet)
router.register("system/configuration", SystemConfigurationViewSet, basename="system-configuration")
router.register("system/modules", SystemModuleViewSet, basename="system-module")
router.register("security-events", SecurityEventViewSet, basename="security-event")
router.register("audit-logs", AuditLogViewSet)
router.register("backups", BackupRecordViewSet)

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("public/admissions/configuration/", PublicAdmissionConfigurationView.as_view(), name="public-admission-configuration"),
    path("public/admissions/applications/", PublicAdmissionApplicationView.as_view(), name="public-admission-application"),
    path("public/admissions/applications/<str:reference>/documents/", PublicAdmissionDocumentUploadView.as_view(), name="public-admission-document-upload"),
    path("public/admissions/applications/<str:reference>/submit/", PublicAdmissionSubmitView.as_view(), name="public-admission-submit"),
    path("public/admissions/track/", PublicAdmissionTrackView.as_view(), name="public-admission-track"),
    path("public/student-accounts/activate/", PublicStudentAccountActivationView.as_view(), name="public-student-account-activation"),
    path("auth/token/", LoginView.as_view(), name="token_obtain_pair"),
    path("auth/token/refresh/", RefreshView.as_view(), name="token_refresh"),
    path("auth/signup/", SignupView.as_view(), name="signup"),
    path("auth/email/verify/", VerifyEmailView.as_view(), name="verify-email"),
    path("auth/email/resend/", ResendVerificationView.as_view(), name="resend-verification"),
    path("auth/password/reset/request/", PasswordResetRequestView.as_view(), name="password-reset-request"),
    path("auth/password/reset/confirm/", PasswordResetConfirmView.as_view(), name="password-reset-confirm"),
    path("auth/google/complete/", GoogleCompleteView.as_view(), name="google-complete"),
    path("auth/two-factor/login/", TwoFactorLoginView.as_view(), name="two-factor-login"),
    path("auth/two-factor/setup/", TwoFactorSetupView.as_view(), name="two-factor-setup"),
    path("auth/two-factor/confirm/", TwoFactorConfirmView.as_view(), name="two-factor-confirm"),
    path("auth/onboarding/profile/", OnboardingProfileView.as_view(), name="onboarding-profile"),
    path("auth/logout/", LogoutView.as_view(), name="logout"),
    path("auth/logout-all/", LogoutAllView.as_view(), name="logout-all"),
    path("auth/me/", MeView.as_view(), name="me"),
    path("identity/status/", IdentityStatusView.as_view(), name="identity-status"),
    path("identity/consent-documents/", ConsentDocumentListView.as_view(), name="consent-documents"),
    path("identity/guardian-consents/options/", GuardianConsentOptionsView.as_view(), name="guardian-consent-options"),
    path("identity/guardian-consents/", GuardianConsentView.as_view(), name="guardian-consents"),
    path("identity/capture-sessions/", CaptureSessionView.as_view(), name="capture-session"),
    path("identity/captures/submit/", CaptureSubmitView.as_view(), name="capture-submit"),
    path("identity/photos/<uuid:pk>/content/", PhotoContentView.as_view(), name="protected-photo-content"),
    path("student-documents/<uuid:pk>/content/", StudentDocumentContentView.as_view(), name="protected-student-document"),
    path("admission-documents/<uuid:pk>/content/", AdmissionDocumentContentView.as_view(), name="protected-admission-document"),
    path("identity/me/digital-id/", MyDigitalIDView.as_view(), name="my-digital-id"),
    path("identity/cards/<uuid:pk>/qr/", DigitalIDQRView.as_view(), name="digital-id-qr"),
    path("identity/cards/<uuid:pk>/pdf/", DigitalIDPDFView.as_view(), name="digital-id-pdf"),
    path("identity/gate/verify/", GateVerifyView.as_view(), name="gate-verify"),
    path("payment-providers/", PaymentProviderStatusView.as_view(), name="payment-provider-status"),
    path("payments/webhooks/<str:provider>/", PaymentWebhookView.as_view(), name="payment-webhook"),
    path("dashboard/summary/", DashboardSummaryView.as_view(), name="dashboard-summary"),
    path("search/", GlobalSearchView.as_view(), name="global-search"),
    path("attendance/scan/", AttendanceScanView.as_view(), name="attendance-scan"),
    path("public/certificates/verify/<str:certificate_id>/", PublicCertificateVerificationView.as_view(), name="certificate-verify"),
    path("", include(router.urls)),
]
