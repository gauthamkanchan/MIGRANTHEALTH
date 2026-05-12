# MigrantHealth India — Enhanced MCA Major Project

## Overview
A full-stack Digital Health Record System for Migrant Workers in India — built with Flask + Firebase Firestore, featuring AI/ML capabilities, multilingual support, PWA offline mode, and government scheme integration.

---

## New Features Added (Enhanced Edition)

### 1. AI Symptom Checker
- Uses **Google Gemini API** for NLP-based symptom analysis
- Falls back to **rule-based expert system** (12 symptom categories) if no API key
- Supports **voice input** via Web Speech API
- Multilingual responses (English / Hindi / Kannada)
- **Text-to-speech** read aloud for illiterate workers

### 2. Disease Risk Predictor (ML Scoring)
- Scores 6 occupational diseases based on age, work type, state, and chronic conditions
- Visual risk dashboard with Chart.js doughnut + bar charts
- Preventive tips specific to work environment

### 3. Government Scheme Eligibility Checker
- 7 schemes: Ayushman Bharat, ESIC, BOCW, PM Suraksha Bima, e-Shram, and more
- Auto-matches based on worker profile (age, work type, gender, income)
- Direct links to official government websites

### 4. SOS Emergency Alert
- One-tap button on worker dashboard
- Sends SMS to emergency contact via Fast2SMS API
- Opens Google Maps with nearest hospital search
- All SOS events logged in Firestore

### 5. Vaccination Tracker
- Digital record of all vaccinations with dose tracking
- Next due date reminders
- List of recommended vaccines for migrant workers

### 6. Consent Management System (DISHA Compliance)
- Doctors must request access — workers approve/reject
- Consent requests stored in Firestore with timestamps
- Doctors can only view/add records after approval
- Addresses Digital Information Security in Healthcare Act (DISHA) requirements

### 7. Audit Trail
- Every action logged: logins, record access, SOS, consent events
- Admin-only audit log page with colour-coded action types
- Tamper-resistant Firestore storage with IP logging

### 8. Admin Analytics Dashboard
- Top diagnoses (bar chart)
- Records by state (doughnut chart)
- Monthly records trend (line chart)
- Workers by job type (bar chart)
- Migration pattern: Origin vs Destination states with visual bars

### 9. CSV/Report Export
- Admin can download all worker data as CSV
- One click from admin dashboard

### 10. Progressive Web App (PWA)
- `manifest.json` enables "Add to Home Screen" on mobile
- Service worker caches static assets for offline use
- Works without internet once installed

### 11. Follow-up SMS Reminders
- When doctor adds a follow-up date, worker gets SMS reminder automatically

---

## Tech Stack
| Layer | Technology |
|-------|-----------|
| Backend | Python 3 + Flask |
| Database | Firebase Firestore |
| Auth | Firebase Phone OTP |
| AI | Google Gemini API (+ rule-based fallback) |
| Charts | Chart.js 4 |
| SMS | Fast2SMS API |
| Frontend | Bootstrap 5.3 + Bootstrap Icons |
| Fonts | Sora + Plus Jakarta Sans |
| QR Code | python-qrcode |
| PWA | Service Worker + Web Manifest |
| Speech | Web Speech API (browser native) |

---

## Setup Instructions

### 1. Install dependencies
```bash
pip install flask firebase-admin python-dotenv "qrcode[pil]" Pillow requests
```

### 2. Firebase Setup
- Create a Firebase project at console.firebase.google.com
- Enable Firestore Database
- Enable Authentication → Phone
- Go to Project Settings → Service Accounts → Generate new private key
- Save as `serviceAccountKey.json` in project root

### 3. Environment variables
Create `.env`:
```
SECRET_KEY=your_random_secret_key_here
GEMINI_API_KEY=your_gemini_api_key_here       # optional, get free at ai.google.dev
FAST2SMS_API_KEY=your_fast2sms_key_here       # optional, get at fast2sms.com
GOOGLE_MAPS_API_KEY=your_maps_key_here        # optional
```

### 4. Run
```bash
python app.py
```
Open: http://127.0.0.1:5000

---

## Firestore Collections
| Collection | Purpose |
|-----------|---------|
| `users` | Registered users (workers, doctors, admins) |
| `worker_profiles` | Health profiles with Worker ID |
| `health_records` | Medical records added by doctors |
| `consent_requests` | Doctor access consent workflow |
| `vaccinations` | Worker vaccination records |
| `audit_logs` | Tamper-resistant action log |
| `sos_logs` | Emergency SOS events |

---

## Languages Supported
- English (EN)
- Hindi (हिंदी)
- Kannada (ಕನ್ನಡ)
- More can be added in `static/js/translations.js`

---

## API Endpoints
| Endpoint | Method | Description |
|---------|--------|-------------|
| `/api/send-otp` | POST | Send OTP for phone auth |
| `/api/sos` | POST | Trigger SOS alert |
| `/api/worker/<id>` | GET | Public worker data (JSON) |
| `/api/analytics/summary` | GET | Admin analytics summary |
| `/public/worker/<id>` | GET | QR scan public view |

---

## Project Structure
```
digital_health_migrant_enhanced/
├── app.py                          # Main Flask app (all routes + ML logic)
├── firebase_config.py              # Firebase initialization
├── requirements.txt
├── .env                            # API keys (not committed)
├── serviceAccountKey.json          # Firebase credentials (not committed)
├── static/
│   ├── manifest.json               # PWA manifest
│   ├── sw.js                       # Service worker (offline)
│   └── js/
│       └── translations.js         # Multilingual translations
└── templates/
    ├── base.html                   # Base template + nav + PWA
    ├── welcome.html                # Landing page
    ├── home.html                   # Feature overview
    ├── login.html                  # OTP login
    ├── register.html               # OTP registration
    ├── worker_dashboard.html       # Worker home (+ SOS + consent alerts)
    ├── doctor_dashboard.html       # Doctor home
    ├── admin_dashboard.html        # Analytics dashboard with charts
    ├── create_profile.html         # Worker profile form
    ├── search_worker.html          # Doctor: search + consent workflow
    ├── add_record.html             # Doctor: add health record
    ├── view_qr.html                # Worker QR code
    ├── public_profile.html         # QR scan emergency view
    ├── symptom_checker.html        # AI symptom checker (NEW)
    ├── risk_assessment.html        # Disease risk predictor (NEW)
    ├── scheme_checker.html         # Govt scheme eligibility (NEW)
    ├── vaccination_tracker.html    # Vaccination records (NEW)
    ├── audit_logs.html             # Admin audit trail (NEW)
    └── not_found.html
```

---

## Academic References
- DISHA (Digital Information Security in Healthcare Act) — Govt of India
- National Health Mission — Migrant Worker Health Guidelines
- Census 2011 — Internal Migration in India
- WHO Report on Occupational Health Risks for Construction Workers

---

*MCA Major Project — Enhanced Edition*
