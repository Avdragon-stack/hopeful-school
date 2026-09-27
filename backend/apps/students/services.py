"""Identity verification boundary.

No local code can declare a Fayda identity verified. An authorized provider adapter must
validate its signed server response; otherwise requests fail explicitly.
"""
from dataclasses import dataclass
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException
from .models import IdentityVerification, Student

class IdentityProviderUnavailable(APIException):
    status_code = 503
    default_code = "identity_provider_unavailable"
    default_detail = "An authorized identity provider is not configured. The identity was not verified."

@dataclass(frozen=True)
class VerificationResponse:
    accepted: bool
    reference: str
    status: str

class IdentityProvider:
    name = "base"
    def request(self, *, encrypted_identifier:str, subject_reference:str) -> VerificationResponse:
        raise NotImplementedError
    def verify_callback(self, *, raw_body:bytes, headers:dict) -> dict:
        raise NotImplementedError

class UnconfiguredIdentityProvider(IdentityProvider):
    name = "unconfigured"
    def request(self, **kwargs): raise IdentityProviderUnavailable()
    def verify_callback(self, **kwargs): raise IdentityProviderUnavailable()

class IdentityVerificationService:
    def __init__(self, provider:IdentityProvider|None=None): self.provider=provider or UnconfiguredIdentityProvider()

    @transaction.atomic
    def request_verification(self, *, student:Student, requested_by) -> IdentityVerification:
        response=self.provider.request(encrypted_identifier=student.fayda_encrypted,subject_reference=student.student_id)
        return IdentityVerification.objects.create(student=student,provider=self.provider.name,provider_reference=response.reference,status=IdentityVerification.Status.PENDING,requested_by=requested_by)

    @transaction.atomic
    def apply_verified_callback(self, *, verification:IdentityVerification, raw_body:bytes, headers:dict) -> IdentityVerification:
        result=self.provider.verify_callback(raw_body=raw_body,headers=headers)
        if result.get("reference") != verification.provider_reference:
            raise IdentityProviderUnavailable("Provider reference mismatch. The identity was not verified.")
        verification.status = IdentityVerification.Status.VERIFIED if result.get("verified") is True else IdentityVerification.Status.FAILED
        verification.verified_at = timezone.now() if verification.status == IdentityVerification.Status.VERIFIED else None
        verification.failure_code = result.get("failure_code", "")
        verification.save(update_fields=["status","verified_at","failure_code","updated_at"])
        return verification
