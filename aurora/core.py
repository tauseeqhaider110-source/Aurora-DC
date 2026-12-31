"""SQLite-backed document register and immutable revision/review history."""
import sqlite3
from datetime import date, datetime, timezone
from contextlib import contextmanager
from pathlib import Path
import re

TYPES = ("Shop Drawing", "Material Submittal", "RFI", "ITP", "Method Statement", "Correspondence")
STATUSES = ("Submitted", "Under Review", "Approved", "Approved with Comments", "Revise and Resubmit", "Rejected")
FINAL = STATUSES[2:]
DISCIPLINES = ("ARC", "STR", "MEP", "CIV", "GEN")
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS documents(
 id INTEGER PRIMARY KEY, reference TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
 discipline TEXT NOT NULL, kind TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS transmittals(
 id INTEGER PRIMARY KEY, reference TEXT UNIQUE NOT NULL, sender TEXT NOT NULL,
 received TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS revisions(
 id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES documents(id),
 transmittal_id INTEGER NOT NULL REFERENCES transmittals(id),
 revision INTEGER NOT NULL CHECK(revision>=0), received TEXT NOT NULL,
 due TEXT NOT NULL, status TEXT NOT NULL, UNIQUE(document_id, revision));
CREATE TABLE IF NOT EXISTS events(
 id INTEGER PRIMARY KEY, revision_id INTEGER NOT NULL REFERENCES revisions(id),
 recorded TEXT NOT NULL, status TEXT NOT NULL, note TEXT NOT NULL);
"""
class ValidationError(ValueError): pass

def field(data, key, maxlen=200):
    v = data.get(key)
    if not isinstance(v, str) or not v.strip() or len(v.strip()) > maxlen:
        raise ValidationError(f"{key} must be non-empty text (maximum {maxlen} characters)")
    return v.strip()

def reference(data, key):
    v = field(data, key, 80).upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9._/-]*", v):
        raise ValidationError(f"Invalid {key}")
    return v

def iso(value):
    try:
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError()
        return value
    except (TypeError, ValueError):
        raise ValidationError("Dates must use YYYY-MM-DD") from None

def now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")

class Register:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as con: con.executescript(SCHEMA)

    @contextmanager
    def connection(self):
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        try:
            yield con
            con.commit()
        except:
            con.rollback()
            raise
        finally:
            con.close()

    def submit(self, data):
        if not isinstance(data, dict): raise ValidationError("Expected an object")
        ref = reference(data, "transmittal")
        sender = field(data, "sender")
        received = iso(data.get("received"))
        items = data.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= 100:
            raise ValidationError("Provide 1–100 document items")
        with self.connection() as con:
            con.execute("BEGIN IMMEDIATE")
            if con.execute("SELECT 1 FROM transmittals WHERE reference=?", (ref,)).fetchone():
                raise ValidationError("Transmittal reference already exists")
            tid = con.execute("INSERT INTO transmittals(reference,sender,received) VALUES (?,?,?)",
                              (ref,sender,received)).lastrowid
            ids = []
            for item in items:
                if not isinstance(item, dict): raise ValidationError("Invalid document item")
                docref = reference(item, "reference")
                title = field(item, "title")
                discipline, kind = item.get("discipline"), item.get("kind")
                if discipline not in DISCIPLINES or kind not in TYPES:
                    raise ValidationError("Invalid discipline or document type")
                rev = item.get("revision")
                if type(rev) is not int or not 0 <= rev <= 999:
                    raise ValidationError("Revision must be an integer from 0 to 999")
                due = iso(item.get("due"))
                if due < received: raise ValidationError("Due date precedes received date")
                doc = con.execute("SELECT * FROM documents WHERE reference=?", (docref,)).fetchone()
                if doc:
                    did = doc["id"]
                    if (doc["title"],doc["discipline"],doc["kind"]) != (title,discipline,kind):
                        raise ValidationError("Existing document metadata must match")
                    latest = con.execute("SELECT MAX(revision) FROM revisions WHERE document_id=?", (did,)).fetchone()[0]
                    if latest is not None and rev <= latest:
                        raise ValidationError("Revision must exceed latest registered revision")
                else:
                    did = con.execute("INSERT INTO documents(reference,title,discipline,kind) VALUES (?,?,?,?)",
                                      (docref,title,discipline,kind)).lastrowid
                rid = con.execute("INSERT INTO revisions(document_id,transmittal_id,revision,received,due,status) VALUES (?,?,?,?,?,?)",
                                  (did,tid,rev,received,due,"Submitted")).lastrowid
                con.execute("INSERT INTO events(revision_id,recorded,status,note) VALUES (?,?,?,?)",
                            (rid,now(),"Submitted","Registered via "+ref))
                ids.append(rid)
            return {"transmittal":ref,"revision_ids":ids}

    def review(self, rid, status, note):
        if status not in STATUSES[1:]: raise ValidationError("Invalid review status")
        note = field({"note":note},"note",2000)
        with self.connection() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT * FROM revisions WHERE id=?", (rid,)).fetchone()
            if not row: raise ValidationError("Unknown revision")
            latest = con.execute("SELECT MAX(revision) FROM revisions WHERE document_id=?", (row["document_id"],)).fetchone()[0]
            if row["revision"] != latest: raise ValidationError("Superseded revision cannot be reviewed")
            if row["status"] in FINAL or row["status"] == status:
                raise ValidationError("Review already recorded or closed; register a new revision")
            con.execute("UPDATE revisions SET status=? WHERE id=?", (status,rid))
            con.execute("INSERT INTO events(revision_id,recorded,status,note) VALUES (?,?,?,?)",
                        (rid,now(),status,note))

    def snapshot(self, as_of=None):
        today = iso(as_of) if as_of else date.today().isoformat()
        with self.connection() as con:
            con.execute("BEGIN")
            rows = [dict(r) for r in con.execute("""
              SELECT r.*,d.reference,d.title,d.discipline,d.kind,t.reference AS transmittal,t.sender,
              r.revision=(SELECT MAX(z.revision) FROM revisions z WHERE z.document_id=d.id) AS is_latest
              FROM revisions r JOIN documents d ON d.id=r.document_id
              JOIN transmittals t ON t.id=r.transmittal_id ORDER BY d.reference,r.revision DESC
            """)]
            tx = [dict(r) for r in con.execute("SELECT * FROM transmittals ORDER BY id DESC")]
            events = [dict(r) for r in con.execute("SELECT * FROM events ORDER BY id DESC")]
        for r in rows:
            r["overdue"] = bool(r["is_latest"] and r["status"] not in FINAL and r["due"] < today)
        latest = [r for r in rows if r["is_latest"]]
        return {"as_of":today,"revisions":rows,"transmittals":tx,"events":events,
                "kpis":{"documents":len(latest),"pending":sum(r["status"] not in FINAL for r in latest),
                        "approved":sum(r["status"] in FINAL[:2] for r in latest),
                        "overdue":sum(r["overdue"] for r in latest),
                        "resubmit":sum(r["status"] in FINAL[2:] for r in latest)}}
