# ============================================================
# app.py — ENHANCED — Digital Health Record System
# MCA Major Project — Enhanced Edition
# ============================================================

from flask import (Flask, render_template, request, redirect,
                   url_for, session, flash, jsonify, send_file)
from firebase_admin import firestore
from firebase_config import init_firebase, get_db
from dotenv import load_dotenv
from functools import wraps
import os, uuid, qrcode, io, base64, json, requests, csv
from datetime import datetime

load_dotenv()
app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "supersecretkey123")
init_firebase()

import json as _json

@app.template_filter('fromjson')
def fromjson_filter(value):
    if isinstance(value, str):
        return _json.loads(value)
    return value


GEMINI_API_KEY  = os.getenv("GEMINI_API_KEY", "")
FAST2SMS_KEY    = os.getenv("FAST2SMS_API_KEY", "")

# ============================================================
# HELPERS
# ============================================================
def generate_worker_id():
    return f"MWK-{datetime.now().year}-{str(uuid.uuid4()).upper()[:6]}"

def generate_qr_code(data_text):
    qr = qrcode.QRCode(version=1, box_size=6, border=4)
    qr.add_data(data_text)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return base64.b64encode(buffer.getvalue()).decode("utf-8")

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login first.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get("user_role") != "admin":
            flash("Admin access required.", "danger")
            return redirect(url_for("welcome"))
        return f(*args, **kwargs)
    return decorated

def doctor_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login first.", "warning")
            return redirect(url_for("login"))
        if session.get("user_role") not in ("doctor", "admin"):
            flash("Doctor access required.", "danger")
            return redirect(url_for("welcome"))
        return f(*args, **kwargs)
    return decorated

def log_audit(action, actor_id, actor_name, worker_id="", details=""):
    try:
        get_db().collection("audit_logs").add({
            "action": action, "actor_id": actor_id, "actor_name": actor_name,
            "worker_id": worker_id, "details": details,
            "timestamp": datetime.now().isoformat(),
            "ip": request.remote_addr or "unknown"
        })
    except Exception:
        pass

def send_sms(phone_10digit, otp_value):
    """Send OTP via Fast2SMS OTP route (GET, no DLT needed)."""
    if not FAST2SMS_KEY:
        return False
    try:
        resp = requests.post(
            "https://www.fast2sms.com/dev/bulkV2",
            headers={"authorization": FAST2SMS_KEY},
            data={
                "route": "q",
                "message": f"Your MigrantHealth OTP is {otp_value}. Valid for 5 minutes.",
                "language": "english",
                "flash": 0,
                "numbers": phone_10digit
            },
            timeout=10
        )
        result = resp.json()
        app.logger.info(f"Fast2SMS response: {result}")
        return result.get("return", False)
    except Exception as e:
        app.logger.error(f"Fast2SMS error: {e}")
        return False

# ============================================================
# DISEASE RISK PREDICTOR
# ============================================================
DISEASE_RISK_RULES = {
    "Respiratory diseases (Silicosis/TB)": {
        "work_types": ["Construction","Mining","Stone cutting","Factory/Manufacturing"],
        "states_high_risk": ["Rajasthan","Jharkhand","Chhattisgarh","Odisha"],
        "age_range": (18,60), "base_score": 40
    },
    "Heat stroke / Dehydration": {
        "work_types": ["Construction","Agriculture","Road work","Brick kiln"],
        "states_high_risk": ["Rajasthan","Gujarat","Maharashtra","Telangana"],
        "age_range": (18,55), "base_score": 35
    },
    "Skin diseases": {
        "work_types": ["Agriculture","Brick kiln","Fishing"],
        "states_high_risk": ["West Bengal","Odisha","Assam","Kerala"],
        "age_range": (18,65), "base_score": 30
    },
    "Musculoskeletal disorders": {
        "work_types": ["Construction","Agriculture","Factory/Manufacturing","Mining"],
        "states_high_risk": [], "age_range": (30,65), "base_score": 50
    },
    "Malaria / Vector-borne diseases": {
        "work_types": ["Agriculture","Brick kiln","Fishing"],
        "states_high_risk": ["Odisha","Jharkhand","Chhattisgarh","West Bengal","Assam"],
        "age_range": (18,65), "base_score": 35
    },
    "Nutritional deficiency / Anaemia": {
        "work_types": ["Agriculture","Construction","Brick kiln","Mining"],
        "states_high_risk": ["Bihar","Uttar Pradesh","Rajasthan","Odisha"],
        "age_range": (18,65), "base_score": 30
    }
}

def predict_disease_risk(age, work_type, current_state, chronic_diseases="None"):
    age = int(age) if str(age).isdigit() else 30
    results = []
    for disease, rule in DISEASE_RISK_RULES.items():
        score, reasons = 0, []
        if work_type in rule["work_types"]:
            score += rule["base_score"]
            reasons.append(f"{work_type} work increases exposure")
        if rule["states_high_risk"] and current_state in rule["states_high_risk"]:
            score += 20
            reasons.append(f"High prevalence in {current_state}")
        lo, hi = rule["age_range"]
        if lo <= age <= hi:
            score += 15
            reasons.append(f"Age {age} is in risk group")
        if chronic_diseases and chronic_diseases.lower() not in ["none",""]:
            score += 10
            reasons.append("Pre-existing chronic condition")
        if score > 0:
            results.append({
                "disease": disease,
                "score": min(score, 95),
                "level": "High" if score>=60 else ("Moderate" if score>=35 else "Low"),
                "reasons": reasons
            })
    return sorted(results, key=lambda x: x["score"], reverse=True)[:5]

