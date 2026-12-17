"""
Views for the prediction application.
"""
import csv
import io
import json
from datetime import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from accounts.views import _log_activity
from .forms import PatientPredictionForm
from .ml_service import FEATURE_NAMES_FRIENDLY, get_available_models, predict
from .models import PredictionHistory


def _get_visible_predictions(user):
    """Staff can see all records; standard users see only their own."""
    if user.is_staff:
        return PredictionHistory.objects.all()
    return PredictionHistory.objects.filter(user=user)


@login_required
def create_prediction(request):
    """Collect patient clinical data, show real-time ML preview, and save assessments."""
    form = PatientPredictionForm(request.POST or None)
    available_models = get_available_models()
    selected_model = request.POST.get("model_choice", "auto")

    if request.method == "POST" and form.is_valid():
        values = form.cleaned_data
        try:
            result_data = predict(values, model_choice=selected_model)
        except Exception as error:
            messages.error(request, f"Analysis Error: {str(error)}")
            _log_activity(request.user, "Prediction Error", str(error), request)
        else:
            record = PredictionHistory.objects.create(
                user=request.user,
                **values,
                predicted_disease=result_data["positive"],
                risk_probability=result_data["probability"],
                risk_level=result_data["risk_level"],
                health_score=result_data["health_score"],
                shap_explanation=result_data["shap_explanation"],
                model_name=result_data["model_name"],
            )

            _log_activity(
                request.user,
                "Created Prediction",
                f"Risk: {record.risk_level.title()} | Score: {record.health_score}",
                request,
            )

            messages.success(request, "AI Assessment completed and saved successfully.")
            return redirect("prediction:result", pk=record.pk)

    return render(
        request,
        "prediction/form.html",
        {
            "form": form,
            "available_models": available_models,
            "selected_model": selected_model,
        },
    )


@login_required
@require_POST
def realtime_predict_api(request):
    """Real-time JSON API endpoint for live risk scoring as clinical inputs change."""
    try:
        payload = json.loads(request.body.decode("utf-8")) if request.body else request.POST.dict()
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"ok": False, "error": "Invalid JSON payload."}, status=400)

    model_choice = payload.get("model_choice", "auto")
    form = PatientPredictionForm(data=payload)
    if not form.is_valid():
        return JsonResponse({"ok": False, "errors": form.errors}, status=400)

    try:
        result_data = predict(form.cleaned_data, model_choice=model_choice)
    except Exception as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=500)

    return JsonResponse(
        {
            "ok": True,
            "positive": result_data["positive"],
            "probability": round(result_data["probability"] * 100, 1),
            "risk_level": result_data["risk_level"],
            "health_score": result_data["health_score"],
            "model_name": result_data["model_name"],
            "top_factors": result_data.get("top_factors", []),
            "consensus": result_data.get("consensus", []),
        }
    )


@login_required
def result(request, pk):
    """View a specific saved prediction result with SHAP explanations."""
    record = get_object_or_404(_get_visible_predictions(request.user), pk=pk)

    shap_data = record.get_shap_dict()
    top_factors = shap_data.get("top_factors", [])

    max_abs = max((abs(f.get("impact", 0)) for f in top_factors), default=1.0) or 1.0
    for factor in top_factors:
        impact = float(factor.get("impact", 0))
        factor["friendly_name"] = FEATURE_NAMES_FRIENDLY.get(factor["feature"], factor["feature"])
        factor["direction"] = "increased" if impact > 0 else "decreased"
        factor["color_class"] = "text-danger" if impact > 0 else "text-success"
        factor["bar_width"] = factor.get(
            "bar_width",
            max(10, min(100, int(round((abs(impact) / max_abs) * 100)))),
        )

    return render(
        request,
        "prediction/result.html",
        {
            "record": record,
            "top_factors": top_factors,
        },
    )


@login_required
def history(request):
    """List and filter prediction history."""
    query = request.GET.get("q", "").strip()
    risk_filter = request.GET.get("risk", "").strip().lower()
    records = _get_visible_predictions(request.user)

    if risk_filter in {"low", "moderate", "high", "critical"}:
        records = records.filter(risk_level=risk_filter)

    if query:
        query_lower = query.lower()
        if query_lower in {"low", "moderate", "high", "critical"}:
            records = records.filter(risk_level=query_lower)
        elif query.isdigit():
            records = records.filter(age=int(query))

    return render(
        request,
        "prediction/history.html",
        {"records": records, "query": query, "risk_filter": risk_filter},
    )


