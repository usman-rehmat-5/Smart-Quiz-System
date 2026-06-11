from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from extensions import mysql
from datetime import datetime, timedelta
import secrets
import os
import time
from collections import defaultdict
from dotenv import load_dotenv

load_dotenv()
auth_bp = Blueprint('auth_bp', __name__)

DEFAULT_ADMIN_NAME = os.getenv("ADMIN_NAME", "Usman Rehmat")
DEFAULT_ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "usmanrehmat512@gmail.com")
DEFAULT_ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "usman1234#")
SEEDED_USERS = [
    {
        "fullname": os.getenv("SEED_TEACHER_NAME", "Usman Teacher"),
        "email": os.getenv("SEED_TEACHER_EMAIL", "usmanrehmat500@gmail.com"),
        "password": os.getenv("SEED_TEACHER_PASSWORD", "usman123"),
        "role": "teacher",
    },
    {
        "fullname": os.getenv("SEED_STUDENT_NAME", "Usman Student"),
        "email": os.getenv("SEED_STUDENT_EMAIL", "usmanrehmatm@gmail.com"),
        "password": os.getenv("SEED_STUDENT_PASSWORD", "usman123"),
        "role": "student",
    },
]


def ensure_default_admin():
    cur = mysql.connection.cursor()
    cur.execute("SELECT id, fullname, password, role, status FROM users WHERE email=%s", (DEFAULT_ADMIN_EMAIL,))
    row = cur.fetchone()

    if row:
        user_id = row['id'] if isinstance(row, dict) else row[0]
        fullname = row['fullname'] if isinstance(row, dict) else row[1]
        password = row['password'] if isinstance(row, dict) else row[2]
        role = row['role'] if isinstance(row, dict) else row[3]
        status = row['status'] if isinstance(row, dict) else row[4]

        needs_update = (
            fullname != DEFAULT_ADMIN_NAME
            or role != 'admin'
            or status != 'active'
            or not check_password_hash(password, DEFAULT_ADMIN_PASSWORD)
        )

        if needs_update:
            hashed_password = generate_password_hash(DEFAULT_ADMIN_PASSWORD)
            cur.execute("""
                UPDATE users
                SET fullname=%s, password=%s, role='admin', status='active'
                WHERE id=%s
            """, (DEFAULT_ADMIN_NAME, hashed_password, user_id))
            mysql.connection.commit()
    else:
        hashed_password = generate_password_hash(DEFAULT_ADMIN_PASSWORD)
        cur.execute("""
            INSERT INTO users (fullname, email, password, role, status)
            VALUES (%s, %s, %s, 'admin', 'active')
        """, (DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_EMAIL, hashed_password))
        mysql.connection.commit()
    cur.close()


def ensure_seeded_users():
    cur = mysql.connection.cursor()
    for seeded in SEEDED_USERS:
        cur.execute("SELECT id, fullname, password, role, status FROM users WHERE email=%s", (seeded["email"],))
        row = cur.fetchone()
        if row:
            user_id = row['id'] if isinstance(row, dict) else row[0]
            fullname = row['fullname'] if isinstance(row, dict) else row[1]
            password = row['password'] if isinstance(row, dict) else row[2]
            role = row['role'] if isinstance(row, dict) else row[3]
            status = row['status'] if isinstance(row, dict) else row[4]

            needs_update = (
                fullname != seeded["fullname"]
                or role != seeded["role"]
                or status != "active"
                or not check_password_hash(password, seeded["password"])
            )

            if needs_update:
                cur.execute("""
                    UPDATE users
                    SET fullname=%s, password=%s, role=%s, status='active'
                    WHERE id=%s
                """, (
                    seeded["fullname"],
                    generate_password_hash(seeded["password"]),
                    seeded["role"],
                    user_id,
                ))
                mysql.connection.commit()
        else:
            cur.execute("""
                INSERT INTO users (fullname, email, password, role, status)
                VALUES (%s, %s, %s, %s, 'active')
            """, (
                seeded["fullname"],
                seeded["email"],
                generate_password_hash(seeded["password"]),
                seeded["role"],
            ))
            mysql.connection.commit()
    cur.close()

