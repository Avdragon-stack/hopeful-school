"""Human-in-the-loop boundary for optional AI features."""
from dataclasses import dataclass
from rest_framework.exceptions import APIException

class AIServiceUnavailable(APIException):
    status_code=503
    default_code="ai_service_unavailable"
    default_detail="The optional AI service is not configured."

@dataclass(frozen=True)
class AIInsight:
    summary:str
    model_reference:str
    human_review_required:bool=True

class AIInsightService:
    def summarize(self, *, authorized_context:dict) -> AIInsight:
        raise AIServiceUnavailable()

    def recommend_action(self, *args, **kwargs):
        raise NotImplementedError("AI may provide reviewed insights but cannot make automatic student decisions.")