@login_required
def download_report(request, pk):
    """Generate and download a professional PDF diagnostic report."""
    record = get_object_or_404(_get_visible_predictions(request.user), pk=pk)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=letter, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40
    )
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        name="TitleStyle",
        parent=styles["Heading1"],
        fontSize=22,
        textColor=colors.HexColor("#0F172A"),
        alignment=1,
        spaceAfter=20,
    )
    subtitle_style = ParagraphStyle(
        name="SubTitleStyle",
        parent=styles["Heading2"],
        fontSize=14,
        textColor=colors.HexColor("#4F46E5"),
        spaceAfter=15,
    )
    normal_style = styles["Normal"]

    elements = []
    elements.append(Paragraph("<b>CardioAI</b> Diagnostic Report", title_style))
    elements.append(Paragraph(f"<b>Generated:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", normal_style))
    elements.append(Paragraph(f"<b>Assessment ID:</b> #{record.pk:04d}", normal_style))
    elements.append(
        Paragraph(f"<b>Account:</b> {request.user.get_full_name() or request.user.username}", normal_style)
    )
    elements.append(Paragraph(f"<b>ML Model:</b> {record.model_name}", normal_style))
    elements.append(Spacer(1, 20))

    elements.append(Paragraph("AI Assessment Summary", subtitle_style))
    risk_color = "#10B981"
    if record.risk_level in ["high", "critical"]:
        risk_color = "#EF4444"
    elif record.risk_level == "moderate":
        risk_color = "#F59E0B"

    summary_data = [
        ["Overall Health Score", f"{record.health_score}/100"],
        ["Disease Probability", f"{record.risk_percentage:.1f}%"],
        ["Risk Categorization", record.risk_level.upper()],
    ]
    t = Table(summary_data, colWidths=[200, 200])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#64748B")),
                ("TEXTCOLOR", (1, 0), (1, -1), colors.HexColor(risk_color)),
                ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 12),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("GRID", (0, 0), (-1, -1), 1, colors.white),
            ]
        )
    )
    elements.append(t)
    elements.append(Spacer(1, 20))

    elements.append(Paragraph("Explainable AI (SHAP) Insights", subtitle_style))
    shap_data = record.get_shap_dict().get("top_factors", [])
    if shap_data:
        elements.append(
            Paragraph("The following clinical factors were the primary drivers of this prediction:", normal_style)
        )
        elements.append(Spacer(1, 10))
        shap_table_data = [["Factor", "Patient Value", "AI Impact Direction"]]
        for factor in shap_data:
            direction = "Increased Risk" if factor["impact"] > 0 else "Decreased Risk"
            label = FEATURE_NAMES_FRIENDLY.get(factor["feature"], factor["feature"].upper())
            shap_table_data.append([label, str(factor["value"]), direction])

        st = Table(shap_table_data, colWidths=[170, 90, 140])
        st.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("BOTTOMPADDING", (0, 0), (-1, 0), 12),
                    ("GRID", (0, 0), (-1, -1), 1, colors.HexColor("#CBD5E1")),
                ]
            )
        )
        elements.append(st)
    else:
        elements.append(Paragraph("Explainability details are not available for this record.", normal_style))

    elements.append(Spacer(1, 20))
    elements.append(Paragraph("Patient Clinical Vitals", subtitle_style))
    vitals = [
        ["Age", f"{record.age} yrs", "Max Heart Rate", f"{record.thalach} bpm"],
        ["Gender", "Male" if record.sex == 1 else "Female", "Resting BP", f"{record.trestbps} mmHg"],
        ["Cholesterol", f"{record.chol} mg/dl", "Fasting Blood Sugar", "> 120 mg/dl" if record.fbs == 1 else "< 120 mg/dl"],
        ["ST Depression", str(record.oldpeak), "Major Vessels (CA)", str(record.ca)],
    ]
    vt = Table(vitals, colWidths=[120, 80, 120, 80])
    vt.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F1F5F9")),
                ("PADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    elements.append(vt)

    elements.append(Spacer(1, 36))
    disclaimer = (
        '<font size=8 color="#64748B"><b>DISCLAIMER:</b> This report is generated by an Artificial '
        "Intelligence system for informational purposes only. It is not a medical diagnosis. "
        "A licensed healthcare professional must evaluate these results in a clinical setting before "
        "initiating any treatment.</font>"
    )
    elements.append(Paragraph(disclaimer, normal_style))

    doc.build(elements)
    buffer.seek(0)
    _log_activity(request.user, "Downloaded PDF Report", f"Report ID: {record.pk}", request)
    return FileResponse(buffer, as_attachment=True, filename=f"CardioAI_Report_{record.pk}.pdf")


@login_required
def export_csv(request, pk):
    """Export a single prediction record as a CSV file."""
    record = get_object_or_404(_get_visible_predictions(request.user), pk=pk)

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="CardioAI_Record_{record.pk}.csv"'

    writer = csv.writer(response)
    writer.writerow(
        [
            "Assessment ID", "Date", "Patient Age", "Gender",
            "Chest Pain Type", "Resting BP", "Cholesterol", "Fasting Blood Sugar",
            "Resting ECG", "Max Heart Rate", "Exercise Angina", "ST Depression",
            "ST Slope", "Major Vessels", "Thalassemia",
            "Predicted Disease", "Risk Probability (%)", "Risk Level", "Health Score", "Model Used",
        ]
    )
    writer.writerow(
        [
            record.pk,
            record.created_at.strftime("%Y-%m-%d %H:%M"),
            record.age,
            "Male" if record.sex == 1 else "Female",
            record.cp,
            record.trestbps,
            record.chol,
            ">120 mg/dl" if record.fbs == 1 else "<120 mg/dl",
            record.restecg,
            record.thalach,
            "Yes" if record.exang == 1 else "No",
            record.oldpeak,
            record.slope,
            record.ca,
            record.thal,
            "Yes" if record.predicted_disease else "No",
            f"{record.risk_percentage:.2f}",
            record.risk_level.upper(),
            record.health_score,
            record.model_name,
        ]
    )

    _log_activity(request.user, "Exported CSV", f"Record ID: {record.pk}", request)
    return response
