"""Zero-dependency Mangalam Resort server: static site + enquiry API."""
import json, mimetypes, os, uuid
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data", "enquiries.json")
os.makedirs(os.path.dirname(DATA), exist_ok=True)
if not os.path.exists(DATA):
    open(DATA, "w", encoding="utf-8").write("[]")

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def send_json(self, status, payload):
        encoded = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        if self.path == "/api/health":
            return self.send_json(200, {"ok": True, "service": "mangalam-resort"})
        return super().do_GET()

    def do_POST(self):
        if self.path != "/api/enquiries":
            return self.send_json(404, {"error": "Not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 100_000:
                return self.send_json(413, {"error": "Request too large"})
            body = json.loads(self.rfile.read(length) or b"{}")
            if not body.get("name") or not body.get("email"):
                return self.send_json(400, {"error": "Name and email are required."})
            guests = body.get("guests", "")
            if guests != "":
                try:
                    if int(guests) < 1 or int(guests) > 2500 or str(guests).strip() != str(int(guests)):
                        return self.send_json(400, {"error": "Our resort has a maximum guest occupancy of 2,500 guests. Please enter a number within this limit."})
                except (TypeError, ValueError):
                    return self.send_json(400, {"error": "Our resort has a maximum guest occupancy of 2,500 guests. Please enter a number within this limit."})
            enquiry = {"id": str(uuid.uuid4()), "receivedAt": datetime.now(timezone.utc).isoformat(), "name": str(body["name"])[:120], "email": str(body["email"])[:180], "arrival": str(body.get("arrival", ""))[:20], "guests": str(body.get("guests", ""))[:3], "message": str(body.get("message", ""))[:2000]}
            with open(DATA, encoding="utf-8") as file:
                enquiries = json.load(file)
            enquiries.append(enquiry)
            with open(DATA, "w", encoding="utf-8") as file:
                json.dump(enquiries, file, indent=2)
            return self.send_json(201, {"ok": True, "id": enquiry["id"]})
        except (ValueError, json.JSONDecodeError):
            return self.send_json(400, {"error": "Invalid request."})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "3000"))
    print(f"Mangalam Resort running at http://localhost:{port}")
    ThreadingHTTPServer(("", port), Handler).serve_forever()
