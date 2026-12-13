from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    request = context.get("request")
    request_id = getattr(request, "request_id", "")
    if response is None:
        return response
    details = response.data
    message = "The request could not be completed."
    if isinstance(details, dict) and "detail" in details:
        message = str(details["detail"])
    codes = exc.get_codes() if hasattr(exc, "get_codes") else getattr(exc, "default_code", "error")
    code = codes if isinstance(codes, str) else getattr(exc, "default_code", "error")
    response.data = {
        "type": exc.__class__.__name__,
        "code": code,
        "message": message,
        "details": details,
        "request_id": request_id,
    }
    return response
