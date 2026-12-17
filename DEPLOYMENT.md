# CardioAI Render Deployment Guide

CardioAI is pre-configured for complete one-click or manual deployment on **Render** using `render.yaml`, `build.sh`, `Procfile`, WhiteNoise static file serving, and PostgreSQL (`DATABASE_URL`).

## Option 1: One-Click Render Blueprint (`render.yaml`)

1. Push the project folder (the directory containing `manage.py`, `render.yaml`, and `build.sh`) to a GitHub repository.
2. In the [Render Dashboard](https://dashboard.render.com/), click **New +** → **Blueprint**.
3. Connect your GitHub repository. Render will automatically detect `render.yaml`, provision:
   - A free **PostgreSQL** database (`cardioai-db`)
   - A Python **Web Service** (`cardioai-heart-prediction`)
4. Click **Apply**. Render will automatically run `./build.sh` (installs dependencies, trains all 7 ML models & generates SHAP/EDA charts, runs `collectstatic`, and runs `migrate`) and start Gunicorn.
5. Note: On Linux/macOS, ensure `build.sh` has executable permission in git (`git update-index --chmod=+x build.sh`), or set the Render Build Command to `bash build.sh`.

## Option 2: Manual Web Service on Render

1. Create a **PostgreSQL** database on Render and copy its **Internal Database URL**.
2. Create a **New Web Service** connected to your GitHub repo:
   - **Runtime**: Python 3
   - **Build Command**: `bash build.sh`
   - **Start Command**: `gunicorn heart_disease_prediction.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120`
   - **Health Check Path**: `/healthz/`
3. Add Environment Variables:
   - `PYTHON_VERSION` = `3.11.11`
   - `DJANGO_SECRET_KEY` = *(generate a strong random 50+ char secret)*
   - `DJANGO_DEBUG` = `false`
   - `SECURE_SSL_REDIRECT` = `true`
   - `DATABASE_URL` = *(Internal Database URL from step 1)*
4. Deploy!

## Post-Deploy Verification

- Visit `https://<your-app>.onrender.com/healthz/` → should return `{"status": "ok", "service": "CardioAI"}`.
- Visit `/` → public CardioAI landing page.
- Visit `/account/register/` (or `/account/signup/`) → create a new user account.
- Visit `/account/login/` → sign in with username or email.
- Visit `/predict/new/` → adjust clinical sliders/inputs to watch real-time ML risk scoring + SHAP explanations update live, then save and download PDF/CSV reports.

## Operational Notes

- `dataset/heart.csv` is included in the repository so Render builds do not fail if UCI's external archive is slow or unreachable.
- Do not commit `.env` or `db.sqlite3`.
- This tool is for educational and screening research purposes and does not replace professional medical diagnosis.
