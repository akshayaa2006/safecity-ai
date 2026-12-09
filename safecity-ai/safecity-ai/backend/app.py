"""SafeCity AI REST API (Flask + SQLite). JWT auth, role-based access, audit logging."""
import os, re, sqlite3, random, datetime
from functools import wraps
import jwt
from dotenv import load_dotenv
from flask import Flask, request, jsonify, g, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from ml.classifier import classify, similar

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
BASE = os.path.dirname(os.path.abspath(__file__))
SECRET = os.environ.get("JWT_SECRET")
if not SECRET: raise SystemExit("Set JWT_SECRET in .env (see .env.example)")
app = Flask(__name__, static_folder=os.path.join(BASE, "..", "frontend"), static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB uploads
DB = os.path.join(BASE, "safecity.db")
STATUSES = ["Submitted", "Under Review", "Assigned", "Investigation in Progress", "Resolved", "Closed"]
ALLOWED_MIME = {"image/jpeg", "image/png", "application/pdf"}

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB); g.db.row_factory = sqlite3.Row; g.db.execute("PRAGMA foreign_keys=ON")
    return g.db
@app.teardown_appcontext
def close(_): d = g.pop("db", None); d and d.close()
def q(sql, a=()): return db().execute(sql, a).fetchall()
def audit(action): db().execute("INSERT INTO audit_logs(user_id,action,ip) VALUES(?,?,?)", (getattr(g, "u", {}).get("sub"), action, request.remote_addr)); db().commit()

def init_db():
    if os.path.exists(DB): return
    c = sqlite3.connect(DB); c.executescript(open(os.path.join(BASE, "schema.sql")).read())
    for n in ["Theft","Assault","Cybercrime","Harassment","Domestic Violence","Fraud","Vandalism","Missing Person","Other"]: c.execute("INSERT INTO crime_categories(name) VALUES(?)", (n,))
    for n, e, p, r in [("Demo Citizen","citizen@demo.in","Citizen@123","citizen"),("Insp. Ravi Kumar","officer@demo.in","Officer@123","police"),("System Admin","admin@demo.in","Admin@123","admin")]:
        c.execute("INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)", (n, e, generate_password_hash(p), r))
    c.execute("INSERT INTO officers(user_id,badge_no,station,rank) VALUES(2,'TN-1042','Adyar','Inspector')"); c.commit(); c.close()

def auth(*roles):
    def deco(f):
        @wraps(f)
        def w(*a, **k):
            try: g.u = jwt.decode(request.headers.get("Authorization", "").removeprefix("Bearer "), SECRET, algorithms=["HS256"])
            except Exception: return jsonify(error="Unauthorized"), 401
            if roles and g.u["role"] not in roles: return jsonify(error="Forbidden"), 403
            return f(*a, **k)
        return w
    return deco
def can_see(r):  # per-row access rule used everywhere a report is read or changed
    u = g.u; return u["role"] == "admin" or (u["role"] == "citizen" and r["user_id"] == u["sub"]) or (u["role"] == "police" and r["officer_id"] == u["sub"])
def get_report(rid):
    r = q("SELECT * FROM reports WHERE id=?", (rid,)); return r[0] if r and can_see(r[0]) else None
def notify(uid, msg): db().execute("INSERT INTO notifications(user_id,message) VALUES(?,?)", (uid, msg))

@app.get("/")
def index(): return send_from_directory(app.static_folder, "index.html")

@app.post("/api/auth/register")
def register():
    d = request.get_json(force=True); n, e, p = d.get("name", "").strip(), d.get("email", "").lower().strip(), d.get("password", "")
    if len(n) < 3 or not re.match(r"^\S+@\S+\.\S+$", e) or len(p) < 8 or not re.search(r"\d", p): return jsonify(error="Invalid input"), 400
    if q("SELECT 1 FROM users WHERE email=?", (e,)): return jsonify(error="Email already registered"), 409
    db().execute("INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,'citizen')", (n, e, generate_password_hash(p))); db().commit(); return jsonify(ok=True), 201
