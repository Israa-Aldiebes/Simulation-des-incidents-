from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def render(data):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title="CyberTabletop AI - Retour d'expérience",
                            author="Khadija Zaafa et Israa")
    styles = getSampleStyleSheet()
    styles["Title"].textColor = colors.HexColor("#16344a")
    flow = []

    def paragraph(text, style="BodyText"):
        flow.append(Paragraph(escape(str(text)).replace("\n", "<br/>"), styles[style]))

    def section(title, values):
        paragraph(title, "Heading2")
        for value in values:
            paragraph(value)

    evaluation = data["evaluation"]
    report = data["report"]
    paragraph("CyberTabletop AI", "Title")
    paragraph(data["title"], "Heading1")
    paragraph("Exercice fictif · Khadija Zaafa et Israa", "BodyText")
    section("Résumé exécutif", [report["summary"], f"Rédaction : {report['provider']}"])
    section("Résultats", [
        f"Score pondéré : {evaluation['score']} / 100 · Conformité : {evaluation['compliance']} %",
        f"Délai réel moyen : {evaluation['average_seconds']} s · Durée totale réelle : {evaluation['total_seconds']} s",
        f"Durée fictive : {evaluation['fictional_minutes']} min",
    ])
    paragraph("Chronologie, décisions et conséquences", "Heading2")
    for entry, score in zip(data["history"], evaluation["details"], strict=True):
        paragraph(f"T+{score['fictional_minute']} min · {score['event']}", "Heading3")
        paragraph(f"Affichage UTC : {entry['shown']} · Réponse UTC : {entry['answered']}")
        paragraph(f"Décision : {entry['text']}")
        paragraph(f"Conséquence : {entry['consequence']}")
        paragraph(f"{score['seconds']} s · {score['score']} / 100 · {score['feedback']} ({score['provider']})")
        flow.append(Spacer(1, 8))
    section("Réussites", report["strengths"] or ["Aucun point relevé."])
    section("Lacunes", report["gaps"] or ["Aucune lacune relevée par la grille."])
    section("Recommandations", report["recommendations"])
    section("Références documentaires", [
        f"{item['document']} · page PDF {item['page']}\n{item['passage']}" for item in report["references"]
    ] or ["Aucun passage documentaire disponible pour cet exercice."])

    def page_number(canvas, _):
        canvas.setFont("Helvetica", 9)
        canvas.drawRightString(540, 28, f"CyberTabletop AI · {canvas.getPageNumber()}")

    doc.build(flow, onFirstPage=page_number, onLaterPages=page_number)
    return buffer.getvalue()

