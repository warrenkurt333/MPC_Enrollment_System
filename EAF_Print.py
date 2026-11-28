"""Print-ready MPC EAF / Registration Form renderer."""
import html
import os
import tempfile
import webbrowser


def open_eaf_print_preview(data):
    enrollment = data["enrollment"]
    subjects = data.get("subjects", [])
    fee_items = data.get("fee_items", [])
    section_name = data.get("section_name") or "__________"

    def esc(value):
        return html.escape(str(value if value is not None else ""))

    # Registrar detail rows include internal IDs and EAF status; student rows do not.
    registrar_view = len(enrollment) >= 15
    if registrar_view:
        student_id, student_name = enrollment[2], enrollment[3]
        program, year_level = enrollment[4], enrollment[5]
        school_year, semester = enrollment[6], enrollment[7]
        program_name = enrollment[9]
        upon = float(enrollment[12] or 0)
        balance = float(enrollment[13] or 0)
        document_date = enrollment[14] or ""
    else:
        student_id, student_name = enrollment[1], enrollment[2]
        program, year_level = enrollment[3], enrollment[4]
        school_year, semester = enrollment[5], enrollment[6]
        program_name = enrollment[8]
        upon = float(enrollment[10] or 0)
        balance = float(enrollment[11] or 0)
        document_date = enrollment[12] or ""

    subject_rows_list = []
    for row in subjects:
        if len(row) >= 5:  # Registrar: subject-row ID, code, title, units, instructor
            code, title, units, instructor = row[1], row[2], row[3], row[4]
        else:  # Student: code, title, units, instructor
            code, title, units, instructor = row[0], row[1], row[2], row[3]
        subject_rows_list.append(
            "<tr>"
            f"<td>{esc(code)}</td><td>{esc(title)}</td>"
            f"<td></td><td class='center'>{esc(units)}</td>"
            f"<td>{esc(instructor or 'To be announced')}</td>"
            f"<td></td><td>{esc(section_name)}</td>"
            "</tr>"
        )
    subject_rows = "".join(subject_rows_list) or (
        "<tr><td colspan='7' class='center'>No subject records</td></tr>"
    )

    categories = {
        "Tuition Fee": [], "Laboratory Fee": [],
        "Miscellaneous Fee": [], "Others Fee": []
    }
    normalized_items = []
    for item in fee_items:
        if len(item) >= 4:  # Registrar: item_id, category, description, amount
            category, description, amount = item[1], item[2], item[3]
        else:  # Student: category, description, amount
            category, description, amount = item[0], item[1], item[2]
        normalized_items.append((category, description, float(amount or 0)))
        categories.setdefault(category, []).append((description, float(amount or 0)))

    fee_rows = []
    for category, items in categories.items():
        amount = sum(item[1] for item in items)
        descriptions = ", ".join(item[0] for item in items)
        fee_rows.append(
            f"<tr><td>{esc(category)}</td><td>{esc(descriptions)}</td>"
            f"<td class='money'>₱{amount:,.2f}</td></tr>"
        )
    total = sum(item[2] for item in normalized_items)

    html_doc = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>MPC EAF {esc(data['eaf_number'])}</title>
