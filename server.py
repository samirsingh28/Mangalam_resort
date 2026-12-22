"""Zero-dependency Mangalam Resort server: static site + enquiry API."""
import json, mimetypes, os, uuid
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data", "enquiries.json")
BOOKINGS = os.path.join(ROOT, "data", "bookings.json")
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "").strip()
os.makedirs(os.path.dirname(DATA), exist_ok=True)
if not os.path.exists(DATA):
    open(DATA, "w", encoding="utf-8").write("[]")
if not os.path.exists(BOOKINGS):
    open(BOOKINGS, "w", encoding="utf-8").write("[]")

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

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length > 100_000:
            raise ValueError("Request too large")
        return json.loads(self.rfile.read(length) or b"{}")

    def admin_authorized(self):
        return bool(ADMIN_TOKEN) and self.headers.get("X-Admin-Token", "") == ADMIN_TOKEN

    def load_enquiries(self):
        with open(DATA, encoding="utf-8") as file:
            return json.load(file)

    def save_enquiries(self, enquiries):
        with open(DATA, "w", encoding="utf-8") as file:
            json.dump(enquiries, file, indent=2)

    def load_bookings(self):
        with open(BOOKINGS, encoding="utf-8") as file:
            return json.load(file)

    def save_bookings(self, bookings):
        with open(BOOKINGS, "w", encoding="utf-8") as file:
            json.dump(bookings, file, indent=2)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            return self.send_json(200, {"ok": True, "service": "mangalam-resort"})
        if parsed.path == "/api/admin/enquiries":
            if not self.admin_authorized():
                return self.send_json(401, {"error": "Admin authentication required."})
            return self.send_json(200, {"enquiries": self.load_enquiries()})
        if parsed.path == "/api/admin/bookings":
            if not self.admin_authorized():
                return self.send_json(401, {"error": "Admin authentication required."})
            return self.send_json(200, {"bookings": self.load_bookings()})
        return super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/admin/bookings":
            if not self.admin_authorized():
                return self.send_json(401, {"error": "Admin authentication required."})
            try:
                body = self.read_json()
                if not body.get("name") or not body.get("date") or not body.get("type"):
                    return self.send_json(400, {"error": "Name, booking type and date are required."})
                guests = int(body.get("guests", 1))
                if guests < 1 or guests > 2500:
                    return self.send_json(400, {"error": "Guest count must be between 1 and 2,500."})
                booking = {"id": str(uuid.uuid4()), "createdAt": datetime.now(timezone.utc).isoformat(), "name": str(body["name"])[:120], "phone": str(body.get("phone", ""))[:30], "type": str(body["type"])[:30], "date": str(body["date"])[:20], "guests": guests, "amount": str(body.get("amount", ""))[:20], "advance": str(body.get("advance", ""))[:20], "status": "tentative", "notes": str(body.get("notes", ""))[:1000]}
                bookings = self.load_bookings()
                bookings.append(booking)
                self.save_bookings(bookings)
                return self.send_json(201, {"ok": True, "booking": booking})
            except (ValueError, json.JSONDecodeError):
                return self.send_json(400, {"error": "Invalid booking request."})
        if parsed.path != "/api/enquiries":
            return self.send_json(404, {"error": "Not found"})
        try:
            body = self.read_json()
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
            enquiries = self.load_enquiries()
            enquiries.append(enquiry)
            self.save_enquiries(enquiries)
            return self.send_json(201, {"ok": True, "id": enquiry["id"]})
        except (ValueError, json.JSONDecodeError):
            return self.send_json(400, {"error": "Invalid request."})

    def do_PATCH(self):
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/admin/bookings/"):
            if not self.admin_authorized():
                return self.send_json(401, {"error": "Admin authentication required."})
            try:
                booking_id = parsed.path.rsplit("/", 1)[-1]
                body = self.read_json()
                allowed = {"tentative", "confirmed", "checked-in", "completed", "cancelled"}
                bookings = self.load_bookings()
                for booking in bookings:
                    if booking.get("id") == booking_id:
                        if body.get("status") not in allowed:
                            return self.send_json(400, {"error": "Invalid booking status."})
                        booking["status"] = body["status"]
                        self.save_bookings(bookings)
                        return self.send_json(200, {"ok": True, "booking": booking})
                return self.send_json(404, {"error": "Booking not found."})
            except (ValueError, json.JSONDecodeError):
                return self.send_json(400, {"error": "Invalid booking update."})
        if not parsed.path.startswith("/api/admin/enquiries/"):
            return self.send_json(404, {"error": "Not found"})
        if not self.admin_authorized():
            return self.send_json(401, {"error": "Admin authentication required."})
        try:
            enquiry_id = parsed.path.rsplit("/", 1)[-1]
            body = self.read_json()
            allowed = {"new", "contacted", "confirmed", "cancelled"}
            status = str(body.get("status", "new"))
            if status not in allowed:
                return self.send_json(400, {"error": "Invalid enquiry status."})
            enquiries = self.load_enquiries()
            for enquiry in enquiries:
                if enquiry.get("id") == enquiry_id:
                    enquiry["status"] = status
                    self.save_enquiries(enquiries)
                    return self.send_json(200, {"ok": True, "enquiry": enquiry})
            return self.send_json(404, {"error": "Enquiry not found."})
        except (ValueError, json.JSONDecodeError):
            return self.send_json(400, {"error": "Invalid request."})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "3000"))
    print(f"Mangalam Resort running at http://localhost:{port}")
    ThreadingHTTPServer(("", port), Handler).serve_forever()
