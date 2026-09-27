from django.db import transaction
from django.db.models import Count, F, Q
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from apps.accounts.permissions import user_role_codes
from apps.core.api import AuditedModelViewSet
from .models import (AcademicYear, Assignment, AssignmentSubmission, ClassRoom, Exam, ExamResult, GradeLevel,
                     GradingScale, StaffProfile, Subject, TimetableSlot)
from .serializers import (AcademicYearSerializer, AssignmentGradeSerializer, AssignmentSerializer,
                          AssignmentSubmissionSerializer, ClassRoomSerializer, ExamResultSerializer,
                          ExamSerializer, GradeLevelSerializer, GradingScaleSerializer,
                          StaffProfileSerializer, SubjectSerializer, TimetableSlotSerializer)
from .services import calculate_result

ACADEMIC_ADMIN_ROLES = {"super-administrator", "school-owner", "principal", "vice-principal", "registrar", "academic-director"}

def scoped_classroom_ids(user):
    roles = user_role_codes(user)
    if user.is_superuser or roles & ACADEMIC_ADMIN_ROLES:
        return None
    if "department-head" in roles:
        return ClassRoom.objects.filter(
            teacher_assignments__offering__subject__department__staff__user=user,
        ).distinct().values_list("id", flat=True)
    if roles & {"teacher", "class-advisor"}:
        return ClassRoom.objects.filter(Q(teacher_assignments__teacher__user=user) | Q(advisor__user=user)).values_list("id", flat=True)
    if "parent-guardian" in roles:
        return ClassRoom.objects.filter(enrollments__student__guardian_links__guardian__user=user, enrollments__status="active").values_list("id", flat=True)
    if "student" in roles:
        return ClassRoom.objects.filter(enrollments__student__user=user, enrollments__status="active").values_list("id", flat=True)
    return ClassRoom.objects.none().values_list("id", flat=True)


def require_classroom_access(user, classroom_id):
    ids = scoped_classroom_ids(user)
    if ids is not None and not ids.filter(pk=classroom_id).exists():
        raise PermissionDenied("This class is outside your assigned scope.")


class AcademicYearViewSet(AuditedModelViewSet):
    queryset = AcademicYear.objects.all()
    serializer_class = AcademicYearSerializer
    permission_module = "academics"
    filterset_fields = ("status", "is_current")

class ClassRoomViewSet(AuditedModelViewSet):
    serializer_class = ClassRoomSerializer
    permission_module = "academics"
    filterset_fields = ("academic_year", "grade", "shift")
    search_fields = ("name", "room", "stream")
    def get_queryset(self):
        qs = ClassRoom.objects.select_related("academic_year", "grade", "section", "advisor").annotate(enrolled_count=Count("enrollments"))
        ids = scoped_classroom_ids(self.request.user)
        return qs if ids is None else qs.filter(id__in=ids)

class GradeLevelViewSet(AuditedModelViewSet):
    queryset = GradeLevel.objects.all()
    serializer_class = GradeLevelSerializer
    permission_module = "academics"

class SubjectViewSet(AuditedModelViewSet):
    queryset = Subject.objects.select_related("department")
    serializer_class = SubjectSerializer
    permission_module = "academics"
    search_fields = ("code", "name", "department__name")

class StaffViewSet(AuditedModelViewSet):
    queryset = StaffProfile.objects.select_related("user", "department")
    serializer_class = StaffProfileSerializer
    permission_module = "staff"
    filterset_fields = ("department", "is_teacher", "is_active", "contract_type")
    search_fields = ("employee_id", "user__first_name", "user__last_name", "user__email")

class TimetableViewSet(AuditedModelViewSet):
    queryset = TimetableSlot.objects.select_related("classroom", "teacher_assignment__teacher__user", "teacher_assignment__offering__subject")
    serializer_class = TimetableSlotSerializer
    permission_module = "timetable"
    filterset_fields = ("academic_year", "classroom", "day_of_week")
    def get_queryset(self):
        qs = super().get_queryset()
        ids = scoped_classroom_ids(self.request.user)
        return qs if ids is None else qs.filter(classroom_id__in=ids)

