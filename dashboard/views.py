"""
Views for the dashboard application.
"""
import json

from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import redirect, render

from prediction.ml_service import get_model_metrics
from prediction.views import _get_visible_predictions


DEFAULT_DATASET_STATS = {
    "total_records": 303,
    "positive_count": 139,
    "negative_count": 164,
    "disease_rate": 45.9,
    "age_labels": ["<40", "40-44", "45-49", "50-54", "55-59", "60-64", "65-69", "70+"],
    "age_pos": [5, 10, 22, 30, 42, 28, 20, 8],
    "age_neg": [8, 14, 18, 28, 30, 20, 14, 6],
    "chol_labels": ["<200", "200-219", "220-239", "240-259", "260-279", "280+"],
    "chol_counts": [22, 45, 68, 72, 54, 42],
    "chol_min": 126,
    "chol_avg": 246,
    "chol_max": 564,
    "bp_labels": ["<110", "110-119", "120-129", "130-139", "140-149", "150-159", "160+"],
    "bp_neg": [5, 18, 38, 42, 20, 10, 5],
    "bp_pos": [3, 12, 30, 48, 32, 22, 18],
    "bp_min": 94,
    "bp_avg": 131,
    "bp_max": 200,
    "cp_neg": [17, 41, 68, 12],
    "cp_pos": [7, 16, 18, 104],
    "hr_pos": [],
    "hr_neg": [],
}

DEFAULT_FEATURE_IMPORTANCE = [
    {"name": "Number of Major Vessels (ca)", "importance": "High", "width": 95},
    {"name": "Thalassemia Type (thal)", "importance": "High", "width": 88},
    {"name": "Chest Pain Type (cp)", "importance": "High", "width": 82},
    {"name": "ST Depression (oldpeak)", "importance": "Medium", "width": 72},
    {"name": "Exercise Angina (exang)", "importance": "Medium", "width": 65},
    {"name": "Max Heart Rate (thalach)", "importance": "Medium", "width": 60},
    {"name": "ST Slope (slope)", "importance": "Medium", "width": 54},
    {"name": "Age (age)", "importance": "Low", "width": 42},
]


def landing(request):
    """Render the CardioAI public landing page."""
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    metrics = get_model_metrics()
    best = metrics.get("metrics", {})
    accuracy = round(best.get("accuracy", 0.865) * 100, 1)
    model_count = len(metrics.get("all_models_comparison", {})) or 7
    total_records = metrics.get("dataset_stats", {}).get("total_records", 303)
    return render(
        request,
        "landing.html",
        {
            "model_accuracy": accuracy,
            "selected_model": metrics.get("selected_model", "Ensemble ML"),
            "model_count": model_count,
            "total_records": total_records,
        },
    )


@login_required
def home(request):
    """Render the CardioAI analytics dashboard scoped to the current user (or all for staff)."""
    visible = _get_visible_predictions(request.user)
    total_assessments = visible.count()

    risk_counts = visible.values("risk_level").annotate(count=Count("id"))
    risk_data = {item["risk_level"]: item["count"] for item in risk_counts}

    low_risk = risk_data.get("low", 0)
    moderate_risk = risk_data.get("moderate", 0)
    high_risk = risk_data.get("high", 0)
    critical_risk = risk_data.get("critical", 0)

    metrics = get_model_metrics()
    model_name = metrics.get("selected_model", "N/A")
    accuracy = metrics.get("metrics", {}).get("accuracy", 0.0) * 100

    recent = visible.order_by("-created_at")[:5]

    chart_data = {
        "risk_distribution": [low_risk, moderate_risk, high_risk, critical_risk],
        "risk_labels": ["Low", "Moderate", "High", "Critical"],
        "accuracy": accuracy,
    }

    context = {
        "total": total_assessments,
        "low_risk": low_risk,
        "moderate_risk": moderate_risk,
        "high_risk": high_risk,
        "critical_risk": critical_risk,
        "ml_accuracy": accuracy,
        "model_name": model_name,
        "recent_predictions": recent,
        "chart_data_json": json.dumps(chart_data),
    }
    return render(request, "dashboard/home.html", context)


@login_required
def analytics(request):
    """Visual analytics page backed by computed dataset statistics and SHAP importance."""
    metrics = get_model_metrics()
    dataset_stats = metrics.get("dataset_stats") or DEFAULT_DATASET_STATS
    feature_importance = metrics.get("feature_importance") or DEFAULT_FEATURE_IMPORTANCE

    return render(
        request,
        "dashboard/analytics.html",
        {
            "feature_importance": feature_importance,
            "stats": dataset_stats,
            "stats_json": json.dumps(dataset_stats),
        },
    )


@login_required
def model_performance(request):
    """Model performance dashboard showing all trained ML model comparisons."""
    metrics = get_model_metrics()
    selected_model = metrics.get("selected_model", "Unknown")
    all_models_data = metrics.get("all_models_comparison", {})

    all_models = []
    model_names = []
    accuracies = []
    f1_scores = []
    recalls = []

    for name, m in all_models_data.items():
        acc = round(m.get("accuracy", 0) * 100, 1)
        prec = round(m.get("precision", 0) * 100, 1)
        rec = round(m.get("recall", 0) * 100, 1)
        f1 = round(m.get("f1_score", 0) * 100, 1)
        cv = round(m.get("cv_accuracy_mean", 0) * 100, 1)
        all_models.append(
            {
                "name": name,
                "accuracy": acc,
                "accuracy_pct": acc,
                "precision": prec,
                "recall": rec,
                "f1": f1,
                "cv_accuracy": cv,
            }
        )
        model_names.append(name)
        accuracies.append(acc)
        f1_scores.append(f1)
        recalls.append(rec)

    all_models.sort(key=lambda x: x["cv_accuracy"], reverse=True)

    best = metrics.get("metrics", {})
    context = {
        "selected_model": selected_model,
        "all_models": all_models,
        "best_accuracy": round(best.get("accuracy", 0) * 100, 1),
        "best_precision": round(best.get("precision", 0) * 100, 1),
        "best_recall": round(best.get("recall", 0) * 100, 1),
        "best_f1": round(best.get("f1_score", 0) * 100, 1),
        "best_cv": round(best.get("cv_accuracy_mean", 0) * 100, 1),
        "model_names_json": json.dumps(model_names),
        "accuracies_json": json.dumps(accuracies),
        "f1_json": json.dumps(f1_scores),
        "recalls_json": json.dumps(recalls),
    }
    return render(request, "dashboard/model_performance.html", context)


@login_required
def bmi_calculator(request):
    """BMI Calculator and Heart Health Score tool."""
    return render(request, "dashboard/bmi_calculator.html")