def ensure_password_reset_columns():
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT COUNT(*) AS cnt
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'users'
          AND COLUMN_NAME = 'reset_token'
    """)
    row = cur.fetchone()
    if not row or int(row['cnt']) == 0:
        cur.execute("ALTER TABLE users ADD COLUMN reset_token VARCHAR(255) NULL")
        mysql.connection.commit()
    cur.execute("""
        SELECT COUNT(*) AS cnt
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'users'
          AND COLUMN_NAME = 'reset_token_expiry'
    """)
    row = cur.fetchone()
    if not row or int(row['cnt']) == 0:
        cur.execute("ALTER TABLE users ADD COLUMN reset_token_expiry DATETIME NULL")
        mysql.connection.commit()
    cur.close()

# -----------------------------
# LOGIN
# -----------------------------
@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    ensure_default_admin()
    ensure_seeded_users()

    if request.method == 'POST':
        if not _check_rate_limit(request.remote_addr):
            flash("Too many login attempts. Please try again later.", "error")
            return render_template('login.html')

        email = request.form['email']
        password = request.form['password']

        cur = mysql.connection.cursor()

        cur.execute("SELECT * FROM users WHERE email=%s", (email,))
        user = cur.fetchone()
        cur.close()

        if not user:
            flash("Email not found!", "error")
            return render_template('login.html')

        if not check_password_hash(user['password'], password):
            flash("Incorrect password!", "error")
            return render_template('login.html')

        # LOGIN SUCCESS
        session['user_id'] = user['id']
        session['role'] = user['role']
        session['name'] = user['fullname']

        # Log successful login if table exists.
        try:
            log_cur = mysql.connection.cursor()
            log_cur.execute("""
                SELECT 1
                FROM information_schema.tables
                WHERE table_schema = DATABASE() AND table_name = 'login_logs'
                LIMIT 1
            """)
            if log_cur.fetchone():
                log_cur.execute("""
                    INSERT INTO login_logs (user_id, ip_address, user_agent)
                    VALUES (%s, %s, %s)
                """, (
                    user['id'],
                    request.remote_addr,
                    (request.headers.get('User-Agent') or '')[:255]
                ))
                mysql.connection.commit()
            log_cur.close()
        except Exception:
            # Login should never fail because logging failed.
            pass

        # REDIRECT ACCORDING TO ROLE
        if user['role'] == 'admin':
            return redirect(url_for('admin_bp.dashboard'))
        elif user['role'] == 'teacher':
            return redirect(url_for('teacher_bp.teacher_dashboard'))
        else:
            return redirect(url_for('student_bp.student_dashboard'))

    return render_template('login.html')


# -----------------------------
# REGISTER
# -----------------------------
@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        fullname = request.form['fullname']
        email = request.form['email']
        password = generate_password_hash(request.form['password'])
        role_by_email = {
            "usmanrehmat500@gmail.com": "teacher",
            "usmanrehmatm@gmail.com": "student",
        }
        role = role_by_email.get(email.lower(), "student")

        cur = mysql.connection.cursor()

        cur.execute("SELECT id FROM users WHERE email=%s", (email,))
        if cur.fetchone():
            cur.close()
            flash("Email already registered. Please login.", "error")
            return render_template('register.html')

        cur.execute("""
            INSERT INTO users (fullname, email, password, role, status)
            VALUES (%s,%s,%s,%s,'active')
        """, (fullname, email, password, role))

        mysql.connection.commit()
        cur.close()

        flash("Registered successfully! Now login.", "success")
        return redirect(url_for('auth_bp.login'))

    return render_template('register.html')


# -----------------------------
# FORGOT PASSWORD
# -----------------------------
_rate_limit_store = {}

def _check_rate_limit(ip, max_attempts=5, window=300):
    now = time.time()
    if ip not in _rate_limit_store:
        _rate_limit_store[ip] = []
    _rate_limit_store[ip] = [t for t in _rate_limit_store[ip] if now - t < window]
    if len(_rate_limit_store[ip]) >= max_attempts:
        return False
    _rate_limit_store[ip].append(now)
    return True

@auth_bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        if not _check_rate_limit(request.remote_addr):
            flash("Too many attempts. Please try again later.", "error")
            return redirect(url_for('auth_bp.forgot_password'))

        email = request.form['email']
        cur = mysql.connection.cursor()
        cur.execute("SELECT id FROM users WHERE email=%s", (email,))
        user = cur.fetchone()

        if user:
            token = secrets.token_urlsafe(32)
            expiry = datetime.now() + timedelta(hours=1)
            cur.execute("UPDATE users SET reset_token=%s, reset_token_expiry=%s WHERE id=%s",
                        (token, expiry, user['id']))
            mysql.connection.commit()
            reset_link = url_for('auth_bp.reset_password', token=token, _external=True)
            flash(f"Reset link (dev mode): {reset_link}", "success")
        else:
            flash("If this email exists, a reset link has been sent.", "success")

        cur.close()
        return redirect(url_for('auth_bp.forgot_password'))

    return render_template('forgot_password.html')

# -----------------------------
# RESET PASSWORD
# -----------------------------
@auth_bp.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    cur = mysql.connection.cursor()
    cur.execute("SELECT id FROM users WHERE reset_token=%s AND reset_token_expiry > NOW()", (token,))
    user = cur.fetchone()

    if not user:
        cur.close()
        flash("Invalid or expired reset link.", "error")
        return redirect(url_for('auth_bp.forgot_password'))

    if request.method == 'POST':
        password = request.form['password']
        confirm = request.form['confirm_password']
        if password != confirm:
            flash("Passwords do not match.", "error")
            return render_template('reset_password.html', token=token)
        hashed = generate_password_hash(password)
        cur.execute("UPDATE users SET password=%s, reset_token=NULL, reset_token_expiry=NULL WHERE id=%s",
                    (hashed, user['id']))
        mysql.connection.commit()
        cur.close()
        flash("Password reset successful! Login now.", "success")
        return redirect(url_for('auth_bp.login'))

    cur.close()
    return render_template('reset_password.html', token=token)

# -----------------------------
# LOGOUT
# -----------------------------
@auth_bp.route('/logout', methods=['GET', 'POST'])
def logout():
    session.clear()
    return redirect(url_for('auth_bp.login'))
