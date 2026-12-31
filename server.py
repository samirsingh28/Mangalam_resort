"""Zero-dependency Mangalam Resort server: static site + enquiry API."""
import json, mimetypes, os, uuid, threading
from datetime import datetime, timezone, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data", "enquiries.json")
BOOKINGS = os.path.join(ROOT, "data", "bookings.json")
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "").strip()
BOOKING_LOCK = threading.Lock()
ROOMS = [str(number) for number in range(101, 111)]
FACILITIES = ["whole_resort", "lawn", "hall", "swimming_pool"]
os.makedirs(os.path.dirname(DATA), exist_ok=True)
if not os.path.exists(DATA):
    open(DATA, "w", encoding="utf-8").write("[]")
if not os.path.exists(BOOKINGS):
    open(BOOKINGS, "w", encoding="utf-8").write("[]")

def parse_date(value):
    return datetime.strptime(str(value), "%Y-%m-%d").date()

def overlaps(start_a, end_a, start_b, end_b):
    return start_a < end_b and start_b < end_a

def booking_facilities(booking):
    category = str(booking.get("category", booking.get("type", ""))).lower().replace(" ", "_")
    if category in {"whole_resort", "whole", "resort"}:
        return set(FACILITIES + [f"room_{room}" for room in ROOMS])
    if category in {"rooms", "room", "individual_rooms"}:
        rooms = booking.get("roomNumbers") or booking.get("rooms") or []
        if isinstance(rooms, str):
            rooms = [room.strip() for room in rooms.split(",") if room.strip()]
        return {f"room_{room}" for room in rooms}
    return {category}

