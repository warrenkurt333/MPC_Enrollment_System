"""Print-ready MPC EAF / Registration Form renderer."""
import html
import os
import tempfile
import webbrowser


def open_eaf_print_preview(data):
    enrollment = data["enrollment"]
    subjects = data.get("subjects", [])
    fee_items = data.get("fee_items", [])

    def esc(value):
        return html.escape(str(value if value is not None else ""))

    subject_rows = "".join(
        "<tr>"
        f"<td>{esc(row[0])}</td><td>{esc(row[1])}</td>"
        f"<td>{esc(row[1])}</td><td class='center'>{esc(row[2])}</td>"
        f"<td>{esc(row[3] or 'To be announced')}</td>"
        "<td></td><td></td>"
        "</tr>"
        for row in subjects
    ) or "<tr><td colspan='7' class='center'>No subject records</td></tr>"

    categories = {
        "Tuition Fee": [], "Laboratory Fee": [],
        "Miscellaneous Fee": [], "Others Fee": []
    }
    for item in fee_items:
        categories.setdefault(item[0], []).append(item)

    fee_rows = []
    for category, items in categories.items():
        amount = sum(float(item[2] or 0) for item in items)
        descriptions = ", ".join(item[1] for item in items)
        fee_rows.append(
            f"<tr><td>{esc(category)}</td><td>{esc(descriptions)}</td>"
            f"<td class='money'>₱{amount:,.2f}</td></tr>"
        )
    total = sum(float(item[2] or 0) for item in fee_items)
    upon = float(enrollment[10] or 0)
    balance = float(enrollment[11] or 0)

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
<div><b>Date Released:</b> {esc(enrollment[12])}</div>
<div><b>School Year:</b> {esc(enrollment[5])}</div>
<div><b>Semester:</b> {esc(enrollment[6])}</div>
<div><b>Student ID:</b> {esc(enrollment[1])}</div>
<div><b>Student Name:</b> {esc(enrollment[2])}</div>
<div><b>Program:</b> {esc(enrollment[8] or enrollment[3])}</div>
<div><b>Year / Section:</b> {esc(enrollment[4])} / __________</div>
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
