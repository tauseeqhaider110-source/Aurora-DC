import copy, json, threading, unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from io import BytesIO
from openpyxl import load_workbook
from aurora.core import Register,ValidationError
from aurora.demo import seed
from aurora.export import workbook
from aurora.server import make_server

class RegisterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"test.sqlite3"
        self.reg=Register(self.path)
        self.payload=json.loads(Path("examples/transmittal.json").read_text())
    def test_intake(self):
        ids=self.reg.submit(self.payload)["revision_ids"]
        self.assertEqual(len(ids),2)
        s=self.reg.snapshot("2027-01-15")
        self.assertEqual(s["kpis"],dict(documents=2,pending=2,approved=0,overdue=2,resubmit=0))
        self.assertEqual(len(s["transmittals"]),1)
    def test_duplicate_transmittal(self):
        self.reg.submit(self.payload)
        with self.assertRaises(ValidationError): self.reg.submit(self.payload)
    def test_atomic_rejection(self):
        self.payload["items"][1]["due"]="2026-01-01"
        with self.assertRaises(ValidationError): self.reg.submit(self.payload)
        s=self.reg.snapshot()
        self.assertEqual(s["transmittals"],[])
        self.assertEqual(s["revisions"],[])
    def test_revision_history(self):
        rid=self.reg.submit(self.payload)["revision_ids"][0]
        self.reg.review(rid,"Revise and Resubmit","Clarify")
        p=copy.deepcopy(self.payload);p["transmittal"]="DEMO-TX-101";p["items"]=p["items"][:1]
        p["items"][0]["revision"]=1
        new=self.reg.submit(p)["revision_ids"][0]
        s=self.reg.snapshot("2027-01-15")
        self.assertEqual(len(s["revisions"]),3)
        self.assertEqual(s["kpis"]["documents"],2)
        self.assertEqual(s["kpis"]["resubmit"],0)
        with self.assertRaises(ValidationError): self.reg.review(rid,"Approved","Old")
        self.reg.review(new,"Approved","Accepted")
        self.assertEqual(self.reg.snapshot()["kpis"]["approved"],1)
    def test_duplicate_revision(self):
        self.reg.submit(self.payload);self.payload["transmittal"]="DEMO-TX-101"
        with self.assertRaises(ValidationError): self.reg.submit(self.payload)
        self.assertEqual(len(self.reg.snapshot()["transmittals"]),1)
    def test_final_decision(self):
        rid=self.reg.submit(self.payload)["revision_ids"][0]
        self.reg.review(rid,"Under Review","Checking")
        self.reg.review(rid,"Approved with Comments","Accepted")
        with self.assertRaises(ValidationError): self.reg.review(rid,"Rejected","Change")
        self.assertEqual(len(self.reg.snapshot()["events"]),4)
    def test_due_today_not_overdue(self):
        self.reg.submit(self.payload)
        self.assertEqual(self.reg.snapshot("2027-01-14")["kpis"]["overdue"],0)
    def test_demo(self):
        seed(self.reg)
        s=self.reg.snapshot()
        self.assertEqual(s["kpis"],dict(documents=5,pending=4,approved=1,overdue=1,resubmit=0))
        self.assertEqual(len(s["revisions"]),6)
    def test_export(self):
        self.payload["items"][0]["title"]="=1+1"
        self.reg.submit(self.payload)
        wb=load_workbook(BytesIO(workbook(self.reg.snapshot())))
        self.assertEqual(wb.sheetnames,["KPI","MDR","Revision History","Transmittals","Review History"])
        self.assertEqual(wb["MDR"]["B2"].value,"=1+1")
        self.assertEqual(wb["MDR"]["B2"].data_type,"s")
    def test_sql_injection_reference(self):
        self.payload["items"][0]["reference"]="X';DROP TABLE documents;--"
        with self.assertRaises(ValidationError): self.reg.submit(self.payload)
        self.assertEqual(self.reg.snapshot()["revisions"],[])
    def test_metadata_change_rejected(self):
        self.reg.submit(self.payload)
        self.payload["transmittal"]="DEMO-TX-101"
        self.payload["items"]=self.payload["items"][:1]
        self.payload["items"][0].update(title="Changed",revision=1)
        with self.assertRaises(ValidationError): self.reg.submit(self.payload)

class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.server,self.token=make_server(Path(self.tmp.name)/"http.sqlite3",0)
        self.addCleanup(self.server.server_close)
        thread=threading.Thread(target=self.server.serve_forever,daemon=True);thread.start()
        self.addCleanup(thread.join,2)
        self.addCleanup(self.server.shutdown)
        self.base=f"http://127.0.0.1:{self.server.server_port}"
        self.payload=json.loads(Path("examples/transmittal.json").read_text())
    def request(self,path,body=None,headers=None):
        data=None if body is None else json.dumps(body).encode()
        return urlopen(Request(self.base+path,data=data,headers=headers or {}),timeout=3)
    def test_dashboard(self):
        with self.request("/") as r: self.assertIn(b"Master document register",r.read())
    def test_http_intake_review_export(self):
        headers={"Content-Type":"application/json","X-Aurora-Token":self.token}
        with self.request("/api/transmittals",self.payload,headers) as r:
            self.assertEqual(r.status,201);rid=json.load(r)["revision_ids"][0]
        with self.request("/api/review",dict(revision_id=rid,status="Approved",note="OK"),headers) as r:
            self.assertTrue(json.load(r)["ok"])
        with self.request("/api/register") as r: self.assertEqual(json.load(r)["kpis"]["approved"],1)
        with self.request("/api/export") as r: self.assertEqual(load_workbook(BytesIO(r.read()))["MDR"].max_row,3)
    def test_missing_token(self):
        with self.assertRaises(HTTPError) as e: self.request("/api/transmittals",self.payload,{"Content-Type":"application/json"})
        self.assertEqual(e.exception.code,403)
    def test_untrusted_origin(self):
        with self.assertRaises(HTTPError) as e: self.request("/api/transmittals",self.payload,{"Content-Type":"application/json","X-Aurora-Token":self.token,"Origin":"https://example.org"})
        self.assertEqual(e.exception.code,403)
    def test_bad_data(self):
        with self.assertRaises(HTTPError) as e: self.request("/api/transmittals",[],{"Content-Type":"application/json","X-Aurora-Token":self.token})
        self.assertEqual(e.exception.code,400)

if __name__=="__main__": unittest.main()
