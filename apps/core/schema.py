from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme


class SessionJWTAuthenticationScheme(SimpleJWTScheme):
    target_class = "apps.core.authentication.SessionJWTAuthentication"
