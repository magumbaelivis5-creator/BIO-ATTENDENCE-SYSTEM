# 🧬 BioAttend — Biometric Attendance System

A full-featured Django attendance system with PIN-based biometric authentication.

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Apply migrations
python manage.py migrate

# 3. Seed demo data (optional)
python manage.py seed_data

# 4. Run the server
python manage.py runserver
```

## Default Credentials

| Role         | Username | Password   | PIN  |
|--------------|----------|------------|------|
| Admin        | admin    | admin123   | —    |
| Employee 1   | emp001   | pass1234   | 1234 |
| Employee 2   | emp002   | pass1234   | 1234 |
| Employee 3   | emp003   | pass1234   | 1234 |

## URLs

| URL              | Description                     |
|------------------|---------------------------------|
| `/`              | Dashboard (login required)      |
| `/login/`        | Login page                      |
| `/terminal/`     | Public clock-in/out terminal    |
| `/employees/`    | Employee management (admin)     |
| `/attendance/`   | Attendance records              |
| `/reports/`      | Reports + CSV/PDF export        |
| `/leaves/`       | Leave request management        |
| `/departments/`  | Department management (admin)   |
| `/profile/`      | Employee profile & PIN change   |
| `/admin/`        | Django admin panel              |

## Features

- ✅ PIN-based biometric clock-in/out terminal
- ✅ Visual numpad with PIN dots
- ✅ Auto late detection (after 08:00)
- ✅ Employee registration with photo
- ✅ Admin dashboard with real-time stats
- ✅ Reports with CSV + PDF export
- ✅ Leave request system with approval workflow
- ✅ Email notifications on clock-in/out
- ✅ Department management
- ✅ Manual attendance entry
- ✅ SQLite database (zero-config)

## Email Setup

Edit `settings.py` to configure real email:
```python
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST_USER = 'your@gmail.com'
EMAIL_HOST_PASSWORD = 'your-app-password'
```
