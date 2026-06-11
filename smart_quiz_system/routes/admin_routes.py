# routes/admin_routes.py

from flask import Blueprint, render_template, request, session, redirect, url_for, flash
from datetime import datetime
from werkzeug.security import generate_password_hash
from extensions import mysql

admin_bp = Blueprint("admin_bp", __name__, url_prefix="/admin", template_folder="../templates")

# ---------------------------------------------------------
# AUTHORIZATION CHECK
# ---------------------------------------------------------
def admin_required():
    return session.get('user_id') and session.get('role') == 'admin'


def table_exists(cur, table_name):
    cur.execute("""
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema = DATABASE() AND table_name = %s
        LIMIT 1
    """, (table_name,))
    return cur.fetchone() is not None


def first_existing_table(cur, table_names):
    for name in table_names:
        if table_exists(cur, name):
            return name
    return None


def ensure_feature_tables():
    cur = mysql.connection.cursor()

    # Create login_logs if missing so /admin/login-logs can always work.
    if not table_exists(cur, "login_logs"):
        cur.execute("""
            CREATE TABLE IF NOT EXISTS login_logs (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                ip_address VARCHAR(45),
                user_agent VARCHAR(255),
                time DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        mysql.connection.commit()

    # Create attempt_answers if missing so quiz submissions can persist per-question answers.
    if not table_exists(cur, "attempt_answers"):
        cur.execute("""
            CREATE TABLE IF NOT EXISTS attempt_answers (
                id INT AUTO_INCREMENT PRIMARY KEY,
                attempt_id INT NOT NULL,
                question_id INT NOT NULL,
                selected_option INT,
                selected_options VARCHAR(20) NULL,
                subjective_answer TEXT NULL,
                is_correct TINYINT(1) DEFAULT 0,
                answered_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (attempt_id) REFERENCES attempts(id),
                FOREIGN KEY (question_id) REFERENCES questions(id)
            )
        """)
        mysql.connection.commit()
    else:
        cur.execute("""
            SELECT COUNT(*) AS cnt
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'attempt_answers'
              AND COLUMN_NAME = 'selected_options'
        """)
        selected_options_exists = cur.fetchone()
        if not selected_options_exists or int(selected_options_exists.get('cnt', 0)) == 0:
            cur.execute("ALTER TABLE attempt_answers ADD COLUMN selected_options VARCHAR(20) NULL")
            mysql.connection.commit()

        cur.execute("""
            SELECT COUNT(*) AS cnt
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'attempt_answers'
              AND COLUMN_NAME = 'subjective_answer'
        """)
        subjective_answer_exists = cur.fetchone()
        if not subjective_answer_exists or int(subjective_answer_exists.get('cnt', 0)) == 0:
            cur.execute("ALTER TABLE attempt_answers ADD COLUMN subjective_answer TEXT NULL")
            mysql.connection.commit()

    # Keep compatibility with older schema using recheck_requests.
    # Create rechecks only if neither table exists.
    recheck_table = first_existing_table(cur, ["rechecks", "recheck_requests"])
    if not recheck_table:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS rechecks (
                id INT AUTO_INCREMENT PRIMARY KEY,
                student_id INT NOT NULL,
                quiz_id INT NOT NULL,
                reason TEXT NOT NULL,
                status ENUM('pending','approved','rejected') DEFAULT 'pending',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (student_id) REFERENCES users(id),
                FOREIGN KEY (quiz_id) REFERENCES quizzes(id)
            )
        """)
        mysql.connection.commit()

    cur.close()


# ---------------------------------------------------------
# 1) ADMIN DASHBOARD
# ---------------------------------------------------------
@admin_bp.route("/dashboard")
def dashboard():
    if not admin_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()

    cur.execute("SELECT COUNT(*) AS total FROM users WHERE role='student'")
    total_students = cur.fetchone()['total']

    cur.execute("SELECT COUNT(*) AS total FROM users WHERE role='teacher'")
    total_teachers = cur.fetchone()['total']

    cur.execute("SELECT COUNT(*) AS total FROM quizzes")
    total_quizzes = cur.fetchone()['total']

    cur.execute("SELECT COUNT(*) AS total FROM attempts")
    total_attempts = cur.fetchone()['total']

    cur.close()

    return render_template(
        "admin/admin_dashboard.html",
        total_students=total_students,
        total_teachers=total_teachers,
        total_quizzes=total_quizzes,
        total_attempts=total_attempts
    )


