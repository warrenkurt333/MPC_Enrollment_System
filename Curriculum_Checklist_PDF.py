"""PDF export for the student's curriculum checklist."""

import html
import os
from tkinter import filedialog, messagebox

def export_curriculum_checklist_pdf(
    subjects,
    student_name,
    student_id,
    program,
    parent=None,
):
    """Save the supplied student curriculum rows as a PDF checklist.

    Expected subject tuple layout follows get_student_curriculum_grades():
    code at 1, title at 2, units at 3, year at 4, semester at 5,
    prerequisite at 6, corequisite at 7, released grade at 9.
    """
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER, TA_RIGHT
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import (
            SimpleDocTemplate,
            Paragraph,
            Spacer,
            Table,
            TableStyle,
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
            "Curriculum Checklist",
            "No curriculum subjects found.",
            parent=parent,
        )
        return None

    default_name = f"Curriculum_Checklist_{student_id}.pdf"
    output_path = filedialog.asksaveasfilename(
        parent=parent,
        title="Save Curriculum Checklist as PDF",
        initialfile=default_name,
        defaultextension=".pdf",
        filetypes=[("PDF files", "*.pdf")],
    )
    if not output_path:
        return None

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="ChecklistTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=16,
        leading=19,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#352447"),
        spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        name="ChecklistMeta",
        parent=styles["Normal"],
        fontSize=9,
        leading=12,
    ))
    styles.add(ParagraphStyle(
        name="ChecklistYear",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=colors.HexColor("#352447"),
        spaceBefore=9,
        spaceAfter=4,
        keepWithNext=True,
    ))
    styles.add(ParagraphStyle(
        name="ChecklistSemester",
        parent=styles["Heading3"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=11,
        textColor=colors.HexColor("#8A6D00"),
        spaceBefore=5,
        spaceAfter=3,
        keepWithNext=True,
    ))
    styles.add(ParagraphStyle(
        name="ChecklistCell",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=7,
        leading=9,
        spaceAfter=0,
    ))
    styles.add(ParagraphStyle(
        name="ChecklistCellCenter",
        parent=styles["ChecklistCell"],
        alignment=TA_CENTER,
    ))
    styles.add(ParagraphStyle(
        name="ChecklistHeader",
        parent=styles["ChecklistCell"],
        fontName="Helvetica-Bold",
        alignment=TA_CENTER,
        textColor=colors.white,
    ))

    def safe(value):
        return html.escape(str(value if value is not None else ""))

    def unit_value(value):
        try:
            number = float(value or 0)
            return int(number) if number.is_integer() else number
        except (TypeError, ValueError):
            return value if value is not None else 0

    grouped = {}
    for subject in subjects:
        year = str(subject[4] or "Unspecified Year")
        semester = str(subject[5] or "Unspecified Semester")
        grouped.setdefault(year, {}).setdefault(semester, []).append(subject)

    story = [
        Paragraph("MPC - CURRICULUM CHECKLIST", styles["ChecklistTitle"]),
        Paragraph(
            f"<b>Student Name:</b> {safe(student_name)}"
            f" &nbsp;&nbsp; <b>Student ID:</b> {safe(student_id)}"
            f" &nbsp;&nbsp; <b>Program:</b> {safe(program)}",
            styles["ChecklistMeta"],
        ),
        Spacer(1, 5 * mm),
    ]

    headers = [
        "Grade",
        "Subject Code",
        "Subject Title",
        "Units",
        "Prerequisite",
        "Corequisite",
    ]
    column_widths = [18 * mm, 27 * mm, 75 * mm, 16 * mm, 55 * mm, 55 * mm]

    for year, semesters in grouped.items():
        story.append(Paragraph(safe(year), styles["ChecklistYear"]))
        year_total_units = 0

        for semester, semester_subjects in semesters.items():
            story.append(Paragraph(safe(semester), styles["ChecklistSemester"]))
            semester_units = sum(unit_value(row[3]) for row in semester_subjects)
            year_total_units += semester_units

            table_data = [[
                Paragraph(safe(label), styles["ChecklistHeader"])
                for label in headers
            ]]
            for subject in semester_subjects:
                grade = subject[9] if subject[9] not in (None, "") else "—"
                values = [
                    Paragraph(safe(grade), styles["ChecklistCellCenter"]),
                    Paragraph(safe(subject[1]), styles["ChecklistCell"]),
                    Paragraph(safe(subject[2]), styles["ChecklistCell"]),
                    Paragraph(safe(unit_value(subject[3])), styles["ChecklistCellCenter"]),
                    Paragraph(safe(subject[6] or "—"), styles["ChecklistCell"]),
                    Paragraph(safe(subject[7] or "—"), styles["ChecklistCell"]),
                ]
                table_data.append(values)

            checklist_table = Table(
                table_data,
                colWidths=column_widths,
                repeatRows=1,
                hAlign="LEFT",
            )
            checklist_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#352447")),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#777777")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (0, 1), (0, -1), "CENTER"),
                ("ALIGN", (3, 1), (3, -1), "CENTER"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                    colors.white,
                    colors.HexColor("#F8F6FA"),
                ]),
            ]))
            story.extend([
                checklist_table,
                Paragraph(
                    f"<b>Semester Total: {safe(semester_units)} units</b>",
                    ParagraphStyle(
                        name=f"SemesterTotal{len(story)}",
                        parent=styles["ChecklistMeta"],
                        alignment=TA_RIGHT,
                        spaceBefore=2,
                        spaceAfter=5,
                    ),
                ),
            ])

        story.append(Paragraph(
            f"<b>Total Units for {safe(year)}: {safe(year_total_units)}</b>",
            ParagraphStyle(
                name=f"YearTotal{len(story)}",
                parent=styles["ChecklistMeta"],
                fontName="Helvetica-Bold",
                alignment=TA_RIGHT,
                textColor=colors.HexColor("#352447"),
                spaceBefore=3,
                spaceAfter=7,
            ),
        ))

    def add_page_number(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawRightString(
            document.pagesize[0] - 12 * mm,
            7 * mm,
            f"Page {document.page}",
        )
        canvas.restoreState()

    try:
        document = SimpleDocTemplate(
            output_path,
            pagesize=landscape(A4),
            rightMargin=12 * mm,
            leftMargin=12 * mm,
            topMargin=12 * mm,
            bottomMargin=14 * mm,
            title=f"Curriculum Checklist - {student_id}",
            author="MPC Enrollment System",
        )
        document.build(
            story,
            onFirstPage=add_page_number,
            onLaterPages=add_page_number,
        )
    except Exception as exc:
        messagebox.showerror(
            "PDF Export Failed",
            f"Could not create the curriculum PDF:\n{exc}",
            parent=parent,
        )
        return None

    messagebox.showinfo(
        "PDF Export Complete",
        f"Curriculum Checklist PDF saved successfully:\n{output_path}",
        parent=parent,
    )
    return output_path
