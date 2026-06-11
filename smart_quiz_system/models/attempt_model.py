# models/attempt_model.py
from flask import current_app
from datetime import datetime

def create_attempt(student_id, quiz_id, ip=None, user_agent=None):
    mysql = current_app.extensions['mysql']
    cur = mysql.connection.cursor()
    cur.execute("INSERT INTO attempts (student_id, quiz_id, start_time, status, ip_address, user_agent) VALUES (%s,%s,%s,%s,%s,%s)",
                (student_id, quiz_id, datetime.now(), 'in-progress', ip, user_agent))
    mysql.connection.commit()
    aid = cur.lastrowid
    cur.close()
    return aid

def add_answer(attempt_id, question_id, selected_option, is_correct):
    mysql = current_app.extensions['mysql']
    cur = mysql.connection.cursor()
    cur.execute("""
        INSERT INTO attempt_answers (attempt_id, question_id, selected_option, is_correct, answered_at)
        VALUES (%s,%s,%s,%s,%s)
    """, (attempt_id, question_id, selected_option, is_correct, datetime.now()))
    mysql.connection.commit()
    cur.close()

def finalize_attempt(attempt_id, total_score, total_marks):
    mysql = current_app.extensions['mysql']
    cur = mysql.connection.cursor()
    cur.execute("UPDATE attempts SET end_time=%s, status=%s WHERE id=%s", (datetime.now(), 'completed', attempt_id))
    cur.execute("INSERT INTO results (attempt_id, score, total_marks, taken_on) VALUES (%s,%s,%s,%s)", (attempt_id, total_score, total_marks, datetime.now()))
    mysql.connection.commit()
    cur.close()

def mark_suspicious(attempt_id, message=None, warning_no=1):
    mysql = current_app.extensions['mysql']
    cur = mysql.connection.cursor()
    cur.execute("UPDATE attempts SET status='suspicious' WHERE id=%s", (attempt_id,))
    cur.execute("INSERT INTO cheating_logs (attempt_id, warning_no, message) VALUES (%s,%s,%s)", (attempt_id, warning_no, message))
    mysql.connection.commit()
    cur.close()

def get_attempts_by_student(student_id):
    mysql = current_app.extensions['mysql']
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT a.id, a.quiz_id, q.title, a.start_time, a.end_time, a.status
        FROM attempts a
        JOIN quizzes q ON a.quiz_id = q.id
        WHERE a.student_id=%s
        ORDER BY a.start_time DESC
    """, (student_id,))
    rows = cur.fetchall()
    cur.close()
    return rows

def get_results_for_attempt(attempt_id):
    mysql = current_app.extensions['mysql']
    cur = mysql.connection.cursor()
    cur.execute("SELECT r.id, r.score, r.total_marks, r.taken_on FROM results r WHERE r.attempt_id=%s", (attempt_id,))
    r = cur.fetchone()
    cur.close()
    return r


