#!/usr/bin/env bash
# Render Build Script for CardioAI
set -o errexit

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# Train ML models & generate SHAP/EDA charts if not already present
python train_model.py

# Collect static files for WhiteNoise
python manage.py collectstatic --noinput

# Apply database migrations
python manage.py migrate --noinput
