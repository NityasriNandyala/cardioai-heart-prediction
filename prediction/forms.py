"""
Forms for the prediction application.
"""
from django import forms


class PatientPredictionForm(forms.Form):
    """Form to collect patient clinical data for real-time heart disease prediction."""

    CHOICES = {
        "sex": ((0, "Female"), (1, "Male")),
        "cp": (
            (0, "Typical Angina (0)"),
            (1, "Atypical Angina (1)"),
            (2, "Non-anginal Pain (2)"),
            (3, "Asymptomatic (3)"),
        ),
        "fbs": ((0, "False (< 120 mg/dl)"), (1, "True (> 120 mg/dl)")),
        "restecg": (
            (0, "Normal (0)"),
            (1, "ST-T wave abnormality (1)"),
            (2, "Left ventricular hypertrophy (2)"),
        ),
        "exang": ((0, "No (0)"), (1, "Yes (1)")),
        "slope": (
            (0, "Upsloping (0)"),
            (1, "Flat (1)"),
            (2, "Downsloping (2)"),
        ),
        "ca": ((0, "0"), (1, "1"), (2, "2"), (3, "3")),
        "thal": (
            (0, "Normal (0)"),
            (1, "Fixed Defect (1)"),
            (2, "Reversible Defect (2)"),
        ),
    }

    age = forms.IntegerField(
        min_value=1,
        max_value=120,
        initial=54,
        label="Age",
        help_text="Patient's age in years",
        widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "e.g. 54"}),
    )
    sex = forms.TypedChoiceField(
        choices=CHOICES["sex"],
        coerce=int,
        initial=1,
        label="Gender",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    cp = forms.TypedChoiceField(
        choices=CHOICES["cp"],
        coerce=int,
        initial=1,
        label="Chest Pain Type",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    trestbps = forms.IntegerField(
        min_value=50,
        max_value=250,
        initial=130,
        label="Resting Blood Pressure",
        help_text="In mm Hg on admission",
        widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "e.g. 130"}),
    )
    chol = forms.IntegerField(
        min_value=50,
        max_value=600,
        initial=230,
        label="Serum Cholesterol",
        help_text="In mg/dl",
        widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "e.g. 230"}),
    )
    fbs = forms.TypedChoiceField(
        choices=CHOICES["fbs"],
        coerce=int,
        initial=0,
        label="Fasting Blood Sugar",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    restecg = forms.TypedChoiceField(
        choices=CHOICES["restecg"],
        coerce=int,
        initial=0,
        label="Resting ECG Results",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    thalach = forms.IntegerField(
        min_value=50,
        max_value=250,
        initial=155,
        label="Maximum Heart Rate Achieved",
        help_text="In beats per minute",
        widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "e.g. 155"}),
    )
    exang = forms.TypedChoiceField(
        choices=CHOICES["exang"],
        coerce=int,
        initial=0,
        label="Exercise Induced Angina",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    oldpeak = forms.FloatField(
        min_value=0.0,
        max_value=10.0,
        initial=1.0,
        label="ST Depression",
        help_text="Induced by exercise relative to rest",
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.1", "placeholder": "e.g. 1.0"}),
    )
    slope = forms.TypedChoiceField(
        choices=CHOICES["slope"],
        coerce=int,
        initial=1,
        label="Slope of Peak Exercise ST Segment",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    ca = forms.TypedChoiceField(
        choices=CHOICES["ca"],
        coerce=int,
        initial=0,
        label="Number of Major Vessels",
        help_text="Colored by fluoroscopy (0–3)",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    thal = forms.TypedChoiceField(
        choices=CHOICES["thal"],
        coerce=int,
        initial=0,
        label="Thalassemia",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
