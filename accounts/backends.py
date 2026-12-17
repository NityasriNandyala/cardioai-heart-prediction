"""
Custom authentication backends for CardioAI.
Allows returning users to sign in using either their username or email address.
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q


class EmailOrUsernameBackend(ModelBackend):
    """Authenticate with either username or email (case-insensitive)."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None or password is None:
            return None
        user_model = get_user_model()
        identifier = username.strip()
        try:
            user = user_model.objects.get(
                Q(username__iexact=identifier) | Q(email__iexact=identifier)
            )
        except (user_model.DoesNotExist, user_model.MultipleObjectsReturned):
            # If multiple accounts share an email, fall back to exact username match
            user = user_model.objects.filter(username__iexact=identifier).first()
            if user is None:
                return None

        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
