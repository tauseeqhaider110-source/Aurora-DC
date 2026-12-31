"""Local-only HTTP interface, using Python's standard library."""
import argparse, json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import hmac
import secrets
from .core import Register, ValidationError
from .export import workbook
from .demo import seed

def make_server(path, port=8765):
    register=Register(path)
    token=secrets.token_urlsafe(32)
    page=Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")
    class Handler(BaseHTTPRequestHandler):
        def respond(self, status, body, kind="application/json", filename=None):
            self.send_response(status)
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
            if filename: self.send_header("Content-Disposition",f'attachment; filename="{filename}"')
            self.end_headers(); self.wfile.write(body)
        def json(self,status,data): self.respond(status,json.dumps(data).encode())
        def local(self):
            # Protect the local app against DNS rebinding and cross-origin writes.
            allowed={f"localhost:{self.server.server_port}",f"127.0.0.1:{self.server.server_port}"}
            host=self.headers.get("Host","")
            origin=self.headers.get("Origin")
            return host in allowed and (not origin or origin==f"http://{host}")
        def do_GET(self):
            if not self.local(): return self.json(403,{"error":"Local host only"})
            route=urlsplit(self.path).path
            if route=="/": return self.respond(200,page.replace("__AURORA_TOKEN__",token).encode(),"text/html; charset=utf-8")
            if route=="/api/register": return self.json(200,register.snapshot())
            if route=="/api/export": return self.respond(200,workbook(register.snapshot()),"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","aurora-register.xlsx")
            return self.json(404,{"error":"Not found"})
        def do_POST(self):
            if not self.local() or not hmac.compare_digest(self.headers.get("X-Aurora-Token",""),token):
                return self.json(403,{"error":"Local request and session token required"})
            try:
                if self.headers.get_content_type()!="application/json": raise ValidationError("Expected application/json")
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=262144: raise ValidationError("Invalid request size")
                data=json.loads(self.rfile.read(size))
                if not isinstance(data,dict): raise ValidationError("Expected an object")
                route=urlsplit(self.path).path
                if route=="/api/transmittals": return self.json(201,register.submit(data))
                if route=="/api/review":
                    rid=data.get("revision_id")
                    if type(rid) is not int: raise ValidationError("Invalid revision ID")
                    register.review(rid,data.get("status"),data.get("note"))
                    return self.json(200,{"ok":True})
                return self.json(404,{"error":"Not found"})
            except (ValueError,UnicodeError,TypeError) as exc: return self.json(400,{"error":str(exc)})
    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    return server,token

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",default="data/aurora.sqlite3")
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--demo",action="store_true",help="Seed fictional data into an empty database")
    args=parser.parse_args()
    if args.demo: seed(Register(args.db))
    server,token=make_server(args.db,args.port)
    print(f"Aurora DC: http://127.0.0.1:{server.server_port}",flush=True)
    print(f"Local n8n request token (changes on restart): {token}",flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

if __name__=="__main__": main()