class ExamViewSet(AuditedModelViewSet):
    queryset = Exam.objects.select_related("academic_year", "classroom", "subject")
    serializer_class = ExamSerializer
    permission_module = "exams"
    filterset_fields = ("academic_year", "classroom", "subject", "exam_type", "is_published")
    search_fields = ("title", "subject__name")
    def get_queryset(self):
        qs = super().get_queryset()
        roles = user_role_codes(self.request.user)
        ids = scoped_classroom_ids(self.request.user)
        if ids is not None:
            qs = qs.filter(classroom_id__in=ids)
        if roles & {"student", "parent-guardian"}:
            qs = qs.filter(is_published=True)
        elif "teacher" in roles and "class-advisor" not in roles and not roles & ACADEMIC_ADMIN_ROLES:
            qs = qs.filter(
                classroom__teacher_assignments__teacher__user=self.request.user,
                classroom__teacher_assignments__offering__subject_id=F("subject_id"),
            ).distinct()
        return qs

    def _validate_scope(self, serializer):
        classroom = serializer.validated_data.get("classroom", getattr(serializer.instance, "classroom", None))
        if classroom:
            require_classroom_access(self.request.user, classroom.pk)
        academic_year = serializer.validated_data.get("academic_year", getattr(serializer.instance, "academic_year", None))
        if classroom and academic_year and classroom.academic_year_id != academic_year.id:
            raise ValidationError({"academic_year": "Exam and classroom academic years must match."})
        roles = user_role_codes(self.request.user)
        subject = serializer.validated_data.get("subject", getattr(serializer.instance, "subject", None))
        if roles & {"teacher"} and not roles & ACADEMIC_ADMIN_ROLES:
            assigned = classroom.teacher_assignments.filter(
                teacher__user=self.request.user, offering__subject=subject,
            ).exists()
            if not assigned:
                raise PermissionDenied("Teachers may create exams only for their assigned subject and class.")

    def perform_create(self, serializer):
        self._validate_scope(serializer)
        super().perform_create(serializer)

    def perform_update(self, serializer):
        self._validate_scope(serializer)
        super().perform_update(serializer)

class ExamResultViewSet(AuditedModelViewSet):
    queryset = ExamResult.objects.select_related("exam", "enrollment__student")
    serializer_class = ExamResultSerializer
    permission_module = "grades"
    filterset_fields = ("exam", "enrollment", "letter_grade", "is_passing")
    def get_queryset(self):
        qs = super().get_queryset()
        roles = user_role_codes(self.request.user)
        if "student" in roles:
            return qs.filter(
                enrollment__student__user=self.request.user,
                exam__is_published=True, approved_at__isnull=False,
            )
        if "parent-guardian" in roles:
            return qs.filter(
                enrollment__student__guardian_links__guardian__user=self.request.user,
                exam__is_published=True, approved_at__isnull=False,
            ).distinct()
        ids = scoped_classroom_ids(self.request.user)
        if ids is not None:
            qs = qs.filter(enrollment__classroom_id__in=ids)
        if "teacher" in roles and "class-advisor" not in roles and not roles & ACADEMIC_ADMIN_ROLES:
            qs = qs.filter(
                exam__classroom__teacher_assignments__teacher__user=self.request.user,
                exam__classroom__teacher_assignments__offering__subject_id=F("exam__subject_id"),
            ).distinct()
        return qs

    def perform_create(self, serializer):
        exam = serializer.validated_data["exam"]
        enrollment = serializer.validated_data["enrollment"]
        require_classroom_access(self.request.user, exam.classroom_id)
        if enrollment.classroom_id != exam.classroom_id:
            raise ValidationError({"enrollment": "The student is not enrolled in the exam class."})
        roles = user_role_codes(self.request.user)
        if "teacher" in roles and "class-advisor" not in roles and not roles & ACADEMIC_ADMIN_ROLES:
            if not exam.classroom.teacher_assignments.filter(
                teacher__user=self.request.user, offering__subject=exam.subject,
            ).exists():
                raise PermissionDenied("Teachers may enter results only for their assigned subject and class.")
        scale = GradingScale.objects.filter(academic_year=exam.academic_year, is_default=True).first()
        calculated = calculate_result(serializer.validated_data["mark"], exam.maximum_mark, scale) if scale else {"percentage": serializer.validated_data["mark"] / exam.maximum_mark * 100}
        instance = serializer.save(entered_by=self.request.user, **{k: v for k, v in calculated.items() if k != "gpa"})
        from apps.core.services import record_audit
        record_audit(self.request, "grades.enter", instance)

    def perform_update(self, serializer):
        instance = serializer.instance
        exam = serializer.validated_data.get("exam", instance.exam)
        enrollment = serializer.validated_data.get("enrollment", instance.enrollment)
        mark = serializer.validated_data.get("mark", instance.mark)
        if instance.approved_at and any(field in serializer.validated_data for field in ("exam", "enrollment", "mark")):
            raise ValidationError("Approved results cannot be altered; revoke approval through an authorized correction workflow.")
        require_classroom_access(self.request.user, exam.classroom_id)
        if enrollment.classroom_id != exam.classroom_id:
            raise ValidationError({"enrollment": "The student is not enrolled in the exam class."})
        scale = GradingScale.objects.filter(academic_year=exam.academic_year, is_default=True).first()
        calculated = calculate_result(mark, exam.maximum_mark, scale) if scale else {"percentage": mark / exam.maximum_mark * 100}
        serializer.validated_data.update({key: value for key, value in calculated.items() if key != "gpa"})
        super().perform_update(serializer)

    @action(detail=True, methods=["post"], permission_code="grades.approve")
    @transaction.atomic
    def approve(self, request, pk=None):
        result = self.get_queryset().select_for_update().get(pk=pk)
        if result.approved_at:
            raise ValidationError("This result is already approved.")
        result.approved_by = request.user
        result.approved_at = timezone.now()
        result.save(update_fields=["approved_by", "approved_at", "updated_at"])
        from apps.core.services import record_audit
        record_audit(request, "grades.approve", result)
        return Response(self.get_serializer(result).data)