# ---------------------------------------------------------
# 2) MANAGE USERS (Students + Teachers)
# ---------------------------------------------------------
@admin_bp.route("/users")
def users():
    if not admin_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    cur.execute("SELECT id, fullname, email, role, status FROM users ORDER BY role ASC")
    rows = cur.fetchall()
    cur.close()

    return render_template("admin/manage_users.html", users=rows)


@admin_bp.route("/users/add-student", methods=["POST"])
def add_student():
    if not admin_required():
        return redirect(url_for('auth_bp.login'))

    fullname = (request.form.get("fullname") or "").strip()
    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""

    if not fullname or not email or not password:
        flash("Student name, email and password are required.", "error")
        return redirect(url_for("admin_bp.users"))

    cur = mysql.connection.cursor()
    cur.execute("SELECT id FROM users WHERE email=%s", (email,))
    if cur.fetchone():
        cur.close()
        flash("Email already exists.", "error")
        return redirect(url_for("admin_bp.users"))

    cur.execute("""
        INSERT INTO users (fullname, email, password, role, status)
        VALUES (%s, %s, %s, 'student', 'active')
    """, (fullname, email, generate_password_hash(password)))
    mysql.connection.commit()
    cur.close()
    flash("Student created successfully.", "success")
    return redirect(url_for("admin_bp.users"))


@admin_bp.route("/users/add-teacher", methods=["POST"])
def add_teacher():
    if not admin_required():
        return redirect(url_for('auth_bp.login'))

    fullname = (request.form.get("fullname") or "").strip()
    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""

    if not fullname or not email or not password:
        flash("Teacher name, email and password are required.", "error")
        return redirect(url_for("admin_bp.users"))

    cur = mysql.connection.cursor()
    cur.execute("SELECT id FROM users WHERE email=%s", (email,))
    if cur.fetchone():
        cur.close()
        flash("Email already exists.", "error")
        return redirect(url_for("admin_bp.users"))

    cur.execute("""
        INSERT INTO users (fullname, email, password, role, status)
        VALUES (%s, %s, %s, 'teacher', 'active')
    """, (fullname, email, generate_password_hash(password)))
    mysql.connection.commit()
    cur.close()
    flash("Teacher created successfully.", "success")
    return redirect(url_for("admin_bp.users"))


@admin_bp.route("/user/toggle/<int:user_id>")
def toggle_user_status(user_id):
    if not admin_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()

    cur.execute("SELECT status FROM users WHERE id=%s", (user_id,))
    row = cur.fetchone()
    if not row:
        cur.close()
        flash("User not found", "error")
        return redirect(url_for("admin_bp.users"))
    status = row['status']

    new_status = "active" if status == "blocked" else "blocked"

    cur.execute("UPDATE users SET status=%s WHERE id=%s", (new_status, user_id))
    mysql.connection.commit()
    cur.close()

    flash("User status updated", "success")
    return redirect(url_for("admin_bp.users"))


# ---------------------------------------------------------
# 3) MANAGE DEPARTMENTS
# ---------------------------------------------------------
@admin_bp.route("/departments", methods=['GET', 'POST'])
def departments():
    if not admin_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()

    if request.method == "POST":
        name = request.form.get("name")
        if name:
            cur.execute("INSERT INTO departments (name) VALUES (%s)", (name,))
            mysql.connection.commit()
            flash("Department added!", "success")

    cur.execute("SELECT id, name FROM departments ORDER BY id DESC")
    rows = cur.fetchall()
    cur.close()

    return render_template("admin/manage_departments.html", departments=rows)