@app.post("/api/auth/login")
def login():
    d = request.get_json(force=True); u = q("SELECT * FROM users WHERE email=?", ((d.get("email") or "").lower(),))
    if not u or not check_password_hash(u[0]["password_hash"], d.get("password") or ""): return jsonify(error="Invalid credentials"), 401
    u = u[0]; tok = jwt.encode({"sub": u["id"], "role": u["role"], "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=8)}, SECRET, algorithm="HS256")
    g.u = {"sub": u["id"]}; audit("login"); return jsonify(token=tok, role=u["role"], name=u["name"])

@app.post("/api/classify")
@auth()
def classify_ep(): return jsonify(classify(request.get_json(force=True).get("text", "")))

@app.post("/api/reports")
@auth("citizen")
def create_report():
    d = request.get_json(force=True); t, ds = d.get("title", "").strip(), d.get("description", "").strip()
    if len(t) < 5 or len(ds) < 20 or not d.get("incident_at") or not (d.get("location") or d.get("lat")): return jsonify(error="Missing or invalid fields"), 400
    ai = classify(ds); rid = f"CR-{datetime.date.today().year}-{random.randint(10000, 99999)}"
    cat = d.get("category") or ai["category"]; dup = similar(ds, [(r["id"], r["description"]) for r in q("SELECT id,description FROM reports WHERE category=?", (cat,))])
    db().execute("INSERT INTO reports(id,user_id,anonymous,title,description,category,ai_category,ai_confidence,urgent_flag,priority,incident_at,location,lat,lng) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (rid, g.u["sub"], int(bool(d.get("anonymous"))), t, ds, cat, ai["category"], ai["confidence"], int(ai["urgent"]), "High" if ai["urgent"] else "Low", d["incident_at"], d.get("location"), d.get("lat"), d.get("lng")))
    db().execute("INSERT INTO status_history(report_id,status,changed_by) VALUES(?,?,?)", (rid, "Submitted", g.u["sub"])); notify(g.u["sub"], f"Report {rid} submitted"); db().commit(); audit(f"report {rid} created")
    return jsonify(id=rid, ai=ai, possible_duplicates=dup), 201
@app.get("/api/reports")
@auth()
def list_reports():
    u = g.u; w = {"citizen": ("user_id=?", u["sub"]), "police": ("officer_id=?", u["sub"]), "admin": ("1=?", 1)}[u["role"]]
    return jsonify([dict(r) for r in q(f"SELECT * FROM reports WHERE {w[0]} ORDER BY created_at DESC", (w[1],))])
@app.get("/api/reports/<rid>")
@auth()
def one(rid):
    r = get_report(rid); 
    if not r: return jsonify(error="Not found"), 404
    return jsonify(report=dict(r), history=[dict(h) for h in q("SELECT status,created_at FROM status_history WHERE report_id=?", (rid,))])
@app.patch("/api/reports/<rid>/status")
@auth("police", "admin")
def set_status(rid):
    r = get_report(rid); s = request.get_json(force=True).get("status")
    if not r: return jsonify(error="Not found"), 404
    if s not in STATUSES: return jsonify(error="Invalid status"), 400
    db().execute("UPDATE reports SET status=? WHERE id=?", (s, rid)); db().execute("INSERT INTO status_history(report_id,status,changed_by) VALUES(?,?,?)", (rid, s, g.u["sub"]))
    notify(r["user_id"], f"Report {rid} is now {s}"); db().commit(); audit(f"{rid} -> {s}"); return jsonify(ok=True)
@app.post("/api/reports/<rid>/assign")
@auth("admin")
def assign(rid):
    oid = request.get_json(force=True).get("officer_id")
    if not q("SELECT 1 FROM users WHERE id=? AND role='police'", (oid,)): return jsonify(error="Not an officer"), 400
    db().execute("UPDATE reports SET officer_id=?,status='Assigned',verified=1 WHERE id=?", (oid, rid)); db().commit(); audit(f"assigned {rid}"); return jsonify(ok=True)
@app.post("/api/reports/<rid>/notes")
@auth("police")
def note(rid):
    if not get_report(rid): return jsonify(error="Not found"), 404
    db().execute("INSERT INTO investigation_notes(report_id,officer_id,note) VALUES(?,?,?)", (rid, g.u["sub"], request.get_json(force=True).get("note", ""))); db().commit(); return jsonify(ok=True), 201
@app.post("/api/reports/<rid>/evidence")
@auth("citizen")
def evidence(rid):
    f = request.files.get("file")
    if not get_report(rid) or not f or f.mimetype not in ALLOWED_MIME: return jsonify(error="Invalid request or file type"), 400
    name = f"{rid}_{random.randint(1000, 9999)}_{secure_filename(f.filename)}"; f.save(os.path.join(BASE, "uploads", name))  # served only through an authorised endpoint, never statically
    db().execute("INSERT INTO evidence(report_id,filename,mime,uploaded_by) VALUES(?,?,?,?)", (rid, name, f.mimetype, g.u["sub"])); db().commit(); return jsonify(ok=True), 201

@app.get("/api/notifications")
@auth()
def notes(): return jsonify([dict(n) for n in q("SELECT message,created_at FROM notifications WHERE user_id=? ORDER BY id DESC", (g.u["sub"],))])
@app.get("/api/admin/stats")
@auth("admin")
def stats(): return jsonify(by_category={r[0]: r[1] for r in q("SELECT category,COUNT(*) FROM reports GROUP BY category")}, by_status={r[0]: r[1] for r in q("SELECT status,COUNT(*) FROM reports GROUP BY status")}, monthly={r[0]: r[1] for r in q("SELECT substr(created_at,1,7),COUNT(*) FROM reports GROUP BY 1")}, users=q("SELECT COUNT(*) FROM users")[0][0])
@app.get("/api/admin/audit")
@auth("admin")
def audit_log(): return jsonify([dict(a) for a in q("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 200")])
@app.get("/api/hotspots")
@auth("admin", "police")
def hotspots():  # verified only, coordinates rounded (~1 km) so victims are not identifiable
    return jsonify([{"lat": round(r["lat"], 2), "lng": round(r["lng"], 2), "category": r["category"]} for r in q("SELECT lat,lng,category FROM reports WHERE verified=1 AND lat IS NOT NULL")])

if __name__ == "__main__": init_db(); app.run(debug=True)
with app.app_context(): pass
