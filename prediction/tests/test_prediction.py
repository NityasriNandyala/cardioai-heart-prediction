import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from prediction.forms import PatientPredictionForm
from prediction.ml_service import predict
from prediction.models import PredictionHistory

VALID_DATA = {
    "age": 54,
    "sex": 1,
    "cp": 1,
    "trestbps": 130,
    "chol": 246,
    "fbs": 0,
    "restecg": 0,
    "thalach": 150,
    "exang": 0,
    "oldpeak": 1.2,
    "slope": 1,
    "ca": 0,
    "thal": 0,
}


class PredictionFormTests(TestCase):
    def test_accepts_valid_normalized_feature_values(self):
        form = PatientPredictionForm(data=VALID_DATA)
        self.assertTrue(form.is_valid(), form.errors)

    def test_rejects_out_of_range_measurements(self):
        form = PatientPredictionForm(data={**VALID_DATA, "age": 150, "chol": 1000})
        self.assertFalse(form.is_valid())
        self.assertIn("age", form.errors)
        self.assertIn("chol", form.errors)

    def test_rejects_invalid_thal_and_cp_codes(self):
        form = PatientPredictionForm(data={**VALID_DATA, "cp": 5, "thal": 7})
        self.assertFalse(form.is_valid())
        self.assertIn("cp", form.errors)
        self.assertIn("thal", form.errors)


class PredictionViewAndMLTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="clinician", password="test-password-8271"
        )
        self.client.force_login(self.user)

    def test_realtime_ml_service_and_api_endpoint(self):
        ml_res = predict(VALID_DATA)
        self.assertIn("probability", ml_res)
        self.assertIn("health_score", ml_res)
        self.assertIn("risk_level", ml_res)
        self.assertTrue(0.0 <= ml_res["probability"] <= 1.0)
        self.assertTrue(len(ml_res["consensus"]) >= 5)

        response = self.client.post(
            reverse("prediction:realtime_api"),
            data=json.dumps(VALID_DATA),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertIn("risk_level", payload)
        self.assertIn("top_factors", payload)

    def test_realtime_api_rejects_invalid_input(self):
        response = self.client.post(
            reverse("prediction:realtime_api"),
            data=json.dumps({**VALID_DATA, "age": 999}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])

    def test_prediction_is_saved_and_result_shown(self):
        mocked = {
            "positive": True,
            "probability": 0.82,
            "risk_level": "high",
            "health_score": 18,
            "shap_explanation": json.dumps({"top_factors": [{"feature": "cp", "value": 3, "impact": 0.25}]}),
            "model_name": "Test Model",
        }
        with patch("prediction.views.predict", return_value=mocked):
            response = self.client.post(reverse("prediction:create"), VALID_DATA)
        record = PredictionHistory.objects.get(user=self.user)
        self.assertRedirects(response, reverse("prediction:result", args=[record.pk]))
        self.assertTrue(record.predicted_disease)
        self.assertEqual(record.risk_level, "high")
        self.assertEqual(record.health_score, 18)

    def test_users_cannot_open_another_users_result_or_reports(self):
        other = get_user_model().objects.create_user(
            username="another", password="test-password-8271"
        )
        record = PredictionHistory.objects.create(
            user=other,
            **VALID_DATA,
            predicted_disease=False,
            risk_probability=0.12,
            risk_level="low",
            health_score=88,
            model_name="Test",
        )
        self.assertEqual(self.client.get(reverse("prediction:result", args=[record.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("prediction:report", args=[record.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("prediction:export_csv", args=[record.pk])).status_code, 404)

    def test_pdf_and_csv_exports(self):
        record = PredictionHistory.objects.create(
            user=self.user,
            **VALID_DATA,
            predicted_disease=False,
            risk_probability=0.12,
            risk_level="low",
            health_score=88,
            model_name="Test",
        )
        pdf_resp = self.client.get(reverse("prediction:report", args=[record.pk]))
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp["Content-Type"], "application/pdf")

        csv_resp = self.client.get(reverse("prediction:export_csv", args=[record.pk]))
        self.assertEqual(csv_resp.status_code, 200)
        self.assertEqual(csv_resp["Content-Type"], "text/csv")
        self.assertIn(b"Assessment ID", csv_resp.content)

    def test_result_page_shows_risk_percentage_and_shap(self):
        record = PredictionHistory.objects.create(
            user=self.user,
            **VALID_DATA,
            predicted_disease=True,
            risk_probability=0.82,
            risk_level="high",
            health_score=18,
            shap_explanation=json.dumps({"top_factors": [{"feature": "thal", "value": 2, "impact": 0.32}]}),
            model_name="Test",
        )
        response = self.client.get(reverse("prediction:result", args=[record.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "82.0%")
        self.assertContains(response, "HIGH RISK DETECTED")
        self.assertContains(response, "Thalassemia")

    def test_prediction_form_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse("prediction:create"))
        self.assertRedirects(
            response, f"{reverse('accounts:login')}?next={reverse('prediction:create')}"
        )
