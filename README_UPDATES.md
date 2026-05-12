# Digital Health Record System — Multi-language Update

## What's New in This Version

### ✅ Multi-language Support (English / हिंदी / ಕನ್ನಡ)
- Language switcher added to **every page** (navbar + welcome page header)
- All UI text translated: buttons, labels, headings, alerts, placeholders
- Language preference is saved in browser localStorage — persists across pages
- Translations live in: `static/js/translations.js`
- To add more languages: add a new key block in `TRANSLATIONS` object in `translations.js`

### ✅ Removed SIH/Hackathon References
- Removed "Smart India Hackathon 2025 · SIH25083" pill from welcome page
- Removed hero badge "Smart India Hackathon 2025 · SIH25083" from home page
- App is now presented as a standalone product

### ✅ Dark Mode — Unchanged (still works)

---

## How to Run

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Set up Firebase
- Place your `serviceAccountKey.json` in the project root
- Update `.env` with your `SECRET_KEY`

### 3. Run the app
```bash
python app.py
```
Then open: http://127.0.0.1:5000

---

## How the Language System Works

The translations file is at `static/js/translations.js`.

It exports:
- `TRANSLATIONS` — object with `en`, `hi`, `kn` keys
- `t(key)` — returns translated string for current language
- `setLang(lang)` — switches language and re-applies all translations
- `applyTranslations(lang)` — updates all `[data-i18n]` elements

### To add a new language (e.g. Tamil):
1. Add `ta: { ... }` block in `TRANSLATIONS` in `translations.js`
2. Add a button in the `lang-switcher` div in `base.html` and `welcome.html`:
   ```html
   <span class="lang-divider">|</span>
   <button class="lang-btn" data-lang="ta" onclick="setLang('ta')">த</button>
   ```

### To translate a new HTML element:
Add `data-i18n="your_key"` attribute to the element, and define `your_key` in all language blocks.

---

## File Structure
```
digital_health_migrant/
├── app.py                  # Flask app (unchanged)
├── firebase_config.py      # Firebase init
├── requirements.txt        # Dependencies
├── .env                    # Secrets (not committed)
├── serviceAccountKey.json  # Firebase credentials
├── static/
│   └── js/
│       └── translations.js # ← NEW: all translations
└── templates/
    ├── base.html           # ← Updated: lang switcher in navbar
    ├── welcome.html        # ← Updated: lang switcher + i18n
    ├── home.html           # ← Updated: i18n attributes
    ├── login.html          # ← Updated: i18n + translated JS alerts
    ├── register.html       # ← Updated: i18n + translated JS alerts
    ├── worker_dashboard.html
    ├── doctor_dashboard.html
    ├── admin_dashboard.html
    ├── create_profile.html
    ├── search_worker.html
    ├── add_record.html
    ├── view_qr.html
    ├── public_profile.html
    └── not_found.html
```
