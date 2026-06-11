# Smart Quiz System 🎓

A web-based quiz management platform with **Admin**, **Teacher**, and **Student** roles. Built with Flask + MySQL.

## Features ✨

- **Three Roles**: Admin, Teacher, Student
- **Quiz Types**: Academic, Entrance, Subjective
- **MCQ + Subjective Questions**: Single/multi-correct answers, manual grading
- **Timer-Based Quizzes**: Client + server-side time enforcement
- **Cheating Detection**: Tab switch, window blur, copy prevention
- **Question Bank**: Copy questions across quizzes
- **Recheck Requests**: Students can request re-evaluation
- **Feedback System**: Students/Teachers can message admin
- **Reports**: Pass/fail analytics, cheating logs
- **Login Logs**: Audit trail for all logins

## Tech Stack 🛠️

| Component | Technology |
|-----------|-----------|
| Backend | Python 3.13+, Flask 3.1.2 |
| Database | MySQL (XAMPP) |
| ORM | Raw SQL via flask-mysqldb |
| Frontend | Tailwind CSS (CDN), vanilla JS |
| Auth | Werkzeug password hashing |

## Setup Guide 🚀

### 1. Prerequisites
- Python 3.13+
- XAMPP (MySQL)
- Git (optional)

### 2. Database Setup
```sql
-- Open phpMyAdmin or MySQL Workbench, run:
CREATE DATABASE IF NOT EXISTS smartquiz;
USE smartquiz;
-- Then import database/smartquiz.sql
```

### 3. Environment Config
```bash
cd smart_quiz_system
cp .env.example .env
# Edit .env with your settings (defaults work for local XAMPP)
```

### 4. Install & Run
```bash
# Create virtual environment
python -m venv venv
.\venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run the app
.\run_flask.bat
# Or: python app.py
```

Visit **http://localhost:5000**

## Default Credentials 🔑

| Role | Email | Password |
|------|-------|----------|
| Admin | usmanrehmat512@gmail.com | usman1234# |
| Teacher | usmanrehmat500@gmail.com | usman123 |
| Student | usmanrehmatm@gmail.com | usman123 |

> ⚠️ Change these in `.env` before production!

## Project Structure 📁

```
smart_quiz_system/
├── app.py                    # Entry point
├── extensions.py             # MySQL init
├── .env                      # Environment variables
├── requirements.txt          # Python dependencies
├── database/
│   └── smartquiz.sql         # Schema + seed data
├── models/
│   ├── user_model.py         # User queries
│   ├── quiz_model.py         # Quiz queries
│   └── attempt_model.py      # Attempt queries
├── routes/
│   ├── auth_routes.py        # Login, register, password reset
│   ├── admin_routes.py       # Admin panel
│   ├── teacher_routes.py     # Teacher panel
│   └── student_routes.py     # Student panel
├── templates/
│   ├── base.html             # Shared layout
│   ├── admin/                # Admin templates
│   ├── teacher/              # Teacher templates
│   └── student/              # Student templates
├── static/
│   ├── js/main.js            # Timer, cheating detection
│   ├── js/quiz.js            # Quiz-specific JS
│   ├── css/main.css          # Global styles
│   └── images/               # Logo, avatars
└── run_flask.bat             # Windows launch script
```

## Role Capabilities 👥

### Admin
- Dashboard with stats
- Manage users (add/block teachers & students)
- Manage departments
- Approve/reject recheck requests
- View reports & cheating logs
- View login logs & feedback

### Teacher
- Create/edit/publish quizzes
- Add/edit/delete questions
- Question bank with cross-quiz copy
- View attempts & manually grade subjective quizzes
- Manage recheck requests
- Contact admin

### Student
- View available quizzes
- Take timed quizzes (MCQ + subjective)
- View results & attempt history
- Submit feedback
- Request recheck
- Edit profile & change password

## Security Fixes Applied 🔒

- Secrets moved to `.env` file
- Rate limiting on login & forgot-password
- Server-side timer enforcement
- `.gitignore` prevents committing secrets
- Duplicate functions removed
- Dead code cleaned up

## License 📄

MIT
