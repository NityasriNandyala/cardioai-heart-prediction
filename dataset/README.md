# Dataset

The training script uses the Cleveland subset of the UCI Heart Disease dataset (`dataset/heart.csv`), downloading automatically from:
https://archive.ics.uci.edu/ml/machine-learning-databases/heart-disease/processed.cleveland.data

When saved to `dataset/heart.csv`, categorical encodings are normalized to match the clinical input form:
- `target`: `0` = No heart disease, `1` = Heart disease present (original UCI `1–4` mapped to `1`)
- `sex`: `0` = Female, `1` = Male
- `cp` (Chest Pain): `0` = Typical Angina, `1` = Atypical Angina, `2` = Non-anginal Pain, `3` = Asymptomatic
- `fbs` (Fasting Blood Sugar > 120 mg/dl): `0` = False, `1` = True
- `restecg` (Resting ECG): `0` = Normal, `1` = ST-T wave abnormality, `2` = Left ventricular hypertrophy
- `exang` (Exercise Induced Angina): `0` = No, `1` = Yes
- `slope` (Peak Exercise ST Slope): `0` = Upsloping, `1` = Flat, `2` = Downsloping
- `ca` (Major Vessels Colored by Fluoroscopy): `0–3`
- `thal` (Thalassemia): `0` = Normal, `1` = Fixed Defect, `2` = Reversible Defect

Intended for research and educational use, not standalone clinical diagnosis.
