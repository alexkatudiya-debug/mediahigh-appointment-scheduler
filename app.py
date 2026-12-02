from flask import Flask, jsonify, request, render_template_string
from scheduler.repository import AppointmentRepository, BookingError, ValidationError
from scheduler.service import AppointmentService, BusinessConfig

PAGE = """
<!doctype html><html><head><meta charset="utf-8"><title>Mediahigh Scheduler</title>
<style>
body{font-family:Arial;background:#f3f6fb;color:#18243a;margin:0}
main{max-width:700px;margin:50px auto;background:white;padding:30px;border-radius:15px}
h1{color:#17477d}label{display:block;margin:14px 0 6px}
input,select,button{padding:11px;border:1px solid #ccd4e0;border-radius:7px}
button{background:#185abd;color:white;border:0;cursor:pointer}
#result{margin-top:18px;white-space:pre-wrap}
</style></head><body><main><h1>Mediahigh Appointment Scheduler</h1>
<p>Book an appointment with the Gujarati News Portal.</p>
<label>Date</label><input id="date" type="date"><button onclick="loadSlots()">Show slots</button>
<p id="slotCount"></p><label>Your name</label><input id="name" placeholder="Customer name">
<label>Available time</label><select id="slot"></select>
<button onclick="book()">Book appointment</button><p id="result"></p>
<small>All times are India Standard Time (Asia/Kolkata).</small></main>
<script>
async function loadSlots(){
 const d=document.getElementById('date').value;if(!d)return;
 const r=await fetch('/api/slots?date='+d),j=await r.json(),s=document.getElementById('slot');
 s.innerHTML='';(j.slots||[]).forEach(x=>{const o=document.createElement('option');o.value=x.start;o.textContent=x.label;s.appendChild(o)});
 document.getElementById('slotCount').textContent=(j.slots||[]).length+' slots available';
}
async function book(){
 const r=await fetch('/api/bookings',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({customer_name:document.getElementById('name').value,start:document.getElementById('slot').value,duration_minutes:30})});
 const j=await r.json();document.getElementById('result').textContent=r.ok?'Booking confirmed. ID: '+j.id:(j.error||'Booking failed');
 if(r.ok)loadSlots();
}
</script></body></html>
"""

def create_app(database_path=None):
    app = Flask(__name__)
    repo = AppointmentRepository(database_path)
    service = AppointmentService(repo, BusinessConfig())
    app.config["REPOSITORY"] = repo
    app.config["SERVICE"] = service

    @app.get("/")
    def home():
        return render_template_string(PAGE)

    @app.get("/api/slots")
    def slots():
        try:
            return jsonify({"slots": service.available_slots(request.args.get("date", ""))})
        except ValidationError as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/bookings")
    def create_booking():
        data = request.get_json(silent=True) or {}
        try:
            booking_id = service.book(data.get("customer_name"), data.get("start"),
                                      data.get("duration_minutes", 30))
            return jsonify({"id": booking_id, "message": "Booking confirmed"}), 201
        except BookingError as exc:
            return jsonify({"error": str(exc)}), 409
        except ValidationError as exc:
            return jsonify({"error": str(exc)}), 400

    @app.get("/api/bookings/<int:booking_id>")
    def get_booking(booking_id):
        record = repo.get_booking(booking_id)
        return (jsonify(record), 200) if record else (jsonify({"error": "Booking not found"}), 404)

    @app.delete("/api/bookings/<int:booking_id>")
    def soft_delete(booking_id):
        if not repo.soft_delete(booking_id):
            return jsonify({"error": "Active booking not found"}), 404
        return jsonify({"message": "Soft-deleted; data retained"}), 200

    @app.post("/api/bookings/<int:booking_id>/restore")
    def restore(booking_id):
        try:
            repo.restore(booking_id, service)
            return jsonify({"message": "Booking restored"}), 200
        except BookingError as exc:
            return jsonify({"error": str(exc)}), 409
        except ValidationError as exc:
            return jsonify({"error": str(exc)}), 404

    @app.post("/api/holidays")
    def add_holiday():
        data = request.get_json(silent=True) or {}
        try:
            repo.add_holiday(data.get("date", ""), data.get("name", "Holiday"))
            return jsonify({"message": "Holiday added"}), 201
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    return app

if __name__ == "__main__":
    create_app().run(debug=True)