<style>
@page {{ size:A4 portrait; margin:12mm; }}
* {{ box-sizing:border-box; }}
body {{ font:10px Arial,sans-serif; color:#111; margin:0; }}
.header {{ text-align:center; border-bottom:2px solid #222; padding-bottom:8px; }}
.header h2 {{ margin:2px 0; font-size:16px; }}
.header p {{ margin:2px 0; }}
.meta {{ display:grid; grid-template-columns:1fr 1fr; gap:5px 18px; margin:10px 0; }}
table {{ width:100%; border-collapse:collapse; margin:6px 0 12px; }}
th,td {{ border:1px solid #333; padding:5px 4px; vertical-align:top; }}
th {{ background:#eee; }}
.center {{ text-align:center; }}
.money {{ text-align:right; white-space:nowrap; }}
.section-title {{ font-weight:bold; margin:12px 0 4px; text-transform:uppercase; }}
.totals {{ width:48%; margin-left:auto; }}
.signatures {{ display:grid; grid-template-columns:1fr 1fr; gap:34px 40px; margin-top:32px; }}
.sign {{ border-top:1px solid #222; padding-top:5px; text-align:center; }}
.small {{ font-size:9px; }}
@media screen {{ body {{ max-width:190mm; margin:18px auto; }} }}
@media print {{ .no-print {{ display:none; }} }}
</style></head><body>
<div class="no-print" style="text-align:right;margin-bottom:10px">
<button onclick="window.print()">Print EAF / Registration Form</button>
</div>
<div class="header">
<h2>MPC</h2><h2>ENROLLMENT ASSESSMENT FORM</h2>
<p>REGISTRATION FORM</p>
</div>
<div class="meta">
<div><b>EAF Number:</b> {esc(data['eaf_number'])}</div>
<div><b>Date Released:</b> {esc(document_date)}</div>
<div><b>School Year:</b> {esc(school_year)}</div>
<div><b>Semester:</b> {esc(semester)}</div>
<div><b>Student ID:</b> {esc(student_id)}</div>
<div><b>Student Name:</b> {esc(student_name)}</div>
<div><b>Program:</b> {esc(program_name or program)}</div>
<div><b>Year / Section:</b> {esc(year_level)} / {esc(section_name)}</div>
</div>
<div class="section-title">Subject Assessment</div>
<table><thead><tr>
<th>Code</th><th>Subject</th><th>Description</th><th>Units</th>
<th>Inst/Prof</th><th>Schedule / Room</th><th>Section</th>
</tr></thead><tbody>{subject_rows}</tbody></table>
<div class="section-title">Assessment of Fees</div>
<table><thead><tr><th>Fee Category</th><th>Description</th><th>Amount</th></tr></thead>
<tbody>{''.join(fee_rows)}</tbody></table>
<table class="totals">
<tr><th>Total Assessment</th><td class="money">₱{total:,.2f}</td></tr>
<tr><th>Upon Enrollment</th><td class="money">₱{upon:,.2f}</td></tr>
<tr><th>Balance Payable</th><td class="money">₱{balance:,.2f}</td></tr>
</table>
<div class="section-title">Processing / Clearance</div>
<table><tr><td>Library: ____________________</td><td>Guidance Office: ____________________</td></tr>
<tr><td colspan="2">Medical (for 1st Year Students): ____________________</td></tr></table>
<div class="signatures">
<div class="sign">Student's Signature</div><div class="sign">Processed By</div>
<div class="sign">Registrar / Authorized Signature</div><div class="sign">ENROLLED / Date</div>
</div>
<p class="small">This EAF / Registration Form is official only when released by the Registrar.</p>
</body></html>"""
    handle, path = tempfile.mkstemp(prefix="MPC_EAF_", suffix=".html")
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        file.write(html_doc)
    webbrowser.open("file://" + os.path.abspath(path))
    return path


def export_eaf_pdf(data, parent=None):
    """Export an EAF directly to a user-selected PDF file."""
    from tkinter import filedialog, messagebox
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
    )

    enrollment = data["enrollment"]
    if len(enrollment) >= 15:
        student_id, student_name = enrollment[2], enrollment[3]
        program, year_level = enrollment[4], enrollment[5]
        school_year, semester = enrollment[6], enrollment[7]
        program_name = enrollment[9]
        upon, balance = float(enrollment[12] or 0), float(enrollment[13] or 0)
        document_date = enrollment[14] or ""
    else:
        student_id, student_name = enrollment[1], enrollment[2]
        program, year_level = enrollment[3], enrollment[4]
        school_year, semester = enrollment[5], enrollment[6]
        program_name = enrollment[8]
        upon, balance = float(enrollment[10] or 0), float(enrollment[11] or 0)
        document_date = enrollment[12] or ""

    default_name = f"{data.get('eaf_number', 'MPC_EAF')}.pdf"
    output_path = filedialog.asksaveasfilename(
        parent=parent, title="Save EAF as PDF", initialfile=default_name,
        defaultextension=".pdf", filetypes=[("PDF files", "*.pdf")]
    )
    if not output_path:
        return None

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="EAFTitle", parent=styles["Title"], fontName="Helvetica-Bold",
        fontSize=15, leading=18, alignment=TA_CENTER, spaceAfter=3
    ))
    styles.add(ParagraphStyle(
        name="EAFSmall", parent=styles["BodyText"], fontSize=8, leading=10
    ))
    styles.add(ParagraphStyle(
        name="EAFSection", parent=styles["Heading3"], fontSize=10,
        leading=12, spaceBefore=8, spaceAfter=4
    ))
    styles.add(ParagraphStyle(
        name="EAFRight", parent=styles["BodyText"], alignment=TA_RIGHT
    ))

    def safe(value):
        return html.escape(str(value if value is not None else ""))

    def money(value):
        return f"PHP {float(value or 0):,.2f}"

    story = [
        Paragraph("MPC", styles["EAFTitle"]),
        Paragraph("ENROLLMENT ASSESSMENT FORM", styles["EAFTitle"]),
        Paragraph("REGISTRATION FORM", styles["EAFSmall"]),
        Spacer(1, 7 * mm),
    ]
    metadata = [
        [Paragraph(f"<b>EAF Number:</b> {safe(data.get('eaf_number'))}", styles["BodyText"]),
         Paragraph(f"<b>Date Released:</b> {safe(document_date)}", styles["BodyText"])],
        [Paragraph(f"<b>School Year:</b> {safe(school_year)}", styles["BodyText"]),
         Paragraph(f"<b>Semester:</b> {safe(semester)}", styles["BodyText"])],
        [Paragraph(f"<b>Student ID:</b> {safe(student_id)}", styles["BodyText"]),
         Paragraph(f"<b>Student Name:</b> {safe(student_name)}", styles["BodyText"])],
        [Paragraph(f"<b>Program:</b> {safe(program_name or program)}", styles["BodyText"]),
         Paragraph(f"<b>Year / Section:</b> {safe(year_level)} / __________", styles["BodyText"])],
    ]
    meta_table = Table(metadata, colWidths=[88 * mm, 88 * mm])
    meta_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.extend([meta_table, Paragraph("SUBJECT ASSESSMENT", styles["EAFSection"])])

    subject_data = [["Code", "Subject", "Description", "Units", "Inst/Prof", "Schedule / Room", "Section"]]
    for row in data.get("subjects", []):
        if len(row) >= 5:
            code, title, units, instructor = row[1], row[2], row[3], row[4]
        else:
            code, title, units, instructor = row[0], row[1], row[2], row[3]
        subject_data.append([
            Paragraph(safe(code), styles["EAFSmall"]),
            Paragraph(safe(title), styles["EAFSmall"]), "",
            safe(units), Paragraph(safe(instructor or "To be announced"), styles["EAFSmall"]),
            "", safe(data.get("section_name") or "__________")
        ])
    if len(subject_data) == 1:
        subject_data.append(["No subject records", "", "", "", "", "", ""])
    subject_table = Table(
        subject_data, repeatRows=1,
        colWidths=[19 * mm, 45 * mm, 25 * mm, 13 * mm, 35 * mm, 30 * mm, 17 * mm]
    )
    subject_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAEAEA")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 7),
        ("FONTSIZE", (0, 1), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (3, 1), (3, -1), "CENTER"),
    ]))
    story.extend([subject_table, Paragraph("ASSESSMENT OF FEES", styles["EAFSection"])])

    fee_groups = {}
    for item in data.get("fee_items", []):
        if len(item) >= 4:
            category, description, amount = item[1], item[2], float(item[3] or 0)
        else:
            category, description, amount = item[0], item[1], float(item[2] or 0)
        fee_groups.setdefault(category, []).append((description, amount))
    fee_data = [["Fee Category", "Description", "Amount"]]
    total = 0.0
    for category, items in fee_groups.items():
        amount = sum(value for _, value in items)
        total += amount
        fee_data.append([
            Paragraph(safe(category), styles["EAFSmall"]),
            Paragraph(safe(", ".join(str(label) for label, _ in items)), styles["EAFSmall"]),
            money(amount)
        ])
    if len(fee_data) == 1:
        fee_data.append(["No fee records", "", money(0)])
    fee_table = Table(fee_data, colWidths=[42 * mm, 105 * mm, 37 * mm], repeatRows=1)
    fee_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAEAEA")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ALIGN", (2, 1), (2, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    totals = Table([
        ["Total Assessment", money(total)],
        ["Upon Enrollment", money(upon)],
        ["Balance Payable", money(balance)],
    ], colWidths=[42 * mm, 40 * mm], hAlign="RIGHT")
    totals.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
    ]))
    story.extend([
        fee_table, Spacer(1, 3 * mm), totals,
        Paragraph("PROCESSING / CLEARANCE", styles["EAFSection"]),
        Table([
            ["Library: ____________________", "Guidance Office: ____________________"],
            ["Medical (for 1st Year Students): ____________________", ""],
        ], colWidths=[90 * mm, 90 * mm], style=[
            ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ("SPAN", (0, 1), (1, 1)),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]),
        Spacer(1, 15 * mm),
        Table([
            ["____________________________", "____________________________"],
            ["Student's Signature", "Processed By"],
            ["", ""],
            ["____________________________", "____________________________"],
            ["Registrar / Authorized Signature", "ENROLLED / Date"],
        ], colWidths=[90 * mm, 90 * mm], style=[
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
        ]),
        Spacer(1, 5 * mm),
        Paragraph(
            "This EAF / Registration Form is official only when released by the Registrar.",
            styles["EAFSmall"]
        ),
    ])

    try:
        document = SimpleDocTemplate(
            output_path, pagesize=A4, rightMargin=12 * mm, leftMargin=12 * mm,
            topMargin=12 * mm, bottomMargin=12 * mm,
            title=f"MPC EAF {data.get('eaf_number', '')}"
        )
        document.build(story)
    except Exception as exc:
        messagebox.showerror("PDF Export Failed", str(exc), parent=parent)
        return None

    messagebox.showinfo(
        "PDF Export Complete", f"EAF PDF saved successfully:\n{output_path}",
        parent=parent
    )
    return output_path
