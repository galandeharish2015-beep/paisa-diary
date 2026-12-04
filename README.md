# Paisa Diary — Every Rupee. Every Day.
Household daily-billing PWA (Python 3.11+, SQLite, no dependencies). TESTING BUILD — use dummy data only.

Local: `ADMIN_EMAIL=owner@example.com ADMIN_PASSWORD='long-unique-password' python3 server.py` → http://localhost:8080
Free hosting (PythonAnywhere) uses `wsgi.py`. Android APKs: see `mobile/` + `.github/workflows/build-apk.yml`.
Env: ADMIN_EMAIL, ADMIN_PASSWORD (12+ chars), DB_PATH, PUBLIC_ORIGIN, SECURE_COOKIE=1, TRUST_PROXY=1 (only behind a proxy).
Admin APK opens `/?admin=1` (admin login required). Full step-by-step: the Paisa Diary Go-Live Guide.
Limitations: no password recovery/OTP, whole-snapshot saves, dev-grade server, backup/CSV downloads may not work inside the APK WebView.
