"""Print-ready A4 portrait PDF export for a student's curriculum checklist."""

import html
from tkinter import filedialog, messagebox


def export_curriculum_checklist_pdf(
    subjects,
    student_name,
    student_id,
    program,
    parent=None,
    enrolled_date="Not yet enrolled",
):
    """Export a print-ready A4 portrait PDF; long checklists continue on later pages."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import KeepTogether
        from reportlab.platypus import (
            SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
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

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="CCOneTitle", parent=styles["Title"], fontName="Helvetica-Bold",
        fontSize=15, leading=18, alignment=TA_CENTER,
        textColor=colors.HexColor("#352447"), spaceAfter=8,
    ))
    styles.add(ParagraphStyle(
        name="CCOneMeta", parent=styles["Normal"],
        fontName="Helvetica", fontSize=7, leading=8,
        spaceAfter=1,
    ))
    styles.add(ParagraphStyle(
        name="CCOneCell", parent=styles["Normal"],
        fontName="Helvetica", fontSize=7.5, leading=9,
        spaceAfter=0,
    ))
    styles.add(ParagraphStyle(
        name="CCOneCenter", parent=styles["CCOneCell"], alignment=TA_CENTER,
    ))
    styles.add(ParagraphStyle(
        name="CCOneHeader", parent=styles["CCOneCell"],
        fontName="Helvetica-Bold", textColor=colors.white,
        alignment=TA_CENTER,
    ))

    def safe(value):
        return html.escape(str(value if value is not None else ""))

    def compact_units(value):
        try:
            number = float(value or 0)
            return int(number) if number.is_integer() else number
        except (TypeError, ValueError):
            return value if value is not None else 0

    data = [[
        Paragraph(label, styles["CCOneHeader"])
        for label in ("Year / Sem", "Grade", "Code", "Subject Title",
                      "Units", "Prerequisite / Corequisite")
    ]]
    total_units = 0
    semester_totals = {}
    year_totals = {}
    for subject in subjects:
        year = str(subject[4] or "—")
        semester = str(subject[5] or "—")
        units = compact_units(subject[3])
        try:
            numeric_units = float(units or 0)
        except (TypeError, ValueError):
            numeric_units = 0
        total_units += numeric_units
        key = (year, semester)
        semester_totals[key] = semester_totals.get(key, 0) + numeric_units
        year_totals[year] = year_totals.get(year, 0) + numeric_units
        grade = subject[9] if subject[9] not in (None, "") else "—"
        data.append([
            Paragraph(safe(f"{year} / {semester}"), styles["CCOneCell"]),
            Paragraph(safe(grade), styles["CCOneCenter"]),
            Paragraph(safe(subject[1]), styles["CCOneCell"]),
            Paragraph(safe(subject[2]), styles["CCOneCell"]),
            Paragraph(safe(units), styles["CCOneCenter"]),
            Paragraph(
                safe("Prerequisite: " + str(subject[6] or "—") + "\n"
                     + "Corequisite: " + str(subject[7] or "—")),
                styles["CCOneCell"],
            ),
        ])

    page_width, page_height = A4
    left_margin = right_margin = 7 * mm
    top_margin = 7 * mm
    bottom_margin = 7 * mm
    usable_width = page_width - left_margin - right_margin
    col_widths = [23, 12, 23, 55, 12, 63]
    scale = usable_width / (sum(col_widths) * mm)
    col_widths = [width * mm * scale for width in col_widths]

    table = Table(data, colWidths=col_widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#352447")),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#777777")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 1.2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 1.2),
        ("TOPPADDING", (0, 0), (-1, -1), 0.7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0.7),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#F8F6FA")]),
    ]))

    summary_parts = []
    for (year, semester), units in semester_totals.items():
        display_units = int(units) if float(units).is_integer() else units
        summary_parts.append(f"{safe(year)} / {safe(semester)}: {display_units}")
    year_parts = []
    for year, units in year_totals.items():
        display_units = int(units) if float(units).is_integer() else units
        year_parts.append(f"{safe(year)}: {display_units}")
    total_display = int(total_units) if float(total_units).is_integer() else total_units

    story = [
        Paragraph("MPC - CURRICULUM CHECKLIST", styles["CCOneTitle"]),
        Table(
            [
                [Paragraph(f"<b>STUDENT NAME</b><br/>{safe(student_name)}", styles["CCOneMeta"]),
                 Paragraph(f"<b>STUDENT ID</b><br/>{safe(student_id)}", styles["CCOneMeta"])],
                [Paragraph(f"<b>PROGRAM</b><br/>{safe(program)}", styles["CCOneMeta"]),
                 Paragraph(f"<b>DATE ENROLLED</b><br/>{safe(enrolled_date)}", styles["CCOneMeta"])],
            ],
            colWidths=[(page_width - left_margin - right_margin) / 2] * 2,
            style=TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F4F1F7")),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#B8AEC4")),
                ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D5CEDD")),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]),
        ),
        Spacer(1, 8),
        table,
        Spacer(1, 8),
        Paragraph(
            f"<b>Semester Units:</b> {' | '.join(summary_parts)}",
            styles["CCOneMeta"],
        ),
        Paragraph(
            f"<b>Year Units:</b> {' | '.join(year_parts)}"
            f" &nbsp; <b>Overall Total:</b> {total_display} units",
            styles["CCOneMeta"],
        ),
    ]

    def add_page_number(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 5.5)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawString(12 * mm, 7 * mm, "MPC Enrollment System")\n        canvas.drawRightString(page_width - 12 * mm, 7 * mm, f"Page {document.page}")
        canvas.restoreState()

    try:
        document = SimpleDocTemplate(
            output_path, pagesize=A4,
            rightMargin=right_margin, leftMargin=left_margin,
            topMargin=top_margin, bottomMargin=bottom_margin,
            title=f"Curriculum Checklist - {student_id}",
            author="MPC Enrollment System",
        )
        # Let long checklists flow onto additional A4 pages instead of
        # shrinking every row until the text becomes too small to print.
        document.build(story, onFirstPage=add_page_number,
                       onLaterPages=add_page_number)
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
