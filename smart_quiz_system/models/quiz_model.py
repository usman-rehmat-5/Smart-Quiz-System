# models/quiz_model.py
from flask import current_app
from datetime import datetime

def create_quiz(title, description, quiz_type, time_limit, total_marks, created_by, department_id=None, section_id=None):
    mysql = current_app.extensions['mysql']
    cur = mysql.connection.cursor()
    cur.execute("""
        INSERT INTO quizzes (title, description, quiz_type, time_limit, total_marks, created_by, department_id, section_id, created_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, (title, description, quiz_type, time_limit, total_marks, created_by, department_id, section_id, datetime.now()))
    mysql.connection.commit()
    qid = cur.lastrowid
    cur.close()
    return qid

def get_recent_quizzes(limit=6):
    mysql = current_app.extensions['mysql']
    cur = mysql.connection.cursor()
    cur.execute("SELECT id, title, quiz_type, time_limit, total_marks FROM quizzes ORDER BY id DESC LIMIT %s", (limit,))
    rows = cur.fetchall()
    cur.close()
    return rows

def get_all_quizzes():
    mysql = current_app.extensions['mysql']
    cur = mysql.connection.cursor()
    cur.execute("SELECT id, title, description, quiz_type, time_limit, total_marks FROM quizzes ORDER BY id DESC")
    rows = cur.fetchall()
    cur.close()
    return rows

def get_quiz_by_id(quiz_id):
    mysql = current_app.extensions['mysql']
    cur = mysql.connection.cursor()
    cur.execute("SELECT id, title, description, quiz_type, time_limit, total_marks FROM quizzes WHERE id=%s", (quiz_id,))
    q = cur.fetchone()
    cur.close()
    return q

def get_questions_for_quiz(quiz_id):
    mysql = current_app.extensions['mysql']
    cur = mysql.connection.cursor()
    cur.execute("SELECT id, question_text, option1, option2, option3, option4, correct_option, marks FROM questions WHERE quiz_id=%s ORDER BY id", (quiz_id,))
    qs = cur.fetchall()
    cur.close()
    return qs


