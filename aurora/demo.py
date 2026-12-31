"""Fictional examples, generated relative to the current date."""
from datetime import date,timedelta
def seed(register):
    if register.snapshot()["revisions"]: raise ValueError("Demo requires an empty register")
    today=date.today()
    def day(n): return (today+timedelta(days=n)).isoformat()
    def item(ref,title,disc,kind,due,rev=0):
        return dict(reference=ref,title=title,discipline=disc,kind=kind,revision=rev,due=day(due))
    result=register.submit(dict(transmittal="DEMO-TX-001",sender="Fictional Meridian Contractor",received=day(-12),items=[
        item("DEMO-ARC-SD-001","Lobby reflected ceiling plan","ARC","Shop Drawing",-2),
        item("DEMO-STR-SD-002","Foundation reinforcement detail","STR","Shop Drawing",5),
        item("DEMO-MEP-MS-003","Lighting fixture material data","MEP","Material Submittal",3),
        item("DEMO-CIV-RFI-004","Drainage invert clarification","CIV","RFI",-4),
        item("DEMO-GEN-ITP-005","Inspection checklist","GEN","ITP",4)]))
    ids=result["revision_ids"]
    register.review(ids[0],"Revise and Resubmit","Synthetic review: coordination required.")
    register.review(ids[1],"Approved","Synthetic review: accepted.")
    register.review(ids[2],"Under Review","Synthetic review: technical screening.")
    register.submit(dict(transmittal="DEMO-TX-002",sender="Fictional Meridian Contractor",received=day(-1),items=[
        item("DEMO-ARC-SD-001","Lobby reflected ceiling plan","ARC","Shop Drawing",6,1)]))