@admin_bp.route("/departments/add", methods=['GET', 'POST'])
def add_department():
    if not admin_required():
        return redirect(url_for('auth_bp.login'))

    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        if name:
            cur = mysql.connection.cursor()
            cur.execute("INSERT INTO departments (name) VALUES (%s)", (name,))
            mysql.connection.commit()
            cur.close()
            flash("Department added!", "success")
        else:
            flash("Department name is required.", "error")

    return redirect(url_for("admin_bp.departments"))


@admin_bp.route("/department/delete/<int:dept_id>")
def delete_department(dept_id):
    if not admin_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    cur.execute("DELETE FROM departments WHERE id=%s", (dept_id,))
    mysql.connection.commit()
    cur.close()

    flash("Department removed!", "success")
    return redirect(url_for("admin_bp.departments"))


@admin_bp.route("/departments/delete/<int:dept_id>")
def delete_department_compat(dept_id):
    return delete_department(dept_id)


# ---------------------------------------------------------
# 4) RECHECK REQUESTS
# ---------------------------------------------------------
@admin_bp.route("/rechecks")
def rechecks():
    if not admin_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    recheck_table = first_existing_table(cur, ["rechecks", "recheck_requests"])
    if not recheck_table:
        cur.close()
        flash("Rechecks feature is not available: table is missing.", "error")
        return render_template("admin/admin_rechecks.html", requests=[])

    if recheck_table == "rechecks":
        cur.execute("""
            SELECT r.id, r.reason, r.status, u.fullname, q.title
            FROM rechecks r
            JOIN users u ON r.student_id = u.id
            JOIN quizzes q ON r.quiz_id = q.id
            WHERE r.reason NOT LIKE '[Target:teacher]%%'
            ORDER BY r.id DESC
        """)
    else:
        cur.execute("""
            SELECT rr.id, rr.reason, rr.status, u.fullname, q.title
            FROM recheck_requests rr
            JOIN users u ON rr.student_id = u.id
            JOIN attempts a ON rr.attempt_id = a.id
            JOIN quizzes q ON a.quiz_id = q.id
            WHERE rr.reason NOT LIKE '[Target:teacher]%%'
            ORDER BY rr.id DESC
        """)
    rows = cur.fetchall()
    for r in rows:
        r["reason"] = (r.get("reason") or "").replace("[Target:admin] ", "").replace("[Target:teacher] ", "")
    cur.close()

    return render_template("admin/admin_rechecks.html", requests=rows)


@admin_bp.route("/recheck/approve/<int:req_id>")
def approve_recheck(req_id):
    if not admin_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    recheck_table = first_existing_table(cur, ["rechecks", "recheck_requests"])
    if not recheck_table:
        cur.close()
        flash("Rechecks feature is not available: table is missing.", "error")
        return redirect(url_for("admin_bp.rechecks"))

    if recheck_table == "rechecks":
        cur.execute("UPDATE rechecks SET status='approved' WHERE id=%s", (req_id,))
    else:
        cur.execute("UPDATE recheck_requests SET status='accepted' WHERE id=%s", (req_id,))
    mysql.connection.commit()
    cur.close()

    flash("Recheck approved!", "success")
    return redirect(url_for("admin_bp.rechecks"))

@admin_bp.route("/recheck/reject/<int:req_id>")
def reject_recheck(req_id):
    if not admin_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    recheck_table = first_existing_table(cur, ["rechecks", "recheck_requests"])
    if not recheck_table:
        cur.close()
        flash("Rechecks feature is not available: table is missing.", "error")
        return redirect(url_for("admin_bp.rechecks"))

    if recheck_table == "rechecks":
        cur.execute("UPDATE rechecks SET status='rejected' WHERE id=%s", (req_id,))
    else:
        cur.execute("UPDATE recheck_requests SET status='rejected' WHERE id=%s", (req_id,))
    mysql.connection.commit()
    cur.close()

    flash("Recheck rejected.", "success")
    return redirect(url_for("admin_bp.rechecks"))


