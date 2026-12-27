from django.conf import settings
from django.db import connections
from django.db.utils import OperationalError
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthCheckView(APIView):
    """Service liveness and database connectivity check."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    @extend_schema(summary="Health Check", responses={200: dict, 503: dict}, tags=["System"])
    def get(self, request):
        db_ok = True
        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except OperationalError:
            db_ok = False

        http_status = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(
            {
                "service": settings.SERVICE_NAME,
                "status": "healthy" if db_ok else "unhealthy",
                "database": "connected" if db_ok else "unavailable",
                "timestamp": timezone.now().isoformat(),
            },
            status=http_status,
        )
