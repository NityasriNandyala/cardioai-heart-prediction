"""
CardioAI - Machine Learning service for real-time heart disease prediction,
multi-model consensus, and Explainable AI (SHAP) insights.
"""
import json
from pathlib import Path
from threading import Lock

import joblib
import numpy as np
import pandas as pd
import shap
from django.conf import settings

FEATURES = [
    "age", "sex", "cp", "trestbps", "chol", "fbs", "restecg",
    "thalach", "exang", "oldpeak", "slope", "ca", "thal",
]

FEATURE_NAMES_FRIENDLY = {
    "age": "Patient Age",
    "sex": "Gender",
    "cp": "Chest Pain Type",
    "trestbps": "Resting BP",
    "chol": "Cholesterol",
    "fbs": "Fasting Blood Sugar",
    "restecg": "Resting ECG",
    "thalach": "Max Heart Rate",
    "exang": "Exercise Angina",
    "oldpeak": "ST Depression",
    "slope": "ST Slope",
    "ca": "Major Vessels",
    "thal": "Thalassemia",
}

_artifact = None
_artifact_lock = Lock()


def clear_artifact_cache():
    """Clear the cached ML artifact (useful for testing or model reloads)."""
    global _artifact
    with _artifact_lock:
        _artifact = None


def load_artifact():
    """Load the trained model artifact with thread safety."""
    global _artifact
    if _artifact is None:
        with _artifact_lock:
            if _artifact is None:
                path = Path(settings.ML_MODEL_PATH)
                if not path.exists():
                    raise FileNotFoundError(
                        f"Trained model not found at {path}. Please run: python train_model.py"
                    )
                _artifact = joblib.load(path)
    return _artifact


def get_available_models():
    """Return list of trained model names available for inference."""
    try:
        artifact = load_artifact()
    except FileNotFoundError:
        return []
    pipelines = artifact.get("pipelines", {})
    if pipelines:
        return list(pipelines.keys())
    name = artifact.get("model_name")
    return [name] if name else []


def get_health_score(probability):
    """Calculate a heart health score (0-100) from disease probability."""
    score = round(100 - (float(probability) * 100))
    return max(0, min(100, int(score)))


def get_risk_level(probability):
    """Determine clinical risk category from disease probability."""
    if probability >= 0.85:
        return "critical"
    if probability >= 0.60:
        return "high"
    if probability >= 0.35:
        return "moderate"
    return "low"


def _extract_single_row_shap(shap_vals, positive_index=1):
    """Normalize SHAP output across SHAP versions into a 1D array of feature impacts."""
    if isinstance(shap_vals, list):
        arr = np.asarray(shap_vals[positive_index])
        return arr[0] if arr.ndim > 1 else arr
    arr = np.asarray(shap_vals)
    if arr.ndim == 3:
        return arr[0, :, positive_index]
    if arr.ndim == 2:
        return arr[0]
    return arr


def _compute_shap_factors(pipeline, model_name, df, artifact, positive_index):
    """Compute top 5 SHAP feature contributions for a single patient DataFrame."""
    clf = pipeline.named_steps["classifier"]
    scaler = pipeline.named_steps.get("scaler")
    X_eval = scaler.transform(df) if scaler is not None else df.values

    if model_name in ["Random Forest", "Decision Tree", "XGBoost", "LightGBM"]:
        explainer = shap.TreeExplainer(clf)
        shap_vals = explainer.shap_values(X_eval)
    elif hasattr(clf, "coef_"):
        bg_data = artifact.get("explainer_data")
        if bg_data is not None:
            explainer = shap.LinearExplainer(clf, bg_data)
            shap_vals = explainer.shap_values(X_eval)
        else:
            shap_vals = None
    else:
        bg_data = artifact.get("explainer_data")
        if bg_data is not None:
            bg_summary = bg_data[:30]
            explainer = shap.KernelExplainer(clf.predict_proba, bg_summary)
            shap_vals = explainer.shap_values(X_eval, nsamples=60)
        else:
            shap_vals = None

    if shap_vals is None:
        return []

    vals = _extract_single_row_shap(shap_vals, positive_index=positive_index)
    feature_impacts = []
    for i, feature in enumerate(FEATURES):
        impact = float(vals[i])
        if abs(impact) > 0.005:
            feature_impacts.append(
                {
                    "feature": feature,
                    "friendly_name": FEATURE_NAMES_FRIENDLY.get(feature, feature),
                    "value": float(df[feature].iloc[0]),
                    "impact": round(impact, 4),
                }
            )

    feature_impacts.sort(key=lambda item: abs(item["impact"]), reverse=True)
    top = feature_impacts[:5]
    if top:
        max_abs = max(abs(item["impact"]) for item in top) or 1.0
        for item in top:
            item["bar_width"] = max(10, min(100, int(round((abs(item["impact"]) / max_abs) * 100))))
            item["direction"] = "increased" if item["impact"] > 0 else "decreased"
    return top


def predict(features_dict, model_choice=None):
    """
    Run ML inference on a dictionary of 13 clinical features.
    Returns prediction, probability, risk_level, health_score, SHAP factors,
    and multi-model ensemble consensus.
    """
    artifact = load_artifact()
    pipelines = artifact.get("pipelines", {})

    if model_choice and model_choice != "auto" and model_choice in pipelines:
        pipeline = pipelines[model_choice]
        model_name = model_choice
    else:
        pipeline = artifact["model"]
        model_name = artifact.get("model_name", "CardioAI Model")

    row_data = {feature: [float(features_dict.get(feature, 0))] for feature in FEATURES}
    df = pd.DataFrame(row_data, columns=FEATURES)

    clf = pipeline.named_steps["classifier"]
    positive_index = 1
    if hasattr(clf, "classes_"):
        classes = list(clf.classes_)
        if 1 in classes:
            positive_index = classes.index(1)

    probabilities = pipeline.predict_proba(df)[0]
    probability = float(probabilities[positive_index])
    prediction = bool(pipeline.predict(df)[0])

    risk_level = get_risk_level(probability)
    health_score = get_health_score(probability)

    # Multi-model consensus across all trained models
    consensus = []
    if pipelines:
        for name, pipe in pipelines.items():
            try:
                p_clf = pipe.named_steps["classifier"]
                pos_idx = 1
                if hasattr(p_clf, "classes_") and 1 in list(p_clf.classes_):
                    pos_idx = list(p_clf.classes_).index(1)
                prob = float(pipe.predict_proba(df)[0][pos_idx])
                consensus.append(
                    {
                        "model": name,
                        "probability": round(prob * 100, 1),
                        "positive": bool(prob >= 0.5),
                    }
                )
            except Exception:
                continue

    try:
        top_factors = _compute_shap_factors(pipeline, model_name, df, artifact, positive_index)
        shap_explanation = {"top_factors": top_factors}
    except Exception as exc:
        print(f"Failed to generate SHAP explanation: {exc}")
        top_factors = []
        shap_explanation = {"error": "Explanation unavailable"}

    return {
        "positive": prediction,
        "probability": probability,
        "risk_level": risk_level,
        "health_score": health_score,
        "shap_explanation": json.dumps(shap_explanation),
        "top_factors": top_factors,
        "consensus": consensus,
        "model_name": model_name,
    }


def get_model_metrics():
    """Return performance metrics and dataset stats from metrics.json."""
    path = Path(settings.ML_METRICS_PATH)
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}
