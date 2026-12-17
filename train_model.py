"""
CardioAI - Advanced Machine Learning Pipeline v2.1
Trains 7 ML classifiers on the Cleveland Heart Disease Dataset, selects the best
model by 5-fold cross-validation, computes real dataset & SHAP analytics, and
saves model artifacts + visualizations for real-time inference.
"""
import io
import json
import urllib.request
import warnings
from pathlib import Path

import joblib
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import shap
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

try:
    from xgboost import XGBClassifier

    HAS_XGBOOST = True
except ImportError:
    HAS_XGBOOST = False
    print("[WARN] XGBoost not installed. Skipping.")

try:
    from lightgbm import LGBMClassifier

    HAS_LIGHTGBM = True
except ImportError:
    HAS_LIGHTGBM = False
    print("[WARN] LightGBM not installed. Skipping.")

matplotlib.use("Agg")
warnings.filterwarnings("ignore")

# ─── Paths & Constants ────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
DATASET_PATH = BASE_DIR / "dataset" / "heart.csv"
UCI_CLEVELAND_URL = (
    "https://archive.ics.uci.edu/ml/machine-learning-databases/"
    "heart-disease/processed.cleveland.data"
)
MODEL_DIR = BASE_DIR / "trained_model"
MODEL_PATH = MODEL_DIR / "cardioai_model.joblib"
METRICS_PATH = MODEL_DIR / "metrics.json"
STATIC_IMG_DIR = BASE_DIR / "static" / "charts"

FEATURES = [
    "age", "sex", "cp", "trestbps", "chol", "fbs", "restecg",
    "thalach", "exang", "oldpeak", "slope", "ca", "thal",
]

