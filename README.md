# ❤️ CardioAI — Real-Time Heart Disease Prediction Platform By Using ML

CardioAI is a full-stack, production-ready healthcare web application built with Django and an ensemble of 7 Machine Learning models. It provides **real-time heart disease risk prediction**, **Explainable AI (SHAP)** feature attribution, interactive clinical analytics, user authentication (signup, login via username or email, profile & password management), PDF/CSV diagnostic reporting, and one-click **Render** deployment.

 Live Demo:https://cardioai-heart-prediction-av47.onrender.com

## 🌟 Key Features

* **Real-Time ML Risk Prediction:** Live debounced risk probability, health score gauge, risk tier classification, and multi-model consensus as clinical values are entered.
* **7-Model ML Pipeline:** Trains and compares Support Vector Machine, Random Forest, LightGBM, XGBoost, Logistic Regression, K-Nearest Neighbors, and Decision Tree on the UCI Cleveland dataset, automatically selecting the top 5-fold cross-validation model.
* **Explainable AI (SHAP):** Live and saved SHAP explanations showing which clinical factors increased or decreased predicted risk.
* **Complete Authentication & Security:** Dedicated Sign Up (`/account/register/`), Sign In (`/account/login/` with username or email), Profile management, Password change, Activity audit log, and role-scoped records.
* **Interactive Analytics & Tools:** Real dataset visual analytics (Chart.js + Matplotlib/Seaborn), model performance comparison dashboard, BMI & Heart Health Estimator, and built-in Heart Health Assistant chatbot.
* **Clinical Reports:** Export diagnostic reports as PDF (ReportLab) or CSV.
* **Render Ready:** Includes `render.yaml` Blueprint, `build.sh`, `Procfile`, WhiteNoise static serving, PostgreSQL (`DATABASE_URL`) support, and `/healthz/` health check.

## 🚀 Local Setup

1. Navigate into the project directory (the folder containing `manage.py`):
   ```bash
   cd Heart_Disesase_Prediction_using_ML-main
   ```
2. Install dependencies:
   ```bash
   python -m pip install -r requirements.txt
   ```
3. Train the ML models and generate SHAP/EDA charts:
   ```bash
   python train_model.py
   ```
4. Apply database migrations and collect static files:
   ```bash
   python manage.py migrate
   python manage.py collectstatic --noinput
   ```
5. Run the test suite:
   ```bash
   python manage.py test
   ```
6. Start the development server:
   ```bash
   python manage.py runserver
   ```
   Open `http://127.0.0.1:8000/` in your browser.

## ☁️ Deploying on Render

See [DEPLOYMENT.md](DEPLOYMENT.md) for both the **1-click Render Blueprint (`render.yaml`)** and manual Web Service + PostgreSQL setup instructions.

---
*Disclaimer: CardioAI is an educational and research screening tool. It is not intended to substitute for professional medical advice, diagnosis, or treatment.*
