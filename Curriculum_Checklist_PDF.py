"""Print-ready A4 portrait curriculum checklist following the MPC form layout."""

import html
from collections import OrderedDict
from tkinter import filedialog, messagebox


def export_curriculum_checklist_pdf(
    subjects,
    student_name,
    student_id,
    program,
    parent=None,
    enrolled_date="Not yet enrolled",
):
    """Export an A4 portrait checklist grouped by academic year and semester."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER, TA_LEFT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import (
            SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
            KeepTogether,
        )
    except ImportError:
        messagebox.showerror(
            "PDF Export Unavailable",
            "ReportLab is required. Install it with: python -m pip install reportlab",
            parent=parent,
        )
        return None

    if not subjects:
        messagebox.showinfo(
            "Curriculum Checklist", "No curriculum subjects found.", parent=parent
        )
        return None

    output_path = filedialog.asksaveasfilename(
        parent=parent,
        title="Save Curriculum Checklist as PDF",
        initialfile=f"Curriculum_Checklist_{student_id}.pdf",
        defaultextension=".pdf",
        filetypes=[("PDF files", "*.pdf")],
    )
    if not output_path:
        return None

    purple = colors.HexColor("#352447")
    light_purple = colors.HexColor("#F3F0F6")
    grid = colors.HexColor("#77717D")
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="MPCHeader", parent=styles["Normal"], fontName="Helvetica-Bold",
        fontSize=10, leading=12, alignment=TA_CENTER, textColor=purple,
    ))
    styles.add(ParagraphStyle(
        name="MPCTitle", parent=styles["Normal"], fontName="Helvetica-Bold",
        fontSize=12, leading=14, alignment=TA_CENTER, textColor=purple,
    ))
    styles.add(ParagraphStyle(
        name="MPCSection", parent=styles["Normal"], fontName="Helvetica-Bold",
        fontSize=9, leading=11, textColor=purple, spaceBefore=5, spaceAfter=3,
    ))
    styles.add(ParagraphStyle(
        name="MPCMeta", parent=styles["Normal"], fontName="Helvetica",
        fontSize=8, leading=10,
    ))
    styles.add(ParagraphStyle(
        name="MPCCell", parent=styles["Normal"], fontName="Helvetica",
        fontSize=7, leading=8.5, alignment=TA_LEFT,
    ))
    styles.add(ParagraphStyle(
        name="MPCSmall", parent=styles["Normal"], fontName="Helvetica",
        fontSize=6.5, leading=8,
    ))
    styles.add(ParagraphStyle(
        name="MPCCentered", parent=styles["MPCCell"], alignment=TA_CENTER,
    ))
    styles.add(ParagraphStyle(
        name="MPCColumnHeader", parent=styles["MPCCell"],
        fontName="Helvetica-Bold", alignment=TA_CENTER,
    ))

    def safe(value):
        return html.escape(str(value if value not in (None, "") else "—"))

    def units_value(value):
        try:
            number = float(value or 0)
            return int(number) if number.is_integer() else number
        except (TypeError, ValueError):
            return value or 0

    grouped = OrderedDict()
    for subject in subjects:
        key = (str(subject[4] or "Year Not Specified"),
               str(subject[5] or "Semester Not Specified"))
        grouped.setdefault(key, []).append(subject)

    page_width, _ = A4
    left = right = 13 * mm
    usable_width = page_width - left - right
    story = []

    masthead = Table(
        [[
            Paragraph("MPC", styles["MPCTitle"]),
            Paragraph(
                "Republic of the Philippines<br/>"
                "<b>MARIKINA POLYTECHNIC COLLEGE</b><br/>"
                "Shoe Ave. cor. Chanyungco St., Sta. Elena, Marikina City<br/>"
                "www.mpc.edu.ph",
                styles["MPCHeader"],
            ),
            Paragraph(
                "<b>Document Code:</b><br/>MPC.VPAA.CC.001<br/>"
                "<b>Revision:</b> 0<br/><b>Effectivity Date:</b> __________",
                styles["MPCSmall"],
            ),
        ]],
        colWidths=[22 * mm, usable_width - 48 * mm, 26 * mm],
        style=TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.8, grid),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, grid),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (0, 0), (0, 0), "CENTER"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]),
    )
    story.extend([
        masthead,
        Spacer(1, 3 * mm),
        Paragraph("CURRICULUM CHECKLIST", styles["MPCTitle"]),
        Spacer(1, 3 * mm),
    ])

    student_info = Table(
        [[
            Paragraph(f"<b>Student Name:</b> {safe(student_name)}", styles["MPCMeta"]),
            Paragraph(f"<b>Student ID:</b> {safe(student_id)}", styles["MPCMeta"]),
        ], [
            Paragraph(f"<b>Program:</b> {safe(program)}", styles["MPCMeta"]),
            Paragraph(f"<b>Date Enrolled:</b> {safe(enrolled_date)}", styles["MPCMeta"]),
        ]],
        colWidths=[usable_width * 0.62, usable_width * 0.38],
        style=TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.5, grid),
            ("INNERGRID", (0, 0), (-1, -1), 0.35, grid),
            ("BACKGROUND", (0, 0), (-1, -1), light_purple),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]),
    )
    story.extend([student_info, Spacer(1, 4 * mm)])

    total_units = 0
    year_totals = OrderedDict()
    semester_totals = OrderedDict()
    col_widths = [
        usable_width * 0.075, usable_width * 0.285,
        usable_width * 0.105, usable_width * 0.065,
        usable_width * 0.17, usable_width * 0.13,
        usable_width * 0.17,
    ]

    for (year, semester), rows in grouped.items():
        story.append(Paragraph(f"{safe(year)}, {safe(semester)}", styles["MPCSection"]))
        table_data = [[
            Paragraph(label, styles["MPCColumnHeader"])
            for label in (
                "Grade", "Subject Title", "Code", "Unit",
                "Pre-requisite(s)", "Corequisite(s)", "Instructor"
            )
        ]]
        sem_units = 0
        for subject in rows:
            unit = units_value(subject[3])
            try:
                sem_units += float(unit or 0)
            except (TypeError, ValueError):
                pass
            grade = subject[9] if len(subject) > 9 else None
            prerequisite = subject[6] if len(subject) > 6 else None
            corequisite = subject[7] if len(subject) > 7 else None
            instructor = subject[8] if len(subject) > 8 else None
            table_data.append([
                Paragraph(safe(grade), styles["MPCCentered"]),
                Paragraph(safe(subject[2]), styles["MPCCell"]),
                Paragraph(safe(subject[1]), styles["MPCCentered"]),
                Paragraph(safe(unit), styles["MPCCentered"]),
                Paragraph(safe(prerequisite), styles["MPCCell"]),
                Paragraph(safe(corequisite), styles["MPCCell"]),
                Paragraph(safe(instructor), styles["MPCCell"]),
            ])
        display_sem_units = int(sem_units) if sem_units.is_integer() else sem_units
        table_data.append([
            "", "",
            Paragraph("<b>Total</b>", styles["MPCCentered"]),
            Paragraph(f"<b>{display_sem_units}</b>", styles["MPCCentered"]),
            "", "", "",
        ])
        checklist_table = Table(
            table_data, colWidths=col_widths, repeatRows=1, hAlign="LEFT"
        )
        checklist_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D8D4DC")),
            ("GRID", (0, 0), (-1, -1), 0.45, grid),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("BACKGROUND", (0, -1), (-1, -1), light_purple),
        ]))
        story.append(checklist_table)
        story.append(Spacer(1, 2 * mm))
        certification = Table(
            [[Paragraph(
                "Certified True: __________________________________________<br/>"
                "Student's Printed Name with Signature",
                styles["MPCSmall"],
            )], [Paragraph(
                "<b>Remarks:</b> ____________________________________________________________",
                styles["MPCSmall"],
            )], [Paragraph(
                "<b>Signature of Program Adviser:</b> _________________________________",
                styles["MPCSmall"],
            )]],
            colWidths=[usable_width],
            style=TableStyle([
                ("BOX", (0, 0), (-1, -1), 0.45, grid),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, grid),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]),
        )
        story.append(certification)
        story.append(Spacer(1, 4 * mm))
        year_totals[year] = year_totals.get(year, 0) + sem_units
        semester_totals[(year, semester)] = sem_units
        total_units += sem_units

    summary_rows = [[
        Paragraph("<b>UNITS SUMMARY</b>", styles["MPCMeta"]),
        Paragraph("<b>Units</b>", styles["MPCMeta"]),
    ]]
    for (year, semester), value in semester_totals.items():
        shown = int(value) if value.is_integer() else value
        summary_rows.append([
            Paragraph(safe(f"{year} / {semester}"), styles["MPCSmall"]),
            Paragraph(str(shown), styles["MPCCentered"]),
        ])
    overall = int(total_units) if total_units.is_integer() else total_units
    summary_rows.append([
        Paragraph("<b>Overall Total</b>", styles["MPCMeta"]),
        Paragraph(f"<b>{overall}</b>", styles["MPCCentered"]),
    ])
    summary = Table(
        summary_rows, colWidths=[usable_width * 0.8, usable_width * 0.2],
        style=TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), light_purple),
            ("GRID", (0, 0), (-1, -1), 0.4, grid),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]),
    )
    story.extend([summary, Spacer(1, 4 * mm)])
    story.append(Paragraph(
        "Check the Master Document Register. Verify that this is the current version before use.",
        styles["MPCSmall"],
    ))

    def add_page_number(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawString(left, 7 * mm, "MPC Enrollment System")
        canvas.drawRightString(page_width - right, 7 * mm, f"Page {document.page}")
        canvas.restoreState()

    try:
        document = SimpleDocTemplate(
            output_path, pagesize=A4,
            rightMargin=right, leftMargin=left,
            topMargin=10 * mm, bottomMargin=14 * mm,
            title=f"Curriculum Checklist - {student_id}",
            author="Marikina Polytechnic College",
        )
        document.build(
            story, onFirstPage=add_page_number, onLaterPages=add_page_number
        )
    except Exception as exc:
        messagebox.showerror(
            "PDF Export Failed", f"Could not create the curriculum PDF:\n{exc}",
            parent=parent,
        )
        return None

    messagebox.showinfo(
        "PDF Export Complete",
        f"Curriculum Checklist PDF saved successfully:\n{output_path}",
        parent=parent,
    )
    return output_path



def open_curriculum_checklist_preview(
    subjects, student_name, student_id, program, enrolled_date="Not yet enrolled"
):
    """Open the shared, print-ready HTML curriculum checklist in the browser."""
    import os
    import tempfile
    import webbrowser

    if not subjects:
        from tkinter import messagebox
        messagebox.showinfo("Curriculum Checklist", "No curriculum subjects found.")
        return None

    def esc(value):
        return html.escape(str(value if value not in (None, "") else "—"))

    grouped = OrderedDict()
    for subject in subjects:
        key = (
            str(subject[4] or "Year Not Specified"),
            str(subject[5] or "Semester Not Specified"),
        )
        grouped.setdefault(key, []).append(subject)

    sections = []
    overall_units = 0.0
    summary_rows = []
    for (year, semester), rows in grouped.items():
        rows_html = []
        semester_units = 0.0
        for subject in rows:
            try:
                units = float(subject[3] or 0)
            except (TypeError, ValueError):
                units = 0.0
            semester_units += units
            grade = subject[9] if len(subject) > 9 else None
            rows_html.append(
                "<tr>"
                f"<td>{esc(grade)}</td><td>{esc(subject[2])}</td>"
                f"<td>{esc(subject[1])}</td><td class='center'>{esc(subject[3])}</td>"
                f"<td>{esc(subject[6] if len(subject) > 6 else None)}</td>"
                f"<td>{esc(subject[7] if len(subject) > 7 else None)}</td>"
                f"<td>{esc(subject[8] if len(subject) > 8 else None)}</td>"
                "</tr>"
            )
        overall_units += semester_units
        summary_rows.append(
            f"<tr><td>{esc(year)} / {esc(semester)}</td>"
            f"<td class='center'>{semester_units:g}</td></tr>"
        )
        sections.append(
            f"<h3>{esc(year)} — {esc(semester)}</h3>"
            "<table><thead><tr><th>Grade</th><th>Subject Title</th>"
            "<th>Code</th><th>Unit</th><th>Pre-requisite(s)</th>"
            "<th>Corequisite(s)</th><th>Instructor</th></tr></thead>"
            f"<tbody>{''.join(rows_html)}"
            f"<tr class='total'><td colspan='3'>Semester Total</td>"
            f"<td class='center'>{semester_units:g}</td><td colspan='3'></td></tr>"
            "</tbody></table>"
            "<div class='cert'>Certified True: __________________________________________"
            "<br/>Student's Printed Name with Signature"
            "<br/><br/>Remarks: _________________________________________________"
            "<br/><br/>Signature of Program Adviser: ____________________________</div>"
        )

    html_doc = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Curriculum Checklist - {esc(student_id)}</title>
<style>
@page {{ size:A4 portrait; margin:13mm; }}
* {{ box-sizing:border-box; }}
body {{ font:10px Arial,sans-serif; color:#222; max-width:190mm; margin:18px auto; }}
header {{ display:grid; grid-template-columns:20mm 1fr 27mm; border:1px solid #777; text-align:center; }}
header div {{ padding:7px 4px; border-right:1px solid #777; }}
header div:last-child {{ border:0; font-size:8px; }}
h1 {{ text-align:center; font-size:16px; color:#352447; margin:14px 0; }}
.meta {{ display:grid; grid-template-columns:1.2fr 1fr; background:#F3F0F6; border:1px solid #777; }}
.meta div {{ padding:7px; border:1px solid #ddd; }}
h3 {{ color:#352447; font-size:11px; margin:14px 0 5px; }}
table {{ width:100%; border-collapse:collapse; table-layout:fixed; margin-bottom:7px; }}
th,td {{ border:1px solid #777; padding:5px 3px; font-size:8px; overflow-wrap:anywhere; }}
th {{ background:#D8D4DC; }}
.center {{ text-align:center; }}
.total {{ background:#F3F0F6; font-weight:bold; }}
.cert {{ border:1px solid #777; padding:8px; font-size:8px; margin-bottom:12px; }}
.summary {{ width:65%; margin-left:auto; }}
button {{ padding:8px 14px; background:#352447; color:white; border:0; cursor:pointer; }}
@media print {{ body {{ margin:0; max-width:none; }} .no-print {{ display:none; }} }}
</style></head><body>
<div class="no-print" style="text-align:right;margin-bottom:10px">
<button onclick="window.print()">Print Curriculum Checklist</button></div>
<header><div><b>MPC</b></div><div>Republic of the Philippines<br/><b>MARIKINA POLYTECHNIC COLLEGE</b><br/>Shoe Ave. cor. Chanyungco St., Sta. Elena, Marikina City<br/>www.mpc.edu.ph</div><div><b>Document Code:</b><br/>MPC.VPAA.CC.001<br/><b>Revision:</b> 0<br/><b>Effectivity Date:</b> ______</div></header>
<h1>CURRICULUM CHECKLIST</h1>
<div class="meta"><div><b>Student Name:</b> {esc(student_name)}</div><div><b>Student ID:</b> {esc(student_id)}</div><div><b>Program:</b> {esc(program)}</div><div><b>Date Enrolled:</b> {esc(enrolled_date)}</div></div>
{''.join(sections)}
<h3>UNITS SUMMARY</h3>
<table class="summary"><thead><tr><th>Academic Term</th><th>Units</th></tr></thead>
<tbody>{''.join(summary_rows)}<tr class="total"><td>Overall Total</td><td class="center">{overall_units:g}</td></tr></tbody></table>
<p style="font-size:8px">Check the Master Document Register. Verify that this is the current version before use.</p>
</body></html>"""
    handle, path = tempfile.mkstemp(prefix="MPC_Curriculum_", suffix=".html")
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        file.write(html_doc)
    webbrowser.open("file://" + os.path.abspath(path))
    return path