class AssignmentViewSet(AuditedModelViewSet):
    queryset = Assignment.objects.select_related(
        "teacher_assignment__teacher__user", "teacher_assignment__classroom",
        "teacher_assignment__offering__subject",
    )
    serializer_class = AssignmentSerializer
    permission_module = "assignments"
    filterset_fields = ("teacher_assignment",)
    search_fields = ("title", "description")

    def get_queryset(self):
        qs = super().get_queryset()
        roles = user_role_codes(self.request.user)
        ids = scoped_classroom_ids(self.request.user)
        if ids is not None:
            qs = qs.filter(teacher_assignment__classroom_id__in=ids)
        if roles & {"student", "parent-guardian"}:
            qs = qs.filter(published_at__isnull=False, published_at__lte=timezone.now())
        elif "teacher" in roles and "class-advisor" not in roles and not roles & ACADEMIC_ADMIN_ROLES:
            qs = qs.filter(teacher_assignment__teacher__user=self.request.user)
        return qs

    def _validate_scope(self, serializer):
        assignment = serializer.validated_data.get(
            "teacher_assignment", getattr(serializer.instance, "teacher_assignment", None),
        )
        if not assignment:
            return
        require_classroom_access(self.request.user, assignment.classroom_id)
        roles = user_role_codes(self.request.user)
        if "teacher" in roles and "class-advisor" not in roles and not roles & ACADEMIC_ADMIN_ROLES:
            if assignment.teacher.user_id != self.request.user.pk:
                raise PermissionDenied("Teachers may manage assignments only for their own subject assignment.")

    def perform_create(self, serializer):
        self._validate_scope(serializer)
        super().perform_create(serializer)

    def perform_update(self, serializer):
        self._validate_scope(serializer)
        super().perform_update(serializer)


class AssignmentSubmissionViewSet(AuditedModelViewSet):
    queryset = AssignmentSubmission.objects.select_related(
        "assignment__teacher_assignment__teacher__user",
        "assignment__teacher_assignment__classroom", "enrollment__student",
    )
    serializer_class = AssignmentSubmissionSerializer
    permission_module = "assignments"
    filterset_fields = ("assignment", "enrollment")
    http_method_names = ["get", "post", "head", "options"]

    def get_permissions(self):
        action_code = {"create": "assignments.submit", "grade": "assignments.update"}
        self.permission_code = action_code.get(getattr(self, "action", ""))
        return super().get_permissions()

    def get_queryset(self):
        qs = super().get_queryset()
        roles = user_role_codes(self.request.user)
        if "student" in roles:
            return qs.filter(enrollment__student__user=self.request.user)
        if "parent-guardian" in roles:
            return qs.filter(enrollment__student__guardian_links__guardian__user=self.request.user).distinct()
        ids = scoped_classroom_ids(self.request.user)
        if ids is not None:
            qs = qs.filter(enrollment__classroom_id__in=ids)
        if "teacher" in roles and "class-advisor" not in roles and not roles & ACADEMIC_ADMIN_ROLES:
            qs = qs.filter(assignment__teacher_assignment__teacher__user=self.request.user)
        return qs

    def perform_create(self, serializer):
        roles = user_role_codes(self.request.user)
        if "student" not in roles:
            raise PermissionDenied("Only the enrolled student may submit assignment work.")
        assignment = serializer.validated_data["assignment"]
        enrollment = serializer.validated_data["enrollment"]
        if enrollment.student.user_id != self.request.user.pk:
            raise PermissionDenied("You may submit work only for your own enrollment.")
        if assignment.teacher_assignment.classroom_id != enrollment.classroom_id:
            raise ValidationError({"enrollment": "This enrollment is not in the assignment class."})
        if not assignment.published_at or assignment.published_at > timezone.now():
            raise ValidationError({"assignment": "This assignment is not published."})
        if assignment.due_at < timezone.now():
            raise ValidationError({"assignment": "The submission deadline has passed."})
        super().perform_create(serializer)

    @action(detail=True, methods=["post"], permission_code="assignments.update")
    @transaction.atomic
    def grade(self, request, pk=None):
        submission = self.get_queryset().select_for_update().get(pk=pk)
        payload = AssignmentGradeSerializer(data=request.data, context={"submission": submission})
        payload.is_valid(raise_exception=True)
        submission.mark = payload.validated_data["mark"]
        submission.feedback = payload.validated_data.get("feedback", "")
        submission.graded_by = request.user
        submission.graded_at = timezone.now()
        submission.save(update_fields=["mark", "feedback", "graded_by", "graded_at", "updated_at"])
        from apps.core.services import record_audit
        record_audit(request, "assignment.submission.grade", submission)
        return Response(self.get_serializer(submission).data)