# ============================================================
# SYMPTOM CHECKER
# ============================================================
SYMPTOM_RULES = {
    "fever":{"conditions":["Malaria","Typhoid","Dengue","Common flu"],"severity":"moderate","advice":"Rest, stay hydrated, take paracetamol. See doctor if fever exceeds 103°F for 2+ days."},
    "cough":{"conditions":["Respiratory infection","TB","Silicosis","Asthma"],"severity":"moderate","advice":"Avoid dusty environments. Cough >2 weeks needs chest X-ray."},
    "chest pain":{"conditions":["Cardiac issue","Pleurisy","Muscle strain"],"severity":"high","advice":"⚠️ Seek IMMEDIATE medical attention. Chest pain is a medical emergency."},
    "breathlessness":{"conditions":["Asthma","COPD","Silicosis","Cardiac issue"],"severity":"high","advice":"⚠️ Seek IMMEDIATE medical attention. Difficulty breathing is serious."},
    "back pain":{"conditions":["Musculoskeletal strain","Disc problem","Kidney issue"],"severity":"low","advice":"Rest, apply warm compress. Avoid heavy lifting. Persistent pain needs physiotherapy."},
    "headache":{"conditions":["Dehydration","Heat stroke","Migraine","Hypertension"],"severity":"low","advice":"Drink water, rest in a cool place. Very severe headache needs emergency care."},
    "joint pain":{"conditions":["Arthritis","Overexertion","Gout","Chikungunya"],"severity":"low","advice":"Rest the joint. Apply ice for swelling. See doctor if fever also present."},
    "skin rash":{"conditions":["Allergic reaction","Fungal infection","Scabies","Dermatitis"],"severity":"low","advice":"Keep area clean and dry. Avoid scratching. Antihistamine cream may help."},
    "diarrhea":{"conditions":["Food poisoning","Cholera","Gastroenteritis"],"severity":"moderate","advice":"Drink ORS frequently. See doctor if blood in stool or severe dehydration."},
    "vomiting":{"conditions":["Food poisoning","Gastritis","Appendicitis"],"severity":"moderate","advice":"Sip water slowly. If vomiting blood, seek emergency care IMMEDIATELY."},
    "weakness":{"conditions":["Anaemia","Malnutrition","Dehydration","Diabetes"],"severity":"moderate","advice":"Rest, eat iron-rich foods. Blood test recommended. See doctor."},
    "eye pain":{"conditions":["Conjunctivitis","Eye strain","Glaucoma"],"severity":"low","advice":"Wash eyes with clean water. Avoid rubbing. See eye doctor if persists."},
}

def rule_based_symptom_check(symptoms_text):
    symptoms_lower = symptoms_text.lower()
    matched = [{"keyword":k,**v} for k,v in SYMPTOM_RULES.items() if k in symptoms_lower]
    if not matched:
        return {"conditions":["Symptoms not recognized — please describe more clearly"],"severity":"unknown",
                "advice":"Visit nearest health centre for proper diagnosis.","matched_symptoms":[]}
    severity_order = {"low":0,"moderate":1,"high":2}
    all_conditions, all_advice, max_sev, matched_kws = [], [], "low", []
    for m in matched:
        all_conditions.extend(m["conditions"])
        all_advice.append(m["advice"])
        matched_kws.append(m["keyword"])
        if severity_order.get(m["severity"],0) > severity_order.get(max_sev,0):
            max_sev = m["severity"]
    return {"conditions":list(dict.fromkeys(all_conditions))[:5],"severity":max_sev,
            "advice":" | ".join(all_advice[:2]),"matched_symptoms":matched_kws}

def gemini_symptom_check(symptoms_text, language="en"):
    if not GEMINI_API_KEY:
        return None
    lang_map = {"hi":"Respond in Hindi (Devanagari).","kn":"Respond in Kannada."}
    lang_inst = lang_map.get(language,"")
    prompt = f"""You are a medical AI for migrant workers in India. {lang_inst}
Symptoms: "{symptoms_text}"
Respond ONLY in this JSON (no markdown):
{{"conditions":["c1","c2","c3"],"severity":"low|moderate|high","advice":"2-3 sentences","when_to_seek_care":"specific signs"}}"""
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-pro:generateContent?key={GEMINI_API_KEY}"
        resp = requests.post(url, json={"contents":[{"parts":[{"text":prompt}]}]}, timeout=10)
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        text = text.strip().lstrip("```json").lstrip("```").rstrip("```")
        return json.loads(text)
    except Exception:
        return None

# ============================================================
# GOVERNMENT SCHEMES
# ============================================================
GOVT_SCHEMES = [
    {"name":"Ayushman Bharat – PM-JAY","description":"Health coverage up to ₹5 lakh/family/year for hospitalization.","eligibility":{"income":"below_poverty","any_work":True},"how_to_apply":"Visit nearest CSC or government hospital with Aadhaar.","link":"https://pmjay.gov.in","icon":"🏥"},
    {"name":"ESIC (Employees' State Insurance)","description":"Medical, cash & disability benefits for workers earning ≤ ₹21,000/month.","eligibility":{"work_types":["Factory/Manufacturing","Construction","Mining"]},"how_to_apply":"Ask your employer to register you, or visit nearest ESIC office.","link":"https://esic.gov.in","icon":"💼"},
    {"name":"BOCW Welfare Fund","description":"Medical aid, accident coverage & pension for construction workers.","eligibility":{"work_types":["Construction","Road work","Bridge work"]},"how_to_apply":"Register with State BOCW Board with 90-day work proof.","link":"https://bocw.labour.gov.in","icon":"🏗️"},
    {"name":"PM Suraksha Bima Yojana","description":"Accidental death & disability insurance: ₹2 lakh at just ₹20/year.","eligibility":{"age_min":18,"age_max":70,"bank_account":True},"how_to_apply":"Apply through any nationalised bank.","link":"https://financialservices.gov.in","icon":"🛡️"},
    {"name":"PM Jeevan Jyoti Bima Yojana","description":"Life insurance: ₹2 lakh coverage at ₹436/year.","eligibility":{"age_min":18,"age_max":50,"bank_account":True},"how_to_apply":"Apply through your bank or post office.","link":"https://financialservices.gov.in","icon":"💰"},
    {"name":"e-Shram Card","description":"National database for unorganised workers linking to all social security schemes.","eligibility":{"any_work":True,"age_min":16,"age_max":59},"how_to_apply":"Register at eshram.gov.in with Aadhaar linked to bank.","link":"https://eshram.gov.in","icon":"📋"},
    {"name":"Janani Suraksha Yojana","description":"Cash assistance for pregnant women delivering in government hospitals.","eligibility":{"gender":"Female","any_work":True},"how_to_apply":"Register at nearest government hospital or ASHA worker.","link":"https://nhm.gov.in","icon":"👶"},
]

