"""Create a spreadsheet with a safe text-only treatment of user-entered cells."""
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

def workbook(snapshot):
    wb = Workbook()
    wb.remove(wb.active)
    def sheet(name, keys, records):
        ws = wb.create_sheet(name)
        ws.append(keys)
        for cell in ws[1]:
            cell.font = Font(bold=True,color="FFFFFF")
            cell.fill = PatternFill("solid",fgColor="203B4A")
        for record in records:
            ws.append([record.get(k) for k in keys])
            for cell in ws[ws.max_row]:
                if isinstance(cell.value,str):
                    cell.data_type="s"
        ws.freeze_panes="A2"
        ws.auto_filter.ref=ws.dimensions
        for i,key in enumerate(keys,1):
            ws.column_dimensions[get_column_letter(i)].width=min(45,max(15,len(key)+4))
    sheet("KPI",["metric","count"],[{"metric":k,"count":v} for k,v in snapshot["kpis"].items()])
    sheet("MDR",["reference","title","discipline","kind","revision","status","received","due","overdue","transmittal","sender"],
          [r for r in snapshot["revisions"] if r["is_latest"]])
    sheet("Revision History",["id","reference","title","revision","status","received","due","is_latest","transmittal"],snapshot["revisions"])
    sheet("Transmittals",["id","reference","sender","received"],snapshot["transmittals"])
    sheet("Review History",["id","revision_id","recorded","status","note"],snapshot["events"])
    out=BytesIO(); wb.save(out); return out.getvalue()
