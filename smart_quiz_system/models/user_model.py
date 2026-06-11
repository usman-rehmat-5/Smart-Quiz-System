# models/user_model.py
from flask import current_app
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

def create_user(fullname, email, raw_password, role='student', department_id=None, section_id=None):
    mysql = current_app.extensions['mysql']
    cur = mysql.connection.cursor()
    hashed = generate_password_hash(raw_password)
    cur.execute("""
        INSERT INTO users (fullname, email, password, role, department_id, section_id, created_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s)
    """, (fullname, email, hashed, role, department_id, section_id, datetime.now()))
    mysql.connection.commit()
    user_id = cur.lastrowid
    cur.close()
    return user_id

def get_user_by_email(email):
    mysql = current_app.extensions['mysql']
    cur = mysql.connection.cursor()
    cur.execute("SELECT id, fullname, email, password, role, status FROM users WHERE email=%s", (email,))
    row = cur.fetchone()
    cur.close()
    return row

def get_user_by_id(user_id):
    mysql = current_app.extensions['mysql']
    cur = mysql.connection.cursor()
    cur.execute("SELECT id, fullname, email, role, department_id, section_id, status FROM users WHERE id=%s", (user_id,))
    row = cur.fetchone()
    cur.close()
    return row

def check_password(hashed_pw, raw_password):
    return check_password_hash(hashed_pw, raw_password)


