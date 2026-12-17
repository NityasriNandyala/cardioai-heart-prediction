from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from prediction.models import PredictionHistory


class DashboardPageTests(TestCase):
    def test_landing_and_healthz_accessible_without_login(self):
        landing = self.client.get(reverse("dashboard:landing"))
        self.assertEqual(landing.status_code, 200)
        self.assertContains(landing, "CardioAI")

        healthz = self.client.get(reverse("healthz"))
        self.assertEqual(healthz.status_code, 200)
        self.assertEqual(healthz.json()["status"], "ok")

    def test_dashboard_requires_authentication(self):
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.status_code, 302)

    def test_authenticated_dashboard_pages_render(self):
        user = get_user_model().objects.create_user(
            username="dashboard-user", password="Secure-Password-920!"
        )
        self.client.force_login(user)

        for url_name in (
            "dashboard:home",
            "dashboard:analytics",
            "dashboard:model_performance",
            "dashboard:bmi_calculator",
        ):
            resp = self.client.get(reverse(url_name))
            self.assertEqual(resp.status_code, 200, f"Failed rendering {url_name}")

    def test_user_and_staff_scoping_on_dashboard(self):
        owner = get_user_model().objects.create_user(
            username="record-owner", password="Secure-Password-920!"
        )
        other = get_user_model().objects.create_user(
            username="other-user", password="Secure-Password-920!"
        )
        staff = get_user_model().objects.create_user(
            username="staff-user", password="Secure-Password-920!", is_staff=True
        )
        record = PredictionHistory.objects.create(
            user=owner,
            age=60,
            sex=1,
            cp=1,
            trestbps=130,
            chol=250,
            fbs=0,
            restecg=0,
            thalach=140,
            exang=1,
            oldpeak=1.5,
            slope=2,
            ca=1,
            thal=2,
            predicted_disease=True,
            risk_probability=0.8,
            risk_level="high",
            health_score=20,
            model_name="Test",
        )

        self.client.force_login(other)
        other_resp = self.client.get(reverse("dashboard:home"))
        self.assertEqual(other_resp.context["total"], 0)

        self.client.force_login(staff)
        staff_resp = self.client.get(reverse("dashboard:home"))
        self.assertEqual(staff_resp.context["total"], 1)
        self.assertEqual(staff_resp.context["high_risk"], 1)
        self.assertEqual(self.client.get(reverse("prediction:result", args=[record.pk])).status_code, 200)
