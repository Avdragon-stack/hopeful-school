from datetime import date
import pytest
from rest_framework.test import APIClient
from apps.accounts.models import AccessPermission, Role, RolePermission, User, UserRole
from apps.academics.models import AcademicYear, ClassRoom, GradeLevel, Section

@pytest.fixture(autouse=True)
def clear_throttle_cache():
    from django.core.cache import cache
    cache.clear()

@pytest.fixture
def client(): return APIClient()

@pytest.fixture
def user_factory(db):
    def make(email="user@example.com", permission_codes=(), role_code="test-role"):
        user = User.objects.create_user(username=email.split("@")[0], email=email, password="StrongPass!2026")
        role, _ = Role.objects.get_or_create(code=role_code, defaults={"name": role_code.title()})
        UserRole.objects.create(user=user, role=role)
        for code in permission_codes:
            permission, _ = AccessPermission.objects.get_or_create(code=code, defaults={"name": code, "module": code.split(".")[0]})
            RolePermission.objects.get_or_create(role=role, permission=permission)
        return user
    return make

@pytest.fixture
def academic_setup(db):
    year = AcademicYear.objects.create(name="2026/27", start_date=date(2026,9,1), end_date=date(2027,7,1), status="open", is_current=True)
    grade = GradeLevel.objects.create(code="G9", name="Grade 9", order=9)
    section = Section.objects.create(name="A")
    classroom = ClassRoom.objects.create(academic_year=year, grade=grade, section=section, name="Grade 9A", capacity=40)
    return year, grade, classroom
