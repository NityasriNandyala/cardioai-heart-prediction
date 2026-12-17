"""
Views for the accounts application.
"""
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.shortcuts import redirect, render

from .forms import LoginForm, ProfileUpdateForm, RegistrationForm, StyledPasswordChangeForm
from .models import UserActivityLog, UserProfile


def _log_activity(user, action, details="", request=None):
    """Helper to record user activity."""
    ip = None
    if request:
        x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        ip = x_forwarded_for.split(",")[0].strip() if x_forwarded_for else request.META.get("REMOTE_ADDR")
    UserActivityLog.objects.create(user=user, action=action, details=details, ip_address=ip)


class CardioLoginView(LoginView):
    """Login view for existing CardioAI users with activity logging."""

    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        _log_activity(self.request.user, "Signed In", "Account login succeeded", self.request)
        messages.success(
            self.request,
            f"Welcome back, {self.request.user.first_name or self.request.user.username}!",
        )
        return response


class CardioPasswordChangeView(PasswordChangeView):
    """Password change view with CardioAI styling and activity logging."""

    template_name = "accounts/password_change.html"
    form_class = StyledPasswordChangeForm
    success_url = "/account/profile/"

    def form_valid(self, form):
        response = super().form_valid(form)
        _log_activity(self.request.user, "Changed Password", "Security credentials updated", self.request)
        messages.success(self.request, "Your password has been updated.")
        return response


def register(request):
    """Sign up view for new users."""
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        _log_activity(user, "Registered", "New account created", request)
        messages.success(
            request,
            f"Welcome to CardioAI, {user.first_name or user.username}! Your account is ready.",
        )
        return redirect("dashboard:home")
    return render(request, "accounts/register.html", {"form": form})


@login_required
def profile(request):
    """User profile view – update personal and organization info."""
    profile_obj, _ = UserProfile.objects.get_or_create(user=request.user)
    form = ProfileUpdateForm(request.POST or None, instance=profile_obj, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        _log_activity(request.user, "Updated Profile", "", request)
        messages.success(request, "Profile updated successfully.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {"form": form})


@login_required
def activity_log(request):
    """View the user's activity log."""
    logs = UserActivityLog.objects.filter(user=request.user)[:50]
    return render(request, "accounts/activity_log.html", {"logs": logs})