def booking_range(booking):
    start = booking.get("checkIn", booking.get("date"))
    end = booking.get("checkOut") or start
    return parse_date(start), parse_date(end) if end != start else parse_date(start) + timedelta(days=1)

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

    def confirmed_conflicts(self, bookings, candidate, exclude_id=""):
        candidate_start, candidate_end = booking_range(candidate)
        candidate_facilities = booking_facilities(candidate)
        conflicts = []
        for booking in bookings:
            if booking.get("id") == exclude_id or booking.get("status") != "confirmed":
                continue
            try:
                start, end = booking_range(booking)
            except (TypeError, ValueError):
                continue
            if overlaps(candidate_start, candidate_end, start, end) and candidate_facilities.intersection(booking_facilities(booking)):
                conflicts.append(booking)
        return conflicts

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
        if parsed.path == "/api/availability":
            query = parse_qs(parsed.query)
            month = query.get("month", [""])[0]
            check_in = query.get("checkIn", [""])[0]
            check_out = query.get("checkOut", [""])[0] or check_in
            try:
                if month:
                    start = parse_date(f"{month}-01")
                    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
                    check_in, check_out = start.isoformat(), end.isoformat()
                else:
                    start, end = parse_date(check_in), parse_date(check_out)
                if end <= start:
                    return self.send_json(400, {"error": "Check-out must be after check-in."})
                confirmed = [b for b in self.load_bookings() if b.get("status") == "confirmed"]
                def availability_for(day_start, day_end):
                    result = {facility: True for facility in FACILITIES}
                    result.update({f"room_{room}": True for room in ROOMS})
                    for booking in confirmed:
                        b_start, b_end = booking_range(booking)
                        if overlaps(day_start, day_end, b_start, b_end):
                            for facility in booking_facilities(booking):
                                result[facility] = False
                    return result
                availability = availability_for(start, end)
                days = {}
                cursor = start
                while cursor < end:
                    day_end = cursor + timedelta(days=1)
                    days[cursor.isoformat()] = availability_for(cursor, day_end)
                    cursor = day_end
                return self.send_json(200, {"checkIn": check_in, "checkOut": check_out, "availability": availability, "days": days, "rooms": ROOMS})
            except (TypeError, ValueError):
                return self.send_json(400, {"error": "Use valid check-in and check-out dates."})
        return super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/admin/bookings":
            if not self.admin_authorized():
                return self.send_json(401, {"error": "Admin authentication required."})
            try:
                body = self.read_json()
                category = body.get("category") or body.get("type")
                raw_check_in = body.get("checkIn") or body.get("date")
                if not body.get("name") or not category or not raw_check_in:
                    return self.send_json(400, {"error": "Name, booking category and check-in date are required."})
                guests = int(body.get("guests", 1))
                if guests < 1 or guests > 2500:
                    return self.send_json(400, {"error": "Guest count must be between 1 and 2,500."})
                check_in = parse_date(raw_check_in)
                check_out = parse_date(body.get("checkOut") or raw_check_in)
                if check_out <= check_in:
                    return self.send_json(400, {"error": "Check-out must be after check-in."})
                allowed_categories = {"whole_resort", "lawn", "hall", "swimming_pool", "room", "rooms", "individual_rooms"}
                aliases = {"banquet": "hall", "event": "hall", "restaurant": "hall", "pool": "swimming_pool"}
                normalized_category = aliases.get(str(category).lower().replace(" ", "_"), str(category).lower().replace(" ", "_"))
                if normalized_category not in allowed_categories:
                    return self.send_json(400, {"error": "Choose a valid booking category."})
                if str(body.get("status", "tentative")) not in {"tentative", "confirmed", "checked-in", "completed", "cancelled"}:
                    return self.send_json(400, {"error": "Invalid booking status."})
                room_numbers = body.get("roomNumbers", [])
                if isinstance(room_numbers, str):
                    room_numbers = [room.strip() for room in room_numbers.split(",") if room.strip()]
                if normalized_category in {"room", "rooms", "individual_rooms"} and not set(room_numbers).issubset(set(ROOMS)):
                    return self.send_json(400, {"error": "Select valid room numbers."})
                if normalized_category in {"room", "rooms", "individual_rooms"} and not room_numbers:
                    return self.send_json(400, {"error": "Select at least one room."})
                booking = {"id": str(uuid.uuid4()), "createdAt": datetime.now(timezone.utc).isoformat(), "name": str(body["name"])[:120], "phone": str(body.get("phone", ""))[:30], "category": normalized_category, "checkIn": check_in.isoformat(), "checkOut": check_out.isoformat(), "roomNumbers": room_numbers, "guests": guests, "amount": str(body.get("amount", ""))[:20], "advance": str(body.get("advance", ""))[:20], "paymentStatus": str(body.get("paymentStatus", "unpaid"))[:20], "status": str(body.get("status", "tentative"))[:20], "notes": str(body.get("notes", ""))[:1000]}
                with BOOKING_LOCK:
                    bookings = self.load_bookings()
                    if booking["status"] == "confirmed" and self.confirmed_conflicts(bookings, booking):
                        return self.send_json(409, {"error": "This booking conflicts with an existing confirmed facility booking."})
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
            enquiry = {"id": str(uuid.uuid4()), "receivedAt": datetime.now(timezone.utc).isoformat(), "name": str(body["name"])[:120], "email": str(body["email"])[:180], "phone": str(body.get("phone", ""))[:30], "arrival": str(body.get("arrival", body.get("checkIn", "")))[:20], "checkIn": str(body.get("checkIn", ""))[:20], "checkOut": str(body.get("checkOut", ""))[:20], "category": str(body.get("category", ""))[:30], "roomNumbers": str(body.get("roomNumbers", ""))[:30], "guests": str(body.get("guests", ""))[:4], "message": str(body.get("message", ""))[:2000]}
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
                        if "status" in body and body["status"] not in allowed:
                            return self.send_json(400, {"error": "Invalid booking status."})
                        candidate = dict(booking)
                        for key in ("name", "phone", "category", "checkIn", "checkOut", "roomNumbers", "guests", "amount", "advance", "paymentStatus", "notes"):
                            if key in body:
                                candidate[key] = body[key]
                        if "category" in candidate:
                            candidate["category"] = {"banquet":"hall","event":"hall","restaurant":"hall","pool":"swimming_pool"}.get(str(candidate["category"]).lower().replace(" ", "_"), str(candidate["category"]).lower().replace(" ", "_"))
                        if candidate.get("category") not in {"whole_resort", "lawn", "hall", "swimming_pool", "room", "rooms", "individual_rooms"}:
                            return self.send_json(400, {"error": "Choose a valid booking category."})
                        candidate_rooms = candidate.get("roomNumbers", [])
                        if isinstance(candidate_rooms, str):
                            candidate_rooms = [room.strip() for room in candidate_rooms.split(",") if room.strip()]
                            candidate["roomNumbers"] = candidate_rooms
                        if candidate.get("category") in {"room", "rooms", "individual_rooms"} and (not candidate_rooms or not set(candidate_rooms).issubset(set(ROOMS))):
                            return self.send_json(400, {"error": "Select valid room numbers."})
                        if "checkIn" in body or "checkOut" in body:
                            candidate["checkIn"] = parse_date(candidate.get("checkIn", candidate.get("date"))).isoformat()
                            candidate["checkOut"] = parse_date(candidate.get("checkOut", candidate["checkIn"])).isoformat()
                            if candidate["checkOut"] <= candidate["checkIn"]:
                                return self.send_json(400, {"error": "Check-out must be after check-in."})
                        if "guests" in candidate and not 1 <= int(candidate["guests"]) <= 2500:
                            return self.send_json(400, {"error": "Guest count must be between 1 and 2,500."})
                        candidate_status = body.get("status", booking.get("status", "tentative"))
                        candidate["status"] = candidate_status
                        if candidate_status == "confirmed" and self.confirmed_conflicts(bookings, candidate, exclude_id=booking_id):
                            return self.send_json(409, {"error": "Cannot confirm: dates conflict with another confirmed facility booking."})
                        booking.update(candidate)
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