def check_scheme_eligibility(age, work_type, gender, income_below_poverty=True):
    age = int(age) if str(age).isdigit() else 30
    eligible = []
    for scheme in GOVT_SCHEMES:
        e = scheme["eligibility"]
        ok = True
        if "age_min" in e and age < e["age_min"]: ok = False
        if "age_max" in e and age > e["age_max"]: ok = False
        if "work_types" in e and work_type not in e["work_types"]: ok = False
        if "income" in e and e["income"]=="below_poverty" and not income_below_poverty: ok = False
        if "gender" in e and e["gender"] != gender: ok = False
        if ok: eligible.append(scheme)
    return eligible

VACCINES_SCHEDULE = {
    "Tetanus (TT)":{"interval_years":10,"importance":"high"},
    "Hepatitis B":{"doses":3,"importance":"high"},
    "Influenza (Flu)":{"interval_years":1,"importance":"medium"},
    "Typhoid":{"interval_years":3,"importance":"medium"},
    "COVID-19":{"doses":2,"booster":True,"importance":"high"},
}

INDIAN_STATES = [
    "Andhra Pradesh","Arunachal Pradesh","Assam","Bihar","Chhattisgarh",
    "Goa","Gujarat","Haryana","Himachal Pradesh","Jharkhand","Karnataka",
    "Kerala","Madhya Pradesh","Maharashtra","Manipur","Meghalaya","Mizoram",
    "Nagaland","Odisha","Punjab","Rajasthan","Sikkim","Tamil Nadu",
    "Telangana","Tripura","Uttar Pradesh","Uttarakhand","West Bengal",
    "Delhi","Jammu & Kashmir","Ladakh","Puducherry","Chandigarh"
]

# ============================================================
# ROUTES
# ============================================================

@app.route("/")
def welcome():
    if "user_id" in session:
        role = session.get("user_role","worker")
        if role=="admin": return redirect(url_for("admin_dashboard"))
        elif role=="doctor": return redirect(url_for("doctor_dashboard"))
        else: return redirect(url_for("worker_dashboard"))
    return render_template("welcome.html")

@app.route("/home")
def home():
    return render_template("home.html")

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method=="POST":
        import hashlib
        db=get_db()
        name=request.form.get("name","").strip()
        phone_raw=request.form.get("phone","").strip()
        phone_full=request.form.get("phone_full","").strip()
        role=request.form.get("role","worker")
        otp_verified=request.form.get("otp_verified","false")
        email=request.form.get("email","").strip()
        password=request.form.get("password","").strip()
        confirm_password=request.form.get("confirm_password","").strip()
        worker_pin=request.form.get("worker_pin","").strip()
        if not phone_full and phone_raw: phone_full=f"+91{phone_raw}"
        if not name or not phone_full:
            flash("Name and phone number are required.","danger")
            return render_template("register.html")
        if otp_verified!="true":
            flash("Please verify your phone number with OTP first.","warning")
            return render_template("register.html")
        # Extra validation for doctor/admin
        if role in ("doctor","admin"):
            if not email:
                flash("Email is required for Doctor/Admin accounts.","danger")
                return render_template("register.html")
            if len(password) < 8:
                flash("Password must be at least 8 characters.","danger")
                return render_template("register.html")
            if password != confirm_password:
                flash("Passwords do not match.","danger")
                return render_template("register.html")
        # Validate worker PIN
        if role == "worker":
            if not worker_pin or len(worker_pin) != 4 or not worker_pin.isdigit():
                flash("Please set a valid 4-digit PIN.","danger")
                return render_template("register.html")
        existing=db.collection("users").where(filter=firestore.FieldFilter("phone","==",phone_full)).get()
        if existing:
            flash("Phone already registered. Please login.","warning")
            return redirect(url_for("login"))
        user_id=str(uuid.uuid4())
        user_data={"user_id":user_id,"name":name,"phone":phone_full,"role":role,"created_at":datetime.now().isoformat()}
        if role in ("doctor","admin") and email and password:
            user_data["email"]=email
            user_data["password_hash"]=hashlib.sha256(password.encode()).hexdigest()
        if role == "worker" and worker_pin:
            user_data["pin_hash"]=hashlib.sha256(worker_pin.encode()).hexdigest()
        db.collection("users").document(user_id).set(user_data)
        log_audit("USER_REGISTER",user_id,name,details=f"Role:{role}")
        flash(f"Account created! Welcome, {name}! Please login.","success")
        return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/forgot-password", methods=["GET"])
def forgot_password():
    return render_template("forgot_password.html")

