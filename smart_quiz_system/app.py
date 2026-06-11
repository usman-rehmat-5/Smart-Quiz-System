from flask import Flask, render_template, redirect, url_for, session
from extensions import mysql
from routes.auth_routes import auth_bp, ensure_default_admin, ensure_seeded_users, ensure_password_reset_columns
from routes.admin_routes import admin_bp, ensure_feature_tables
from routes.teacher_routes import teacher_bp, ensure_quiz_publish_column, ensure_question_marks_column, ensure_quiz_metadata_columns, ensure_question_correct_options_column, ensure_quiz_type_subjective
from routes.student_routes import student_bp
import MySQLdb.cursors
from dotenv import load_dotenv
import os

load_dotenv()

app = Flask(__name__)

# Secret key (session)
app.secret_key = os.getenv("SECRET_KEY", "fallback_dev_key_change_me")

# ---------------------------
# MYSQL CONFIG (XAMPP MySQL)
# ---------------------------
app.config['MYSQL_HOST'] = os.getenv("MYSQL_HOST", "localhost")
app.config['MYSQL_USER'] = os.getenv("MYSQL_USER", "root")
app.config['MYSQL_PASSWORD'] = os.getenv("MYSQL_PASSWORD", "")
app.config['MYSQL_DB'] = os.getenv("MYSQL_DB", "smartquiz")
app.config['MYSQL_CURSORCLASS'] = "DictCursor"

# Initialize MySQL with app
mysql.init_app(app)
with app.app_context():
    ensure_default_admin()
    ensure_seeded_users()
    ensure_password_reset_columns()
    ensure_feature_tables()
    ensure_quiz_publish_column()
    ensure_question_marks_column()
    ensure_quiz_metadata_columns()
    ensure_question_correct_options_column()
    ensure_quiz_type_subjective()

# ---------------------------
# Blueprints Register
# ---------------------------
app.register_blueprint(auth_bp)
app.register_blueprint(admin_bp)
app.register_blueprint(teacher_bp)
app.register_blueprint(student_bp)

@app.route("/")
def home():
    # If user is already logged in → go to correct dashboard
    if 'role' in session:
        if session['role'] == "admin":
            return redirect(url_for('admin_bp.dashboard'))
        elif session['role'] == "teacher":
            return redirect(url_for('teacher_bp.teacher_dashboard'))
        elif session['role'] == "student":
            return redirect(url_for('student_bp.student_dashboard'))

    return redirect(url_for('auth_bp.login'))

if __name__ == "__main__":
    app.run(debug=True)
