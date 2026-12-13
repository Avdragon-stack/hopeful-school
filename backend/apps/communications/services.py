from dataclasses import dataclass

@dataclass
class DeliveryResult:
    accepted: bool
    reference: str = ""
    error: str = ""

class SMSGateway:
    """Adapter contract for an approved Ethiopian SMS provider."""
    name = "base"
    def send(self, *, phone: str, message: str, idempotency_key: str) -> DeliveryResult:
        raise NotImplementedError

class UnconfiguredSMSGateway(SMSGateway):
    def send(self, **kwargs) -> DeliveryResult:
        return DeliveryResult(False, error="SMS provider is not configured; no message was sent.")

sms_gateway: SMSGateway = UnconfiguredSMSGateway()