@app.route("/reset-password", methods=["POST"])
def reset_password():
    import hashlib
    db=get_db()
    phone_full=request.form.get("phone_full","").strip()
    otp_verified=request.form.get("otp_verified","false")
    new_password=request.form.get("new_password","").strip()
    confirm_password=request.form.get("confirm_password","").strip()
    if otp_verified!="true":
        flash("OTP verification required.","danger")
        return redirect(url_for("forgot_password"))
    if len(new_password) < 8:
        flash("Password must be at least 8 characters.","danger")
        return redirect(url_for("forgot_password"))
    if new_password != confirm_password:
        flash("Passwords do not match.","danger")
        return redirect(url_for("forgot_password"))
    users=db.collection("users").where(filter=firestore.FieldFilter("phone","==",phone_full)).get()
    if not users:
        flash("No account found with that phone number.","danger")
        return redirect(url_for("forgot_password"))
    u=users[0]
    role=u.to_dict().get("role","worker")
    if role not in ("doctor","admin"):
        flash("Password reset is only available for Doctor and Admin accounts.","warning")
        return redirect(url_for("forgot_password"))
    pwd_hash=hashlib.sha256(new_password.encode()).hexdigest()
    db.collection("users").document(u.id).update({"password_hash":pwd_hash})
    log_audit("PASSWORD_RESET",u.id,u.to_dict().get("name",""),details="Password reset via OTP")
    flash("Password reset successfully! Please login with your new password.","success")
    return redirect(url_for("login"))

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        import hashlib
        db=get_db()
        login_type=request.form.get("login_type","worker")

        if login_type=="pro":
            # Doctor / Admin — email + password login
            email=request.form.get("email","").strip().lower()
            password=request.form.get("password","").strip()
            if not email or not password:
                flash("Email and password are required.","danger")
                return render_template("login.html")
            pwd_hash=hashlib.sha256(password.encode()).hexdigest()
            users=db.collection("users").where(filter=firestore.FieldFilter("email","==",email)).get()
            if not users:
                flash("No account found with that email address.","danger")
                return render_template("login.html")
            u=users[0].to_dict()
            if u.get("role","worker") not in ("doctor","admin"):
                flash("This login is only for Doctor and Admin accounts.","warning")
                return render_template("login.html")
            if u.get("password_hash","")!=pwd_hash:
                flash("Incorrect password. Please try again.","danger")
                return render_template("login.html")
            session["user_id"]=u["user_id"]; session["user_name"]=u["name"]; session["user_role"]=u["role"]
            log_audit("USER_LOGIN",u["user_id"],u["name"],details="Email+Password login")
            flash(f"Welcome back, {u['name']}! 👋","success")
            if u["role"]=="admin": return redirect(url_for("admin_dashboard"))
            return redirect(url_for("doctor_dashboard"))

        else:
            # Worker — PIN login OR OTP login
            phone_raw=request.form.get("phone","").strip()
            phone_full=request.form.get("phone_full","").strip()
            worker_login_method=request.form.get("worker_login_method","otp")
            if not phone_full and phone_raw: phone_full=f"+91{phone_raw}"

            if worker_login_method == "password":
                # PIN-based login
                worker_pin=request.form.get("worker_pin","").strip()
                if not phone_full or not worker_pin:
                    flash("Phone number and PIN are required.","danger")
                    return render_template("login.html")
                users=db.collection("users").where(filter=firestore.FieldFilter("phone","==",phone_full)).get()
                if not users:
                    flash("Phone not registered. Please create an account.","danger")
                    return render_template("login.html")
                u=users[0].to_dict()
                if u.get("role","worker") in ("doctor","admin"):
                    flash("Doctor and Admin accounts must login using email and password.","warning")
                    return render_template("login.html")
                pin_hash=hashlib.sha256(worker_pin.encode()).hexdigest()
                if u.get("pin_hash","") != pin_hash:
                    flash("Incorrect PIN. Please try again or use OTP to login.","danger")
                    return render_template("login.html")
                session["user_id"]=u["user_id"]; session["user_name"]=u["name"]; session["user_role"]=u["role"]
                log_audit("USER_LOGIN",u["user_id"],u["name"],details="PIN login")
                flash(f"Welcome back, {u['name']}! 👋","success")
                return redirect(url_for("worker_dashboard"))

            else:
                # OTP-based login
                otp_verified=request.form.get("otp_verified","false")
                if otp_verified!="true":
                    flash("Please verify your phone number with OTP first.","warning")
                    return render_template("login.html")
                users=db.collection("users").where(filter=firestore.FieldFilter("phone","==",phone_full)).get()
                if users:
                    u=users[0].to_dict()
                    if u.get("role","worker") in ("doctor","admin"):
                        flash("Doctor and Admin accounts must login using email and password.","warning")
                        return render_template("login.html")
                    session["user_id"]=u["user_id"]; session["user_name"]=u["name"]; session["user_role"]=u["role"]
                    log_audit("USER_LOGIN",u["user_id"],u["name"],details="OTP login")
                    flash(f"Welcome back, {u['name']}! 👋","success")
                    return redirect(url_for("worker_dashboard"))
                else:
                    flash("Phone not registered. Please create an account.","danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    if "user_id" in session: log_audit("USER_LOGOUT",session["user_id"],session.get("user_name",""))
    session.clear()
    flash("Logged out successfully.","info")
    return redirect(url_for("welcome"))

@app.route("/api/send-otp", methods=["POST"])
def send_otp_api():
    """Generate a 6-digit OTP, store it in session, and send via Fast2SMS."""
    import random, time
    data = request.get_json(silent=True) or {}
    phone = data.get("phone", "").strip()

    # Validate Indian mobile number (10 digits, starts 6-9)
    if not phone or not __import__('re').fullmatch(r'[6-9]\d{9}', phone):
        return jsonify({"success": False, "message": "Invalid phone number."})

    otp = str(random.randint(100000, 999999))
    # Store OTP + expiry (5 minutes) + phone in server-side session
    session["otp_code"]    = otp
    session["otp_phone"]   = f"+91{phone}"
    session["otp_expiry"]  = time.time() + 300   # 5 min

    if FAST2SMS_KEY:
        sent = send_sms(phone, otp)  # Fast2SMS OTP route only needs the numeric OTP value
        if sent:
            return jsonify({"success": True,  "message": "OTP sent to your mobile number."})
        else:
            return jsonify({"success": False, "message": "SMS delivery failed. Check your Fast2SMS key or balance."})
    else:
        # Dev/demo mode — return OTP in response so developer can test
        return jsonify({"success": True, "message": "OTP generated (demo mode — no SMS key).", "dev_otp": otp})


@app.route("/api/verify-otp", methods=["POST"])
def verify_otp_api():
    """Verify OTP submitted by the user against the session-stored one."""
    import time
    data = request.get_json(silent=True) or {}
    phone    = data.get("phone", "").strip()
    entered  = data.get("otp",   "").strip()

    stored_otp    = session.get("otp_code")
    stored_phone  = session.get("otp_phone")
    stored_expiry = session.get("otp_expiry", 0)

    full_phone = f"+91{phone}"

    if not stored_otp:
        return jsonify({"success": False, "message": "No OTP found. Please request a new one."})
    if time.time() > stored_expiry:
        session.pop("otp_code", None)
        return jsonify({"success": False, "message": "OTP has expired. Please request a new one."})
    if stored_phone != full_phone:
        return jsonify({"success": False, "message": "Phone number mismatch."})
    if entered != stored_otp:
        return jsonify({"success": False, "message": "Incorrect OTP. Please try again."})

    # OTP matched — mark phone as verified in session, clear OTP data
    session["verified_phone"] = full_phone
    session.pop("otp_code",   None)
    session.pop("otp_phone",  None)
    session.pop("otp_expiry", None)
    return jsonify({"success": True, "message": "Phone number verified successfully!"})

# --- WORKER ROUTES ---

@app.route("/worker/dashboard")
@login_required
def worker_dashboard():
    db=get_db(); user_id=session["user_id"]
    pdocs=db.collection("worker_profiles").where(filter=firestore.FieldFilter("user_id","==",user_id)).get()
    profile=pdocs[0].to_dict() if pdocs else None
    records,vaccinations,pending_consent=[],[],[]
    if profile:
        wid=profile["worker_id"]
        rdocs=db.collection("health_records").where(filter=firestore.FieldFilter("worker_id","==",wid)).get()
        records=sorted([r.to_dict() for r in rdocs],key=lambda x:x.get("date",""),reverse=True)
        vdocs=db.collection("vaccinations").where(filter=firestore.FieldFilter("worker_id","==",wid)).get()
        vaccinations=[v.to_dict() for v in vdocs]
        cdocs=db.collection("consent_requests").where(filter=firestore.FieldFilter("worker_id","==",wid)).where(filter=firestore.FieldFilter("status","==","pending")).get()
        pending_consent=[c.to_dict()|{"id":c.id} for c in cdocs]
    return render_template("worker_dashboard.html",profile=profile,records=records,vaccinations=vaccinations,pending_consent=pending_consent,name=session["user_name"])

@app.route("/worker/create-profile", methods=["GET","POST"])
@login_required
def create_worker_profile():
    db=get_db(); user_id=session["user_id"]
    existing=db.collection("worker_profiles").where(filter=firestore.FieldFilter("user_id","==",user_id)).get()
    if existing:
        flash("Profile already exists.","info"); return redirect(url_for("worker_dashboard"))
    if request.method=="POST":
        wid=generate_worker_id()
        data={k:request.form.get(k,"") for k in ["name","age","gender","blood_group","phone","home_state","home_district","current_state","current_city","employer_name","work_type","emergency_contact_name","emergency_contact_phone","allergies","chronic_diseases"]}
        data.update({"worker_id":wid,"user_id":user_id,"income_below_poverty":request.form.get("income_bpl","yes")=="yes","created_at":datetime.now().isoformat()})
        if not data["allergies"]: data["allergies"]="None"
        if not data["chronic_diseases"]: data["chronic_diseases"]="None"
        db.collection("worker_profiles").document(wid).set(data)
        log_audit("PROFILE_CREATE",user_id,session["user_name"],worker_id=wid)
        flash(f"Profile created! Your Worker ID: {wid}","success")
        return redirect(url_for("worker_dashboard"))
    return render_template("create_profile.html",states=INDIAN_STATES)

@app.route("/worker/view-qr")
@login_required
def view_qr():
    db=get_db(); user_id=session["user_id"]
    pdocs=db.collection("worker_profiles").where(filter=firestore.FieldFilter("user_id","==",user_id)).get()
    if not pdocs:
        flash("Please create your profile first.","warning"); return redirect(url_for("create_worker_profile"))
    profile=pdocs[0].to_dict()
    public_url=url_for("public_worker_view",worker_id=profile["worker_id"],_external=True)
    qr_image=generate_qr_code(public_url)
    return render_template("view_qr.html",profile=profile,qr_image=qr_image)

@app.route("/worker/symptom-checker", methods=["GET","POST"])
@login_required
def symptom_checker():
    result=None
    if request.method=="POST":
        symptoms=request.form.get("symptoms","").strip()
        lang=request.form.get("lang","en")
        if symptoms:
            ai=gemini_symptom_check(symptoms,lang)
            result=ai if ai else rule_based_symptom_check(symptoms)
            result["source"]="AI (Gemini)" if ai else "Rule-based engine"
            log_audit("SYMPTOM_CHECK",session["user_id"],session["user_name"],details=symptoms[:60])
    return render_template("symptom_checker.html",result=result)

@app.route("/worker/risk-assessment")
@login_required
def risk_assessment():
    db=get_db(); user_id=session["user_id"]
    pdocs=db.collection("worker_profiles").where(filter=firestore.FieldFilter("user_id","==",user_id)).get()
    if not pdocs:
        flash("Create your profile first.","warning"); return redirect(url_for("create_worker_profile"))
    profile=pdocs[0].to_dict()
    risks=predict_disease_risk(profile.get("age",30),profile.get("work_type",""),profile.get("current_state",""),profile.get("chronic_diseases","None"))
    log_audit("RISK_ASSESSMENT",user_id,session["user_name"],worker_id=profile["worker_id"])
    return render_template("risk_assessment.html",profile=profile,risks=risks)

@app.route("/worker/schemes")
@login_required
def scheme_checker():
    db=get_db(); user_id=session["user_id"]
    pdocs=db.collection("worker_profiles").where(filter=firestore.FieldFilter("user_id","==",user_id)).get()
    profile=pdocs[0].to_dict() if pdocs else None
    eligible_schemes=[]
    if profile:
        eligible_schemes=check_scheme_eligibility(profile.get("age",30),profile.get("work_type",""),profile.get("gender","Male"),profile.get("income_below_poverty",True))
    return render_template("scheme_checker.html",profile=profile,schemes=eligible_schemes,all_schemes=GOVT_SCHEMES)

@app.route("/worker/vaccinations", methods=["GET","POST"])
@login_required
def vaccination_tracker():
    db=get_db(); user_id=session["user_id"]
    pdocs=db.collection("worker_profiles").where(filter=firestore.FieldFilter("user_id","==",user_id)).get()
    if not pdocs:
        flash("Create your profile first.","warning"); return redirect(url_for("create_worker_profile"))
    profile=pdocs[0].to_dict(); wid=profile["worker_id"]
    if request.method=="POST":
        db.collection("vaccinations").add({"worker_id":wid,"vaccine_name":request.form.get("vaccine_name",""),"date_administered":request.form.get("date_administered",""),"dose_number":request.form.get("dose_number","1"),"hospital":request.form.get("hospital",""),"next_due":request.form.get("next_due",""),"added_at":datetime.now().isoformat()})
        flash("Vaccination record added!","success")
        return redirect(url_for("vaccination_tracker"))
    vdocs=db.collection("vaccinations").where(filter=firestore.FieldFilter("worker_id","==",wid)).get()
    vaccinations=sorted([v.to_dict() for v in vdocs],key=lambda x:x.get("date_administered",""),reverse=True)
    return render_template("vaccination_tracker.html",profile=profile,vaccinations=vaccinations,vaccines_schedule=VACCINES_SCHEDULE)

@app.route("/worker/consent/<consent_id>/<action>")
@login_required
def handle_consent(consent_id, action):
    db=get_db(); user_id=session["user_id"]
    cdoc=db.collection("consent_requests").document(consent_id).get()
    if not cdoc.exists:
        flash("Consent request not found.","danger"); return redirect(url_for("worker_dashboard"))
    consent=cdoc.to_dict()
    pdocs=db.collection("worker_profiles").where(filter=firestore.FieldFilter("user_id","==",user_id)).get()
    if not pdocs or pdocs[0].to_dict()["worker_id"]!=consent["worker_id"]:
        flash("Unauthorized.","danger"); return redirect(url_for("worker_dashboard"))
    new_status="approved" if action=="approve" else "rejected"
    db.collection("consent_requests").document(consent_id).update({"status":new_status,"responded_at":datetime.now().isoformat()})
    log_audit(f"CONSENT_{new_status.upper()}",user_id,session["user_name"],worker_id=consent["worker_id"],details=f"Doctor:{consent.get('doctor_name','')}")
    flash(f"Access {new_status} for Dr. {consent.get('doctor_name','')}.","success")
    return redirect(url_for("worker_dashboard"))

@app.route("/api/sos", methods=["POST"])
@login_required
def sos_alert():
    db=get_db(); user_id=session["user_id"]
    pdocs=db.collection("worker_profiles").where(filter=firestore.FieldFilter("user_id","==",user_id)).get()
    if not pdocs: return jsonify({"success":False,"message":"Profile not found"})
    profile=pdocs[0].to_dict()
    ep=profile.get("emergency_contact_phone",""); en=profile.get("emergency_contact_name","")
    wname=profile.get("name",""); wloc=f"{profile.get('current_city','')}, {profile.get('current_state','')}"
    sms_sent=False
    if ep and len(ep)>=10:
        phone10=ep[-10:]
        msg=f"SOS ALERT! {wname} needs medical help at {wloc}. Worker ID: {profile['worker_id']}. Contact immediately. -MigrantHealth India"
        sms_sent=send_sms(phone10,msg)
    db.collection("sos_logs").add({"worker_id":profile["worker_id"],"worker_name":wname,"location":wloc,"timestamp":datetime.now().isoformat(),"sms_sent":sms_sent})
    log_audit("SOS_TRIGGERED",user_id,session["user_name"],worker_id=profile["worker_id"])
    import urllib.parse
    maps_url=f"https://www.google.com/maps/search/{urllib.parse.quote('hospital near '+wloc)}"
    return jsonify({"success":True,"sms_sent":sms_sent,"emergency_contact":en,"maps_url":maps_url})

# --- DOCTOR ROUTES ---

@app.route("/doctor/dashboard")
@doctor_required
def doctor_dashboard():
    db=get_db(); did=session["user_id"]
    rdocs=db.collection("health_records").where(filter=firestore.FieldFilter("added_by_doctor_id","==",did)).get()
    records=sorted([r.to_dict() for r in rdocs],key=lambda x:x.get("date",""),reverse=True)[:20]
    return render_template("doctor_dashboard.html",records=records,name=session["user_name"])

@app.route("/doctor/search-worker", methods=["GET","POST"])
@doctor_required
def search_worker():
    db=get_db(); profile,records,consent_status=None,[],None
    search_results=[]; query=(request.values.get("q") or request.form.get("patient_query") or request.form.get("worker_id") or "").strip()

    if query:
        did=session["user_id"]; q_upper=query.upper(); q_lower=query.lower()
        pdoc=db.collection("worker_profiles").document(q_upper).get()

        if pdoc.exists:
            profile=pdoc.to_dict()
        else:
            workers=[w.to_dict() for w in db.collection("worker_profiles").get()]
            matches=[
                w for w in workers
                if q_lower in str(w.get("name","")).lower()
                or q_lower in str(w.get("worker_id","")).lower()
            ]
            exact=[w for w in matches if str(w.get("worker_id","")).upper()==q_upper]
            if exact:
                profile=exact[0]
            elif len(matches)==1:
                profile=matches[0]
            else:
                search_results=sorted(matches,key=lambda x:x.get("name","").lower())

        if profile:
            wid=profile.get("worker_id","").strip().upper()
            consents=[c.to_dict()|{"id":c.id} for c in db.collection("consent_requests").where(filter=firestore.FieldFilter("worker_id","==",wid)).where(filter=firestore.FieldFilter("doctor_id","==",did)).get()]
            approved=[c for c in consents if c["status"]=="approved"]
            pending=[c for c in consents if c["status"]=="pending"]
            if approved:
                consent_status="approved"
                rdocs=db.collection("health_records").where(filter=firestore.FieldFilter("worker_id","==",wid)).get()
                records=sorted([r.to_dict() for r in rdocs],key=lambda x:x.get("date",""),reverse=True)
                log_audit("RECORDS_VIEWED",did,session["user_name"],worker_id=wid)
            elif pending: consent_status="pending"
            else: consent_status="none"
        elif request.method=="POST" and not search_results:
            flash("No registered patient found with that name or ID.","danger")

    return render_template("search_worker.html",profile=profile,records=records,consent_status=consent_status,search_results=search_results,query=query)

@app.route("/doctor/request-consent/<worker_id>", methods=["POST"])
@doctor_required
def request_consent(worker_id):
    db=get_db(); did=session["user_id"]; dname=session["user_name"]
    existing=db.collection("consent_requests").where(filter=firestore.FieldFilter("worker_id","==",worker_id)).where(filter=firestore.FieldFilter("doctor_id","==",did)).where(filter=firestore.FieldFilter("status","==","pending")).get()
    if list(existing):
        flash("Consent request already sent. Waiting for worker approval.","info")
        return redirect(url_for("search_worker",q=worker_id))
    cid=str(uuid.uuid4())
    db.collection("consent_requests").document(cid).set({"consent_id":cid,"worker_id":worker_id,"doctor_id":did,"doctor_name":dname,"status":"pending","requested_at":datetime.now().isoformat()})
    log_audit("CONSENT_REQUESTED",did,dname,worker_id=worker_id)
    flash("Consent request sent to worker.","success")
    return redirect(url_for("search_worker",q=worker_id))

@app.route("/doctor/add-record", methods=["GET"])
@doctor_required
def add_record_select():
    db=get_db()
    all_workers=[w.to_dict() for w in db.collection("worker_profiles").get()]
    all_workers=sorted(all_workers,key=lambda x:x.get("name","").lower())
    # get approved worker ids for this doctor
    did=session["user_id"]
    approved_consents=db.collection("consent_requests").where(filter=firestore.FieldFilter("doctor_id","==",did)).where(filter=firestore.FieldFilter("status","==","approved")).get()
    approved_ids=set(c.to_dict().get("worker_id","") for c in approved_consents)
    return render_template("add_record.html",profile=None,all_workers=all_workers,approved_ids=approved_ids,states=INDIAN_STATES)

@app.route("/doctor/add-record/<worker_id>", methods=["GET","POST"])
@doctor_required
def add_health_record(worker_id):
    db=get_db()
    worker_id=worker_id.strip().upper()
    pdoc=db.collection("worker_profiles").document(worker_id).get()
    if not pdoc.exists:
        # fallback: query by worker_id field
        pdocs=list(db.collection("worker_profiles").where(filter=firestore.FieldFilter("worker_id","==",worker_id)).get())
        if not pdocs:
            flash("Worker not found.","danger"); return redirect(url_for("search_worker"))
        pdoc=pdocs[0]
    profile=pdoc.to_dict(); did=session["user_id"]
    approved=list(db.collection("consent_requests").where(filter=firestore.FieldFilter("worker_id","==",worker_id)).where(filter=firestore.FieldFilter("doctor_id","==",did)).where(filter=firestore.FieldFilter("status","==","approved")).get())
    if not approved:
        flash("You need worker consent to add records.","warning"); return redirect(url_for("search_worker"))
    if request.method=="POST":
        rid=str(uuid.uuid4())
        rdata={"record_id":rid,"worker_id":worker_id,"worker_name":profile["name"],"date":request.form.get("date",datetime.now().strftime("%Y-%m-%d")),"diagnosis":request.form.get("diagnosis",""),"symptoms":request.form.get("symptoms",""),"treatment":request.form.get("treatment",""),"medicines":request.form.get("medicines",""),"hospital_name":request.form.get("hospital_name",""),"city":request.form.get("city",""),"state":request.form.get("state",""),"follow_up_date":request.form.get("follow_up_date",""),"notes":request.form.get("notes",""),"added_by_doctor_id":did,"added_by_doctor_name":session["user_name"],"created_at":datetime.now().isoformat()}
        db.collection("health_records").document(rid).set(rdata)
        log_audit("RECORD_ADDED",did,session["user_name"],worker_id=worker_id,details=f"Diagnosis:{rdata['diagnosis']}")
        if rdata["follow_up_date"] and profile.get("phone"):
            phone10=profile["phone"].replace("+91","")[-10:]
            send_sms(phone10,f"Reminder: Follow-up on {rdata['follow_up_date']} at {rdata['hospital_name']}. -MigrantHealth")
        flash(f"Health record added for {profile['name']}.","success")
        return redirect(url_for("search_worker",q=worker_id))
    all_workers=[w.to_dict() for w in db.collection("worker_profiles").get()]
    all_workers=sorted(all_workers,key=lambda x:x.get("name","").lower())
    approved_consents=db.collection("consent_requests").where(filter=firestore.FieldFilter("doctor_id","==",did)).where(filter=firestore.FieldFilter("status","==","approved")).get()
    approved_ids=set(c.to_dict().get("worker_id","") for c in approved_consents)
    return render_template("add_record.html",profile=profile,all_workers=all_workers,approved_ids=approved_ids,states=INDIAN_STATES)

# --- PUBLIC ---
@app.route("/public/worker/<worker_id>")
def public_worker_view(worker_id):
    db=get_db()
    pdoc=db.collection("worker_profiles").document(worker_id).get()
    if not pdoc.exists: return render_template("not_found.html")
    p=pdoc.to_dict()
    log_audit("QR_SCANNED","public","QR Scan",worker_id=worker_id)
    return render_template("public_profile.html",profile={k:p.get(k) for k in ["name","worker_id","blood_group","allergies","emergency_contact_name","emergency_contact_phone"]})

# --- ADMIN ROUTES ---
@app.route("/admin/dashboard")
@login_required
@admin_required
def admin_dashboard():
    db=get_db()
    workers=[w.to_dict() for w in db.collection("worker_profiles").get()]
    records=[r.to_dict() for r in db.collection("health_records").get()]
    total_users=len(db.collection("users").get())
    diag_count,state_count,work_type_count,monthly_records={},{},{},{}
    for r in records:
        d=r.get("diagnosis","Other"); diag_count[d]=diag_count.get(d,0)+1
        s=r.get("state","Unknown"); state_count[s]=state_count.get(s,0)+1
        dt=r.get("date","")
        if dt and len(dt)>=7:
            m=dt[:7]; monthly_records[m]=monthly_records.get(m,0)+1
    for w in workers:
        wt=w.get("work_type","Other"); work_type_count[wt]=work_type_count.get(wt,0)+1
    home_sc,curr_sc={},{}
    for w in workers:
        hs=w.get("home_state","Unknown"); home_sc[hs]=home_sc.get(hs,0)+1
        cs=w.get("current_state","Unknown"); curr_sc[cs]=curr_sc.get(cs,0)+1
    return render_template("admin_dashboard.html",
        total_workers=len(workers),total_records=len(records),total_users=total_users,
        workers=workers,name=session["user_name"],
        top_diagnoses=json.dumps(sorted(diag_count.items(),key=lambda x:x[1],reverse=True)[:8]),
        top_states=json.dumps(sorted(state_count.items(),key=lambda x:x[1],reverse=True)[:8]),
        monthly_records=json.dumps(sorted(monthly_records.items())[-12:]),
        top_work_types=json.dumps(sorted(work_type_count.items(),key=lambda x:x[1],reverse=True)[:6]),
        home_state_count=json.dumps(list(home_sc.items())[:10]),
        current_state_count=json.dumps(list(curr_sc.items())[:10]))

@app.route("/admin/audit-logs")
@login_required
@admin_required
def audit_logs():
    db=get_db()
    logs=db.collection("audit_logs").order_by("timestamp",direction=firestore.Query.DESCENDING).limit(200).get()
    return render_template("audit_logs.html",logs=[l.to_dict() for l in logs],name=session["user_name"])

@app.route("/admin/export-report")
@login_required
@admin_required
def export_report():
    db=get_db()
    workers=[w.to_dict() for w in db.collection("worker_profiles").get()]
    output=io.StringIO()
    fields=["worker_id","name","age","gender","blood_group","home_state","current_state","current_city","work_type","employer_name","created_at"]
    writer=csv.DictWriter(output,fieldnames=fields)
    writer.writeheader()
    for w in workers: writer.writerow({k:w.get(k,"") for k in fields})
    output.seek(0)
    byte_output=io.BytesIO(output.getvalue().encode("utf-8")); byte_output.seek(0)
    log_audit("REPORT_EXPORTED",session["user_id"],session["user_name"])
    return send_file(byte_output,mimetype="text/csv",as_attachment=True,download_name=f"migrant_workers_{datetime.now().strftime('%Y%m%d')}.csv")

@app.route("/api/worker/<worker_id>")
def api_get_worker(worker_id):
    db=get_db()
    doc=db.collection("worker_profiles").document(worker_id).get()
    if doc.exists:
        data=doc.to_dict(); data.pop("user_id",None)
        return jsonify({"success":True,"data":data})
    return jsonify({"success":False,"message":"Worker not found"}),404

@app.route("/worker/forgot-password")
def worker_forgot_password():
    return render_template("worker_forgot_password.html")

@app.route("/api/worker-forgot-otp", methods=["POST"])
def worker_forgot_otp():
    import random, time
    data = request.get_json() or {}
    phone = data.get("phone", "").strip()
    if not phone or not phone.isdigit() or len(phone) != 10:
        return jsonify({"success": False, "message": "Invalid phone number."})
    db = get_db()
    # Look up user by phone
    phone_full = f"+91{phone}"
    users = db.collection("users").where(filter=firestore.FieldFilter("phone", "==", phone_full)).get()
    if not users:
        users = db.collection("users").where(filter=firestore.FieldFilter("phone", "==", phone)).get()
    if not users:
        return jsonify({"success": False, "message": "No worker account found with this mobile number."})
    user_doc = users[0]
    user_data = user_doc.to_dict()
    if user_data.get("role", "worker") not in ("worker",):
        return jsonify({"success": False, "message": "This reset page is for worker accounts only."})
    otp = str(random.randint(100000, 999999))
    session["wfp_otp_code"]   = otp
    session["wfp_otp_phone"]  = phone_full
    session["wfp_otp_expiry"] = time.time() + 300
    session["wfp_user_id"]    = user_doc.id
    sent = send_sms(phone, otp) if FAST2SMS_KEY else False
    if sent:
        return jsonify({"success": True, "message": "OTP sent."})
    else:
        return jsonify({"success": True, "message": "OTP generated (dev mode).", "dev_otp": otp})

@app.route("/api/worker-reset-password", methods=["POST"])
def worker_reset_password():
    import time
    from werkzeug.security import generate_password_hash
    data = request.get_json() or {}
    phone = data.get("phone", "").strip()
    new_password = data.get("new_password", "").strip()
    stored_otp    = session.get("wfp_otp_code")
    stored_phone  = session.get("wfp_otp_phone")
    stored_expiry = session.get("wfp_otp_expiry", 0)
    user_id       = session.get("wfp_user_id")
    if not stored_otp:
        return jsonify({"success": False, "message": "OTP session expired. Please restart."})
    if time.time() > stored_expiry:
        session.pop("wfp_otp_code", None)
        return jsonify({"success": False, "message": "OTP has expired. Please request a new one."})
    if stored_phone not in (f"+91{phone}", phone):
        return jsonify({"success": False, "message": "Phone mismatch. Please restart."})
    if not user_id:
        return jsonify({"success": False, "message": "Session error. Please restart."})
    if len(new_password) < 8:
        return jsonify({"success": False, "message": "Password must be at least 8 characters."})
    try:
        db = get_db()
        hashed = generate_password_hash(new_password)
        db.collection("users").document(user_id).update({"password": hashed})
        session.pop("wfp_otp_code", None)
        session.pop("wfp_otp_phone", None)
        session.pop("wfp_otp_expiry", None)
        session.pop("wfp_user_id", None)
        log_audit("WORKER_PASSWORD_RESET", user_id, "self", details="Password reset via OTP")
        return jsonify({"success": True})
    except Exception as e:
        app.logger.error(f"Worker reset password error: {e}")
        return jsonify({"success": False, "message": "Server error. Please try again."})


if __name__=="__main__":
    print("\n🚀 Digital Health Record System — Enhanced MCA Edition")
    print("📌 Open: http://127.0.0.1:5000\n")
    app.run(debug=True)
