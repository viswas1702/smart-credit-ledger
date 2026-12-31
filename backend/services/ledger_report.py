from datetime import timedelta, timezone
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

india_time = timezone(timedelta(hours=5, minutes=30))
ink = colors.HexColor("#2f271d")
paper = colors.HexColor("#f5f1e8")
line = colors.HexColor("#d9cebc")


def format_rupees(paise):
    whole, fraction = divmod(paise, 100)
    return f"INR {whole:,}.{fraction:02d}"


def build_customers_pdf(book, customers):
    output = BytesIO()
    document = SimpleDocTemplate(output, pagesize=A4, title="Customer balance report",
                                 author="Smart Credit Ledger", leftMargin=40, rightMargin=40,
                                 topMargin=40, bottomMargin=48)
    styles = getSampleStyleSheet()
    text = styles["BodyText"]
    details = [
        Paragraph("Customer balance report", styles["Heading1"]),
        Paragraph(f'<b>Business:</b> {escape(book["business_name"])}', text),
    ]
    if book["location"]:
        details.append(Paragraph(escape(book["location"]), text))
    details.extend([
        Spacer(1, 10),
        Paragraph(f"<b>Customers:</b> {len(customers)}", text),
        Paragraph(f"<b>Total due:</b> {format_rupees(sum(row['balance_paise'] for row in customers))}", text),
        Spacer(1, 14),
    ])
    if customers:
        rows = [["Customer", "Phone number", "Amount due"]]
        rows.extend([
            Paragraph(escape(row["name"]), text),
            Paragraph(escape(row["phone"]), text),
            format_rupees(row["balance_paise"]),
        ] for row in customers)
        table = LongTable(rows, colWidths=[220, 145, 150], repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), ink),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, paper]),
            ("ALIGN", (-1, 0), (-1, -1), "RIGHT"),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 9),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
            ("LINEBELOW", (0, 1), (-1, -1), .3, line),
        ]))
        details.append(table)
    else:
        details.append(Paragraph("No customers in this book yet.", text))

    def footer(canvas, page):
        canvas.setFont("Helvetica", 9)
        canvas.drawString(40, 26, "Smart Credit Ledger")
        canvas.drawRightString(A4[0] - 40, 26, f"Page {page.page}")
    document.build(details, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()


def build_ledger_pdf(book, customer, ledger):
    output = BytesIO()
    document = SimpleDocTemplate(
        output, pagesize=A4, title="Customer transaction statement",
        author="Smart Credit Ledger", leftMargin=40, rightMargin=40,
        topMargin=40, bottomMargin=48,
    )
    styles = getSampleStyleSheet()
    title = ParagraphStyle("StatementTitle", parent=styles["Heading1"], textColor=ink)
    text = styles["BodyText"]
    details = [
        Paragraph("Customer transaction statement", title),
        Paragraph(f'<b>Business:</b> {escape(book["business_name"])}', text),
    ]
    if book["location"]:
        details.append(Paragraph(escape(book["location"]), text))
    details.extend([
        Paragraph(f'<b>Customer:</b> {escape(customer["name"])}', text),
        Paragraph(f'<b>Phone:</b> {escape(customer["phone"])}', text),
        Spacer(1, 10),
    ])

    entries = ledger["transactions"]
    total_credit = sum(entry["amount"] for entry in entries if entry["type"] == "credit")
    total_paid = sum(entry["amount"] for entry in entries if entry["type"] == "payment")
    details.extend([
        Paragraph(f"<b>Total credit:</b> {format_rupees(total_credit)}", text),
        Paragraph(f"<b>Total payments:</b> {format_rupees(total_paid)}", text),
        Paragraph(f'<b>Amount due:</b> {format_rupees(ledger["balance_paise"])}', text),
        Spacer(1, 14),
    ])

    if entries:
        rows = [["Date and time (IST)", "Type", "Amount", "Balance after"]]
        for entry in reversed(entries):
            timestamp = entry["created_at"]
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            rows.append([
                timestamp.astimezone(india_time).strftime("%d %b %Y, %H:%M"),
                entry["type"].capitalize(),
                format_rupees(entry["amount"]),
                format_rupees(entry["balance_paise"]),
            ])
        table = LongTable(rows, colWidths=[143, 67, 138, 152], repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), ink),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, paper]),
            ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("LINEBELOW", (0, 1), (-1, -1), .3, line),
        ]))
        details.append(table)
    else:
        details.append(Paragraph("No transactions yet.", text))

    def footer(canvas, page):
        canvas.setFont("Helvetica", 9)
        canvas.setFillColor(ink)
        canvas.drawString(40, 26, "Smart Credit Ledger")
        canvas.drawRightString(A4[0] - 40, 26, f"Page {page.page}")

    document.build(details, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()