FEATURE_NAMES_FRIENDLY = {
    "age": "Age",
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


def set_plot_style():
    """Apply a clean seaborn/matplotlib grid style across matplotlib versions."""
    for style_name in ("seaborn-v0_8-whitegrid", "seaborn-whitegrid", "ggplot"):
        if style_name in plt.style.available:
            plt.style.use(style_name)
            return


def create_directories():
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    STATIC_IMG_DIR.mkdir(parents=True, exist_ok=True)
    DATASET_PATH.parent.mkdir(parents=True, exist_ok=True)
    print("[OK] Directories ready.")


def _normalize_uci_encodings(df):
    """Ensure categorical encodings match the 0-based clinical form schema."""
    df = df.copy()
    # cp: original UCI 1..4 -> 0..3
    if df["cp"].min() >= 1 and df["cp"].max() <= 4:
        df["cp"] = df["cp"] - 1

    # slope: original UCI 1..3 -> 0..2
    if df["slope"].min() >= 1 and df["slope"].max() <= 3:
        df["slope"] = df["slope"] - 1

    # thal: original UCI 3,6,7 -> 0,1,2
    unique_thal = set(df["thal"].dropna().astype(int).unique())
    if unique_thal.issubset({3, 6, 7}) or 6 in unique_thal or 7 in unique_thal:
        df["thal"] = df["thal"].astype(int).replace({3: 0, 6: 1, 7: 2})

    df["target"] = (df["target"] > 0).astype(int)
    int_cols = ["age", "sex", "cp", "trestbps", "chol", "fbs", "restecg", "thalach", "exang", "slope", "ca", "thal", "target"]
    for col in int_cols:
        df[col] = df[col].round().astype(int)
    df["oldpeak"] = df["oldpeak"].astype(float)
    return df


def load_and_clean_data():
    """Load dataset/heart.csv or download UCI Cleveland dataset if missing."""
    print("\n[1/5] Loading and Cleaning Dataset...")
    columns = FEATURES + ["target"]

    if not DATASET_PATH.exists():
        print(f"   dataset/heart.csv not found. Downloading from UCI repository...")
        try:
            with urllib.request.urlopen(UCI_CLEVELAND_URL, timeout=30) as resp:
                raw_text = resp.read().decode("utf-8")
            df = pd.read_csv(io.StringIO(raw_text), header=None, names=columns, na_values="?")
            for col in df.columns:
                if df[col].isnull().any():
                    if df[col].nunique() < 10:
                        df[col] = df[col].fillna(df[col].mode()[0])
                    else:
                        df[col] = df[col].fillna(df[col].median())
            df = _normalize_uci_encodings(df)
            df.to_csv(DATASET_PATH, index=False)
            print(f"   [OK] Downloaded and saved normalized dataset -> {DATASET_PATH}")
        except Exception as exc:
            print(f"[ERROR] Failed to download UCI dataset: {exc}")
            return None
    else:
        df = pd.read_csv(DATASET_PATH, na_values="?")
        if list(df.columns) != columns:
            if len(df.columns) == 14:
                # Check if first row was actually headerless numeric data
                try:
                    float(df.columns[0])
                    df = pd.read_csv(DATASET_PATH, header=None, names=columns, na_values="?")
                except ValueError:
                    df.columns = columns
        for col in df.columns:
            if df[col].isnull().any():
                if df[col].nunique() < 10:
                    df[col] = df[col].fillna(df[col].mode()[0])
                else:
                    df[col] = df[col].fillna(df[col].median())
        df = _normalize_uci_encodings(df)

    print(f"   Dataset shape: {df.shape}")
    print(f"   Missing values: {int(df.isnull().sum().sum())}")
    print(f"   Class distribution: {df['target'].value_counts().to_dict()}")

    # Keep a copy of raw clinical values for summary statistics before IQR clipping
    raw_df = df.copy()

    # Outlier Clipping (IQR method) for model training stability
    for feature in ["trestbps", "chol", "thalach", "oldpeak"]:
        q1 = df[feature].quantile(0.25)
        q3 = df[feature].quantile(0.75)
        iqr = q3 - q1
        df[feature] = df[feature].clip(lower=q1 - 1.5 * iqr, upper=q3 + 1.5 * iqr)

    print("[OK] Data cleaning complete.\n")
    return df, raw_df


def compute_dataset_stats(raw_df):
    """Compute genuine exploratory statistics for the analytics dashboard."""
    total_records = int(len(raw_df))
    positive_count = int((raw_df["target"] == 1).sum())
    negative_count = int((raw_df["target"] == 0).sum())
    disease_rate = round((positive_count / total_records) * 100, 1) if total_records else 0.0

    # Age distribution bins
    age_bins = [0, 39, 44, 49, 54, 59, 64, 69, 120]
    age_labels = ["<40", "40-44", "45-49", "50-54", "55-59", "60-64", "65-69", "70+"]
    age_binned = pd.cut(raw_df["age"], bins=age_bins, labels=age_labels)
    age_pos = [int(((age_binned == lbl) & (raw_df["target"] == 1)).sum()) for lbl in age_labels]
    age_neg = [int(((age_binned == lbl) & (raw_df["target"] == 0)).sum()) for lbl in age_labels]

    # Cholesterol bins
    chol_bins = [0, 199, 219, 239, 259, 279, 1000]
    chol_labels = ["<200", "200-219", "220-239", "240-259", "260-279", "280+"]
    chol_binned = pd.cut(raw_df["chol"], bins=chol_bins, labels=chol_labels)
    chol_counts = [int((chol_binned == lbl).sum()) for lbl in chol_labels]

    # Blood pressure bins
    bp_bins = [0, 109, 119, 129, 139, 149, 159, 300]
    bp_labels = ["<110", "110-119", "120-129", "130-139", "140-149", "150-159", "160+"]
    bp_binned = pd.cut(raw_df["trestbps"], bins=bp_bins, labels=bp_labels)
    bp_neg = [int(((bp_binned == lbl) & (raw_df["target"] == 0)).sum()) for lbl in bp_labels]
    bp_pos = [int(((bp_binned == lbl) & (raw_df["target"] == 1)).sum()) for lbl in bp_labels]

    # Chest pain counts (0..3)
    cp_neg = [int(((raw_df["cp"] == idx) & (raw_df["target"] == 0)).sum()) for idx in range(4)]
    cp_pos = [int(((raw_df["cp"] == idx) & (raw_df["target"] == 1)).sum()) for idx in range(4)]

    # Age vs Max Heart Rate scatter points (sampled/all)
    hr_pos = [
        {"x": int(r["age"]), "y": int(r["thalach"])}
        for _, r in raw_df[raw_df["target"] == 1][["age", "thalach"]].iterrows()
    ]
    hr_neg = [
        {"x": int(r["age"]), "y": int(r["thalach"])}
        for _, r in raw_df[raw_df["target"] == 0][["age", "thalach"]].iterrows()
    ]

    return {
        "total_records": total_records,
        "positive_count": positive_count,
        "negative_count": negative_count,
        "disease_rate": disease_rate,
        "age_labels": age_labels,
        "age_pos": age_pos,
        "age_neg": age_neg,
        "chol_labels": chol_labels,
        "chol_counts": chol_counts,
        "chol_min": int(raw_df["chol"].min()),
        "chol_avg": int(round(raw_df["chol"].mean())),
        "chol_max": int(raw_df["chol"].max()),
        "bp_labels": bp_labels,
        "bp_neg": bp_neg,
        "bp_pos": bp_pos,
        "bp_min": int(raw_df["trestbps"].min()),
        "bp_avg": int(round(raw_df["trestbps"].mean())),
        "bp_max": int(raw_df["trestbps"].max()),
        "cp_neg": cp_neg,
        "cp_pos": cp_pos,
        "hr_pos": hr_pos,
        "hr_neg": hr_neg,
    }


def generate_eda_plots(df):
    """Generate Exploratory Data Analysis charts and save them."""
    print("[2/5] Generating EDA Visualizations...")
    set_plot_style()

    plt.figure(figsize=(12, 9))
    correlation = df.corr()
    mask = np.triu(np.ones_like(correlation, dtype=bool))
    sns.heatmap(
        correlation,
        mask=mask,
        annot=True,
        fmt=".2f",
        linewidths=0.5,
        cmap="RdYlGn",
        center=0,
        vmin=-1,
        vmax=1,
        square=True,
        cbar_kws={"shrink": 0.8},
    )
    plt.title(
        "Feature Correlation Matrix — Cleveland Heart Disease Dataset",
        fontsize=14,
        fontweight="bold",
        pad=20,
    )
    plt.tight_layout()
    plt.savefig(STATIC_IMG_DIR / "correlation_heatmap.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("   [OK] Correlation heatmap saved.")

    fig, axes = plt.subplots(3, 4, figsize=(16, 12))
    axes = axes.flatten()
    colors_no_disease = "#10B981"
    colors_disease = "#EF4444"

    for i, feature in enumerate(FEATURES[:12]):
        ax = axes[i]
        df_no = df[df["target"] == 0][feature]
        df_yes = df[df["target"] == 1][feature]

        if df[feature].nunique() < 8:
            counts = df.groupby([feature, "target"]).size().unstack(fill_value=0)
            counts.plot(
                kind="bar",
                ax=ax,
                color=[colors_no_disease, colors_disease],
                edgecolor="none",
                alpha=0.85,
                width=0.7,
            )
            ax.legend(["No Disease", "Heart Disease"], fontsize=8)
        else:
            df_no.plot.kde(ax=ax, color=colors_no_disease, label="No Disease", linewidth=2)
            df_yes.plot.kde(ax=ax, color=colors_disease, label="Heart Disease", linewidth=2)
            ax.legend(fontsize=8)

        ax.set_title(FEATURE_NAMES_FRIENDLY.get(feature, feature), fontweight="bold", fontsize=10)
        ax.set_xlabel("")
        ax.grid(True, alpha=0.3)

    plt.suptitle("Feature Distributions by Heart Disease Status", fontsize=14, fontweight="bold", y=1.01)
    plt.tight_layout()
    plt.savefig(STATIC_IMG_DIR / "feature_distributions.png", dpi=130, bbox_inches="tight")
    plt.close()
    print("   [OK] Feature distributions saved.\n")


def train_and_compare_models(X_train, y_train, X_test, y_test):
    """Train and compare multiple ML models, returning pipelines and metrics."""
    print("[3/5] Training & Comparing ML Models...")

    models = {
        "Logistic Regression": LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42),
        "Random Forest": RandomForestClassifier(n_estimators=200, max_depth=8, class_weight="balanced", random_state=42),
        "Decision Tree": DecisionTreeClassifier(max_depth=6, class_weight="balanced", random_state=42),
        "K-Nearest Neighbors": KNeighborsClassifier(n_neighbors=7),
        "Support Vector Machine": SVC(probability=True, class_weight="balanced", random_state=42),
    }
    if HAS_XGBOOST:
        models["XGBoost"] = XGBClassifier(
            n_estimators=150,
            max_depth=4,
            learning_rate=0.08,
            eval_metric="logloss",
            random_state=42,
            verbosity=0,
        )
    if HAS_LIGHTGBM:
        models["LightGBM"] = LGBMClassifier(
            n_estimators=150,
            max_depth=4,
            learning_rate=0.08,
            random_state=42,
            verbose=-1,
        )

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    best_name = ""
    best_score = -1.0
    best_pipeline = None
    all_metrics = {}
    fitted_pipelines = {}

    for name, clf in models.items():
        print(f"   Training {name}...", end=" ", flush=True)
        pipeline = Pipeline([("scaler", StandardScaler()), ("classifier", clf)])
        pipeline.fit(X_train, y_train)

        y_pred = pipeline.predict(X_test)
        y_prob = pipeline.predict_proba(X_test)[:, 1]
        cv_scores = cross_val_score(pipeline, X_train, y_train, cv=cv, scoring="accuracy")

        m = {
            "accuracy": float(accuracy_score(y_test, y_pred)),
            "precision": float(precision_score(y_test, y_pred, zero_division=0)),
            "recall": float(recall_score(y_test, y_pred, zero_division=0)),
            "f1_score": float(f1_score(y_test, y_pred, zero_division=0)),
            "roc_auc": float(roc_auc_score(y_test, y_prob)),
            "cv_accuracy_mean": float(cv_scores.mean()),
        }
        all_metrics[name] = m
        fitted_pipelines[name] = pipeline
        print(f"Acc={m['accuracy']:.4f} | AUC={m['roc_auc']:.4f} | CV={m['cv_accuracy_mean']:.4f}")

        if m["cv_accuracy_mean"] > best_score:
            best_score = m["cv_accuracy_mean"]
            best_pipeline = pipeline
            best_name = name

    print(f"\n   [BEST] -> {best_name} (CV Accuracy: {best_score:.4f})")
    return best_name, best_pipeline, fitted_pipelines, all_metrics


def generate_evaluation_plots(best_pipeline, best_name, fitted_pipelines, all_metrics, X_test, y_test):
    """Generate ROC curves for all models, confusion matrix, and bar comparison."""
    print("[4/5] Generating Evaluation Plots...")
    set_plot_style()

    plt.figure(figsize=(9, 7))
    colors_palette = ["#4F46E5", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6", "#06B6D4", "#F97316"]
    for idx, (name, pipe) in enumerate(fitted_pipelines.items()):
        y_prob = pipe.predict_proba(X_test)[:, 1]
        fpr, tpr, _ = roc_curve(y_test, y_prob)
        auc_val = roc_auc_score(y_test, y_prob)
        is_best = name == best_name
        plt.plot(
            fpr,
            tpr,
            color=colors_palette[idx % len(colors_palette)],
            linewidth=3.0 if is_best else 1.6,
            alpha=1.0 if is_best else 0.75,
            label=f"{name} (AUC = {auc_val:.3f})" + (" ★ Best" if is_best else ""),
        )

    plt.plot([0, 1], [0, 1], "k--", linewidth=1, alpha=0.5, label="Random Classifier")
    plt.xlim([0.0, 1.0])
    plt.ylim([0.0, 1.05])
    plt.xlabel("False Positive Rate", fontsize=12)
    plt.ylabel("True Positive Rate (Sensitivity)", fontsize=12)
    plt.title(f"ROC Curves — ML Model Comparison\nBest Model: {best_name}", fontsize=13, fontweight="bold")
    plt.legend(loc="lower right", fontsize=9)
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(STATIC_IMG_DIR / "roc_curves.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("   [OK] ROC curves saved.")

    # Confusion Matrix (use unscaled X_test since best_pipeline scales internally)
    y_pred = best_pipeline.predict(X_test)
    cm = confusion_matrix(y_test, y_pred)

    plt.figure(figsize=(7, 6))
    sns.heatmap(
        cm,
        annot=True,
        fmt="d",
        cmap="Blues",
        xticklabels=["No Disease", "Heart Disease"],
        yticklabels=["No Disease", "Heart Disease"],
        linewidths=0.5,
        cbar_kws={"label": "Count"},
        annot_kws={"size": 16, "weight": "bold"},
    )
    plt.title(f"Confusion Matrix — {best_name}", fontsize=13, fontweight="bold", pad=15)
    plt.ylabel("Actual Label", fontsize=12)
    plt.xlabel("Predicted Label", fontsize=12)
    plt.tight_layout()
    plt.savefig(STATIC_IMG_DIR / "confusion_matrix.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("   [OK] Confusion matrix saved.")

    # Model Comparison Bar Chart
    names = list(all_metrics.keys())
    accuracies = [all_metrics[n]["accuracy"] * 100 for n in names]
    f1s = [all_metrics[n]["f1_score"] * 100 for n in names]

    x = np.arange(len(names))
    width = 0.35

    fig, ax = plt.subplots(figsize=(12, 6))
    bars1 = ax.bar(x - width / 2, accuracies, width, label="Accuracy (%)", color="#4F46E5", alpha=0.85)
    bars2 = ax.bar(x + width / 2, f1s, width, label="F1 Score (%)", color="#10B981", alpha=0.85)

    ax.set_xlabel("Model", fontsize=12)
    ax.set_ylabel("Score (%)", fontsize=12)
    ax.set_title("ML Model Comparison — Accuracy & F1 Score", fontsize=13, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=15, ha="right")
    ax.legend(fontsize=11)
    ax.set_ylim(0, 110)
    ax.grid(True, alpha=0.3, axis="y")

    for bar in bars1:
        ax.annotate(
            f"{bar.get_height():.1f}%",
            xy=(bar.get_x() + bar.get_width() / 2, bar.get_height()),
            xytext=(0, 3),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=9,
        )
    for bar in bars2:
        ax.annotate(
            f"{bar.get_height():.1f}%",
            xy=(bar.get_x() + bar.get_width() / 2, bar.get_height()),
            xytext=(0, 3),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=9,
        )

    plt.tight_layout()
    plt.savefig(STATIC_IMG_DIR / "model_comparison.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("   [OK] Model comparison chart saved.\n")


def _extract_positive_shap_matrix(shap_values, positive_index=1):
    """Normalize SHAP output across versions into shape (n_samples, n_features)."""
    if isinstance(shap_values, list):
        return np.asarray(shap_values[positive_index])
    arr = np.asarray(shap_values)
    if arr.ndim == 3:
        return arr[:, :, positive_index]
    return arr


def generate_shap_explanations(best_pipeline, best_name, X_train, X_test):
    """Generate SHAP summary plot and compute global feature importance rankings."""
    print("[5/5] Generating SHAP Explainability Plots...")
    scaler = best_pipeline.named_steps["scaler"]
    clf = best_pipeline.named_steps["classifier"]
    X_train_scaled = scaler.transform(X_train)
    X_test_scaled = scaler.transform(X_test)
    X_test_df = pd.DataFrame(X_test_scaled, columns=FEATURES)

    feature_importance = []
    try:
        if best_name in ["Random Forest", "Decision Tree", "XGBoost", "LightGBM"]:
            explainer = shap.TreeExplainer(clf)
            shap_values = explainer.shap_values(X_test_scaled)
            X_plot_df = X_test_df
        elif hasattr(clf, "coef_"):
            explainer = shap.LinearExplainer(clf, X_train_scaled)
            shap_values = explainer.shap_values(X_test_scaled)
            X_plot_df = X_test_df
        else:
            background = shap.sample(X_train_scaled, min(25, len(X_train_scaled)), random_state=42)
            X_eval_subset = X_test_scaled[:30]
            explainer = shap.KernelExplainer(clf.predict_proba, background)
            shap_values = explainer.shap_values(X_eval_subset, nsamples=60)
            X_plot_df = X_test_df.iloc[:len(X_eval_subset)]

        vals = _extract_positive_shap_matrix(shap_values, positive_index=1)

        plt.figure(figsize=(10, 8))
        shap.summary_plot(vals, X_plot_df, feature_names=FEATURES, show=False, color_bar_label="Feature Value")
        plt.title(f"SHAP Feature Importance — {best_name}", fontsize=13, fontweight="bold", pad=15)
        plt.tight_layout()
        plt.savefig(STATIC_IMG_DIR / "shap_summary.png", dpi=150, bbox_inches="tight")
        plt.close()
        print("   [OK] SHAP summary plot saved.")

        mean_abs = np.mean(np.abs(vals), axis=0)
        max_val = float(np.max(mean_abs)) if len(mean_abs) and np.max(mean_abs) > 0 else 1.0
        ranked = sorted(zip(FEATURES, mean_abs), key=lambda item: item[1], reverse=True)
        for feat, val in ranked[:10]:
            pct = int(round((float(val) / max_val) * 100))
            level = "High" if pct >= 70 else ("Medium" if pct >= 40 else "Low")
            feature_importance.append(
                {
                    "feature": feat,
                    "name": f"{FEATURE_NAMES_FRIENDLY.get(feat, feat)} ({feat})",
                    "importance": level,
                    "width": max(12, pct),
                    "mean_abs_shap": round(float(val), 4),
                }
            )
    except Exception as exc:
        print(f"   [WARN] SHAP plot failed: {exc}")

    return feature_importance


def main():
    print("=" * 60)
    print("  CardioAI ML Training Pipeline v2.1")
    print("=" * 60)

    create_directories()

    loaded = load_and_clean_data()
    if loaded is None:
        return
    df, raw_df = loaded

    dataset_stats = compute_dataset_stats(raw_df)
    generate_eda_plots(df)

    X = df[FEATURES]
    y = df["target"]
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )
    print(f"   Train: {len(X_train)} | Test: {len(X_test)}\n")

    best_name, best_pipeline, fitted_pipelines, all_metrics = train_and_compare_models(
        X_train, y_train, X_test, y_test
    )

    generate_evaluation_plots(best_pipeline, best_name, fitted_pipelines, all_metrics, X_test, y_test)
    feature_importance = generate_shap_explanations(best_pipeline, best_name, X_train, X_test)

    # Save scaled background sample for KernelExplainer fallback
    X_train_scaled = best_pipeline.named_steps["scaler"].transform(X_train)
    model_data = {
        "model": best_pipeline,
        "model_name": best_name,
        "pipelines": fitted_pipelines,
        "features": FEATURES,
        "explainer_data": X_train_scaled[:100],
    }
    joblib.dump(model_data, MODEL_PATH)
    print(f"\n[OK] Model saved -> {MODEL_PATH}")

    metrics_data = {
        "selected_model": best_name,
        "metrics": all_metrics[best_name],
        "all_models_comparison": all_metrics,
        "dataset_stats": dataset_stats,
        "feature_importance": feature_importance,
    }
    with open(METRICS_PATH, "w", encoding="utf-8") as f:
        json.dump(metrics_data, f, indent=4)
    print(f"[OK] Metrics saved -> {METRICS_PATH}")

    print("\n" + "=" * 60)
    print("  [OK] Pipeline Complete!")
    print(f"  Best Model: {best_name}")
    print(f"  Accuracy:   {all_metrics[best_name]['accuracy']*100:.2f}%")
    print(f"  F1 Score:   {all_metrics[best_name]['f1_score']*100:.2f}%")
    print(f"  ROC-AUC:    {all_metrics[best_name]['roc_auc']:.4f}")
    print("=" * 60)


if __name__ == "__main__":
    main()