# ---------------------------------------------------------
# 5) REPORTS (Quiz analytics)
# ---------------------------------------------------------
@admin_bp.route("/reports")
def reports():
    if not admin_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()

    cur.execute("""
        SELECT
            q.id AS quiz_id,
            q.title AS quiz_title,
            COUNT(DISTINCT a.student_id) AS total,
            SUM(CASE WHEN r.score IS NOT NULL AND r.score >= (IFNULL(q.total_marks, 0) * 0.5) THEN 1 ELSE 0 END) AS passed,
            SUM(CASE WHEN r.score IS NOT NULL AND r.score <  (IFNULL(q.total_marks, 0) * 0.5) THEN 1 ELSE 0 END) AS failed
        FROM quizzes q
        LEFT JOIN attempts a ON q.id = a.quiz_id
        LEFT JOIN results r ON a.id = r.attempt_id
        GROUP BY q.id, q.title, q.total_marks
        ORDER BY q.id DESC
    """)
    rows = cur.fetchall() or []

    cheating = []
    if table_exists(cur, "cheating_logs"):
        cur.execute("""
            SELECT u.fullname, q.title AS quiz_title, COUNT(c.id) AS warnings
            FROM cheating_logs c
            JOIN attempts a ON c.attempt_id = a.id
            JOIN users u ON a.student_id = u.id
            JOIN quizzes q ON a.quiz_id = q.id
            GROUP BY a.id, u.fullname, q.title
            ORDER BY warnings DESC, MAX(c.logged_at) DESC
        """)
        cheating = cur.fetchall() or []

    cur.execute("SELECT COUNT(*) AS total FROM users")
    total_users = cur.fetchone()['total']
    cur.execute("SELECT COUNT(*) AS total FROM quizzes")
    total_quizzes = cur.fetchone()['total']
    cur.execute("SELECT COUNT(*) AS total FROM attempts")
    total_attempts = cur.fetchone()['total']
    cur.close()

    return render_template(
        "admin/view_reports.html",
        reports=rows,
        cheating=cheating,
        total_users=total_users,
        total_quizzes=total_quizzes,
        total_attempts=total_attempts,
    )


# ---------------------------------------------------------
# 6) FEEDBACK LIST
# ---------------------------------------------------------
@admin_bp.route("/feedback")
def feedback():
    if not admin_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()

    cur.execute("""
        SELECT f.id, f.message, f.created_at, u.fullname, u.role
        FROM feedback f
        JOIN users u ON f.user_id = u.id
        ORDER BY f.id DESC
    """)
    rows = cur.fetchall()
    cur.close()

    return render_template("admin/admin_feedback.html", feedbacks=rows)


# ---------------------------------------------------------
# 7) LOGIN LOGS
# ---------------------------------------------------------
@admin_bp.route("/login-logs")
def login_logs():
    if not admin_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    if not table_exists(cur, "login_logs"):
        cur.close()
        flash("Login logs feature is not available: 'login_logs' table is missing.", "error")
        return render_template("admin/admin_login_logs.html", logs=[])

    cur.execute("""
        SELECT
            u.fullname AS username,
            u.role AS role,
            l.ip_address AS ip,
            l.time AS login_time
        FROM login_logs l
        LEFT JOIN users u ON u.id = l.user_id
        ORDER BY l.id DESC
    """)
    rows = cur.fetchall() or []
    cur.close()

    return render_template("admin/admin_login_logs.html", logs=rows)


# ---------------------------------------------------------
# 8) ADMIN PROFILE (Update name/email/password)
# ---------------------------------------------------------
@admin_bp.route("/profile", methods=['GET', 'POST'])
def profile():
    if not admin_required():
        return redirect(url_for('auth_bp.login'))

    user_id = session['user_id']
    cur = mysql.connection.cursor()

    if request.method == "POST":
        fullname = request.form.get("fullname")
        email = request.form.get("email")

        cur.execute("UPDATE users SET fullname=%s, email=%s WHERE id=%s",
                    (fullname, email, user_id))
        mysql.connection.commit()

        flash("Profile updated!", "success")

    cur.execute("SELECT fullname, email FROM users WHERE id=%s", (user_id,))
    row = cur.fetchone()
    cur.close()

    return render_template("admin/admin_profile.html", user=row)
