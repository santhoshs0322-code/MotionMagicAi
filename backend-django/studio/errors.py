from rest_framework.exceptions import APIException
from rest_framework.response import Response
from django.db import OperationalError, IntegrityError
from django.core.exceptions import RequestDataTooBig, SuspiciousOperation

class Problem(APIException):
    def __init__(self, message, status=400, wait=None):
        self.status_code = status
        self.wait = wait
        super().__init__(message)

class PlanLimit(Problem):
    def __init__(self, message):
        super().__init__(message, 402)


def exception_handler(exc, context):
    if isinstance(exc, RequestDataTooBig):
        return Response({"ok": False, "message": "Request body is too large."}, status=413)
    if isinstance(exc, SuspiciousOperation):
        return Response({"ok": False, "message": "Invalid request."}, status=400)
    from rest_framework.views import exception_handler as drf_handler
    result = drf_handler(exc, context)
    if result is not None:
        result.data = {"ok": False, "message": str(exc.detail) if isinstance(exc.detail, str) else "Invalid request."}
        if isinstance(exc, PlanLimit):
            result.data["code"] = "plan_limit"
        if getattr(exc, "wait", None):
            result["Retry-After"] = str(exc.wait)
        return result
    if isinstance(exc, (OperationalError, IntegrityError)):
        return Response({"ok": False, "message": "Temporarily busy. Retry using the same idempotency key."}, status=503)
    # Never return upstream bodies, tokens, or local configuration in API errors.
    return Response({"ok": False, "message": "Service temporarily unavailable."}, status=503)
