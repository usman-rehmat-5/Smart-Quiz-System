# routes/student_routes.py

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from extensions import mysql

student_bp = Blueprint('student_bp', __name__, template_folder='../templates/student', url_prefix='/student')

def login_required():
    return 'user_id' in session

def _table_exists(cur, table_name):
    cur.execute("""
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema = DATABASE() AND table_name = %s
        LIMIT 1
    """, (table_name,))
    return cur.fetchone() is not None

def _parse_option_set(single_value, multi_value):
    values = []
    raw_items = []
    if multi_value:
        if isinstance(multi_value, str):
            raw_items.extend([x.strip() for x in multi_value.split(",") if x.strip()])
        else:
            for item in multi_value:
                raw_items.extend([x.strip() for x in str(item).split(",") if x.strip()])
    if single_value is not None:
        raw_items.append(str(single_value).strip())
    for raw in raw_items:
        try:
            n = int(raw)
        except (TypeError, ValueError):
            continue
        if n in (1, 2, 3, 4) and n not in values:
            values.append(n)
    values.sort()
    return set(values)

# -----------------------
# Student Dashboard
# -----------------------
@student_bp.route('/dashboard', endpoint='student_dashboard')
def dashboard():
    if not login_required() or session.get('role') != 'student':
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT q.id, q.title, q.quiz_type, q.time_limit
        FROM quizzes q
        WHERE q.is_published=1
          AND NOT EXISTS (
              SELECT 1
              FROM attempts a
              WHERE a.quiz_id = q.id AND a.student_id = %s
          )
        ORDER BY q.id DESC
        LIMIT 6
    """, (session['user_id'],))
    recent_quizzes = cur.fetchall()
    cur.execute("SELECT COUNT(*) AS cnt FROM quizzes WHERE is_published=1")
    total_quizzes_row = cur.fetchone()
    total_quizzes = int(total_quizzes_row['cnt']) if total_quizzes_row else 0

    cur.execute("SELECT COUNT(DISTINCT quiz_id) AS cnt FROM attempts WHERE student_id=%s", (session['user_id'],))
    completed_row = cur.fetchone()
    completed = int(completed_row['cnt']) if completed_row else 0
    pending = max(total_quizzes - completed, 0)
    cur.close()
    return render_template(
        'student_dashboard.html',
        recent_quizzes=recent_quizzes,
        total_quizzes=total_quizzes,
        completed=completed,
        pending=pending
    )

# -----------------------
# List quizzes (available)
# -----------------------
@student_bp.route('/quizzes', endpoint='quizzes')
def quizzes():
    if not login_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT q.id, q.title, q.description, q.total_marks, q.quiz_type, q.time_limit
        FROM quizzes q
        WHERE q.is_published=1
          AND NOT EXISTS (
              SELECT 1
              FROM attempts a
              WHERE a.quiz_id = q.id AND a.student_id = %s
          )
        ORDER BY q.id DESC
    """, (session['user_id'],))
    rows = cur.fetchall()
    cur.close()
    return render_template('student_quizzes.html', quizzes=rows)

# -----------------------
# Start quiz instruction page
# -----------------------
@student_bp.route('/quiz/<int:quiz_id>/start', endpoint='start_quiz')
def start_quiz(quiz_id):
    if not login_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    cur.execute("SELECT id, title, description, time_limit, total_marks FROM quizzes WHERE id=%s AND is_published=1", (quiz_id,))
    quiz = cur.fetchone()
    if not quiz:
        cur.close()
        flash("Quiz not found.", "error")
        return redirect(url_for('student_bp.quizzes'))

    cur.execute("SELECT id FROM attempts WHERE quiz_id=%s AND student_id=%s LIMIT 1", (quiz_id, session['user_id']))
    already_attempted = cur.fetchone()
    if already_attempted:
        cur.close()
        flash("You can attempt this quiz only once.", "error")
        return redirect(url_for('student_bp.quizzes'))

    cur.execute("SELECT COUNT(*) AS cnt FROM questions WHERE quiz_id=%s", (quiz_id,))
    cnt = cur.fetchone()
    question_count = cnt['cnt'] if cnt else 0
    cur.close()
    return render_template('quiz_start.html', quiz=quiz, question_count=question_count)

# -----------------------
# Take quiz: serve questions and create attempt
# -----------------------
@student_bp.route('/quiz/<int:quiz_id>/take', endpoint='take_quiz')
def take_quiz(quiz_id):
    if not login_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    cur.execute("SELECT id, title, time_limit, quiz_type FROM quizzes WHERE id=%s AND is_published=1", (quiz_id,))
    quiz = cur.fetchone()
    if not quiz:
        cur.close()
        flash("Quiz not found.", "error")
        return redirect(url_for('student_bp.quizzes'))

    cur.execute("SELECT id FROM attempts WHERE quiz_id=%s AND student_id=%s LIMIT 1", (quiz_id, session['user_id']))
    already_attempted = cur.fetchone()
    if already_attempted:
        cur.close()
        flash("You can attempt this quiz only once.", "error")
        return redirect(url_for('student_bp.quizzes'))

    cur.execute("SELECT id, question_text, option1, option2, option3, option4 FROM questions WHERE quiz_id=%s", (quiz_id,))
    questions = cur.fetchall()

    # create attempt
    cur.execute("INSERT INTO attempts (student_id, quiz_id, start_time, status) VALUES (%s, %s, %s, %s)",
                (session['user_id'], quiz_id, datetime.now(), 'in-progress'))
    mysql.connection.commit()
    attempt_id = cur.lastrowid
    cur.close()

    # store in session for submit
    session['current_attempt_id'] = attempt_id
    session['current_quiz_id'] = quiz_id

    return render_template('attempt_quiz.html', quiz=quiz, questions=questions, attempt_id=attempt_id)

# -----------------------
# Submit quiz POST (save answers, calculate score)
# -----------------------
@student_bp.route('/quiz/<int:quiz_id>/submit', methods=['POST'], endpoint='submit_quiz')
def submit_quiz(quiz_id):
    if not login_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()

    cur.execute("SELECT id, quiz_type FROM quizzes WHERE id=%s AND is_published=1", (quiz_id,))
    quiz_exists = cur.fetchone()
    if not quiz_exists:
        cur.close()
        flash("Quiz not found.", "error")
        return redirect(url_for('student_bp.quizzes'))
    is_subjective = (quiz_exists.get('quiz_type') or '').lower() == 'subjective'

    # fetch correct answers
    cur.execute("SELECT id, correct_option, correct_options, marks FROM questions WHERE quiz_id=%s", (quiz_id,))
    correct_rows = cur.fetchall()
    if not correct_rows:
        cur.close()
        flash("This quiz has no questions.", "error")
        return redirect(url_for('student_bp.quizzes'))

    correct_map = {str(r['id']): r for r in correct_rows}

    # compute score
    total_marks = 0
    score = 0
    for qid_str, info in correct_map.items():
        q_marks = int(info.get('marks') or 1)
        total_marks += q_marks
        selected_list = request.form.getlist(f"q{qid_str}[]")
        if not selected_list:
            single_ans = request.form.get(f"q{qid_str}") or request.form.get(qid_str)
            if single_ans is not None:
                selected_list = [single_ans]

        if is_subjective:
            continue

        selected_set = _parse_option_set(None, selected_list)
        correct_set = _parse_option_set(info.get('correct_option'), info.get('correct_options'))
        if selected_set and selected_set == correct_set:
            score += q_marks

    # attempt id from session/form must belong to this student and quiz
    attempt_id = request.form.get('attempt_id') or session.get('current_attempt_id')
    try:
        attempt_id = int(attempt_id) if attempt_id else None
    except (TypeError, ValueError):
        attempt_id = None
    if not attempt_id:
        cur.close()
        flash("Invalid or expired quiz attempt.", "error")
        return redirect(url_for('student_bp.quizzes'))

    cur.execute("""
        SELECT a.id, a.start_time, q.time_limit
        FROM attempts a
        JOIN quizzes q ON a.quiz_id = q.id
        WHERE a.id=%s AND a.student_id=%s AND a.quiz_id=%s
        LIMIT 1
    """, (attempt_id, session['user_id'], quiz_id))
    valid_attempt = cur.fetchone()
    if not valid_attempt:
        cur.close()
        flash("Invalid or expired quiz attempt.", "error")
        return redirect(url_for('student_bp.quizzes'))

    # Server-side time enforcement
    if valid_attempt.get('start_time') and valid_attempt.get('time_limit'):
        elapsed = (datetime.now() - valid_attempt['start_time']).total_seconds()
        max_seconds = int(valid_attempt['time_limit']) * 60
        if elapsed > max_seconds + 30:
            cur.close()
            flash("Time limit exceeded. Quiz auto-submitted.", "error")
            return redirect(url_for('student_bp.quizzes'))

    # if already graded, just show submission confirmation
    cur.execute("SELECT score FROM results WHERE attempt_id=%s", (attempt_id,))
    existing_result = cur.fetchone()
    if existing_result:
        cur.close()
        session.pop('current_quiz_id', None)
        session.pop('current_attempt_id', None)
        flash("Your quiz has already been submitted.", "success")
        return render_template('submit_quiz.html')

    # prevent duplicate answer rows on repeated submits before grading
    cur.execute("SELECT COUNT(*) AS cnt FROM attempt_answers WHERE attempt_id=%s", (attempt_id,))
    ans_meta = cur.fetchone()
    has_saved_answers = ans_meta and int(ans_meta.get('cnt', 0)) > 0

    if not has_saved_answers:
        # store answers in attempt_answers table
        for qid_str in correct_map.keys():
            if is_subjective:
                text_answer = (request.form.get(f"q{qid_str}_text") or "").strip()
                cur.execute("""
                    INSERT INTO attempt_answers (attempt_id, question_id, selected_option, selected_options, subjective_answer, is_correct, answered_at)
                    VALUES (%s,%s,%s,%s,%s,%s,%s)
                """, (attempt_id, int(qid_str), None, None, (text_answer or None), 0, datetime.now()))
            else:
                selected_list = request.form.getlist(f"q{qid_str}[]")
                if not selected_list:
                    sel = request.form.get(f"q{qid_str}") or request.form.get(qid_str)
                    selected_list = [sel] if sel else []

                selected_set = _parse_option_set(None, selected_list)
                correct_set = _parse_option_set(correct_map[qid_str].get('correct_option'), correct_map[qid_str].get('correct_options'))
                selected_sorted = sorted(selected_set)
                selected_first = selected_sorted[0] if selected_sorted else None
                selected_csv = ",".join(str(v) for v in selected_sorted) if selected_sorted else None
                is_corr = 1 if (selected_set and selected_set == correct_set) else 0
                cur.execute("""
                    INSERT INTO attempt_answers (attempt_id, question_id, selected_option, selected_options, subjective_answer, is_correct, answered_at)
                    VALUES (%s,%s,%s,%s,%s,%s,%s)
                """, (attempt_id, int(qid_str), selected_first, selected_csv, None, is_corr, datetime.now()))

    # update attempt as submitted; result will be published by teacher later
    cur.execute("UPDATE attempts SET end_time=%s, status=%s WHERE id=%s", (datetime.now(), 'completed', attempt_id))
    mysql.connection.commit()
    cur.close()

    # clear session keys for attempt
    session.pop('current_quiz_id', None)
    session.pop('current_attempt_id', None)

    return render_template('submit_quiz.html')

# -----------------------
# Student results listing
# -----------------------
@student_bp.route('/results', endpoint='results')
def results():
    if not login_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT r.id, q.title, r.score, q.total_marks, r.taken_on
        FROM results r
        JOIN attempts a ON r.attempt_id = a.id
        JOIN quizzes q ON a.quiz_id = q.id
        WHERE a.student_id=%s
        ORDER BY r.taken_on DESC
    """, (session['user_id'],))
    rows = cur.fetchall()
    cur.close()
    return render_template('student_results.html', results=rows)

# -----------------------
# Student profile
# -----------------------
@student_bp.route('/profile', endpoint='student_profile')
def student_profile():
    if not login_required():
        return redirect(url_for('auth_bp.login'))
    
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT u.id, u.fullname, u.email, u.role, d.name AS department, s.name AS section
        FROM users u
        LEFT JOIN departments d ON u.department_id = d.id
        LEFT JOIN sections s ON u.section_id = s.id
        WHERE u.id=%s
    """, (session['user_id'],))
    user = cur.fetchone()
    cur.close()

    return render_template('student_profile.html', user=user)


# -----------------------
# Student Edit Profile
# -----------------------
@student_bp.route('/edit-profile', methods=['GET', 'POST'], endpoint='student_edit_profile')
def edit_profile():
    if not login_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()

    if request.method == 'POST':
        fullname = request.form.get('fullname')
        email = request.form.get('email')
        cur.execute("UPDATE users SET fullname=%s, email=%s WHERE id=%s", (fullname, email, session['user_id']))
        mysql.connection.commit()
        cur.close()
        flash("Profile updated successfully!", "success")
        return redirect(url_for('student_bp.student_profile'))

    cur.execute("SELECT fullname, email FROM users WHERE id=%s", (session['user_id'],))
    user = cur.fetchone()
    cur.close()
    return render_template("student_edit_profile.html", user=user)


# -----------------------
# Feedback endpoint
# -----------------------
@student_bp.route('/feedback', methods=['GET', 'POST'], endpoint='student_feedback')
def feedback():
    if not login_required():
        return redirect(url_for('auth_bp.login'))
    
    if request.method == 'POST':
        category = (request.form.get('category') or 'general').strip()
        message = request.form.get('message', '').strip()
        if message:
            cur = mysql.connection.cursor()
            msg = f"[Student Feedback:{category}] {message}"
            cur.execute("INSERT INTO feedback (user_id, message, created_at) VALUES (%s,%s,%s)", 
                        (session['user_id'], msg, datetime.now()))
            mysql.connection.commit()
            cur.close()
            flash("Feedback submitted.", "success")
        return redirect(url_for('student_bp.student_feedback'))

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT a.id, q.title AS quiz_title, COALESCE(r.score, 0) AS score
        FROM attempts a
        JOIN quizzes q ON q.id = a.quiz_id
        LEFT JOIN results r ON r.attempt_id = a.id
        WHERE a.student_id=%s
        ORDER BY a.id DESC
    """, (session['user_id'],))
    attempts = cur.fetchall()

    cur.execute("""
        SELECT message, created_at
        FROM feedback
        WHERE user_id=%s
        ORDER BY id DESC
        LIMIT 20
    """, (session['user_id'],))
    feedback_rows = cur.fetchall()

    recheck_rows = []
    if _table_exists(cur, "recheck_requests"):
        cur.execute("""
            SELECT rr.reason AS message, rr.status, rr.created_at
            FROM recheck_requests rr
            WHERE rr.student_id=%s
            ORDER BY rr.id DESC
            LIMIT 20
        """, (session['user_id'],))
        recheck_rows = cur.fetchall()
    elif _table_exists(cur, "rechecks"):
        cur.execute("""
            SELECT r.reason AS message, r.status, r.created_at
            FROM rechecks r
            WHERE r.student_id=%s
            ORDER BY r.id DESC
            LIMIT 20
        """, (session['user_id'],))
        recheck_rows = cur.fetchall()
    cur.close()

    records = []
    for f in feedback_rows:
        records.append({
            "type": "feedback",
            "message": f["message"],
            "status": None,
            "created_at": f["created_at"]
        })
    for rr in recheck_rows:
        msg = rr["message"] or ""
        msg = msg.replace("[Target:teacher] ", "").replace("[Target:admin] ", "")
        records.append({
            "type": "recheck",
            "message": msg,
            "status": rr["status"],
            "created_at": rr["created_at"]
        })
    records.sort(key=lambda x: x["created_at"], reverse=True)
    return render_template('student_feedback.html', attempts=attempts, records=records)

@student_bp.route('/recheck', methods=['POST'], endpoint='student_recheck')
def student_recheck():
    if not login_required():
        return redirect(url_for('auth_bp.login'))

    attempt_id = request.form.get('attempt_id')
    reason = (request.form.get('reason') or '').strip()
    recheck_target = (request.form.get('recheck_target') or 'admin').strip().lower()
    if recheck_target not in ("teacher", "admin"):
        recheck_target = "admin"
    if not attempt_id or not reason:
        flash("Attempt and reason are required.", "error")
        return redirect(url_for('student_bp.student_feedback'))

    cur = mysql.connection.cursor()
    cur.execute("SELECT id, quiz_id FROM attempts WHERE id=%s AND student_id=%s", (attempt_id, session['user_id']))
    attempt = cur.fetchone()
    if not attempt:
        cur.close()
        flash("Attempt not found.", "error")
        return redirect(url_for('student_bp.student_feedback'))

    tagged_reason = f"[Target:{recheck_target}] {reason}"
    if _table_exists(cur, "recheck_requests"):
        cur.execute("""
            INSERT INTO recheck_requests (student_id, attempt_id, reason, status, created_at)
            VALUES (%s,%s,%s,'pending',%s)
        """, (session['user_id'], attempt_id, tagged_reason, datetime.now()))
    elif _table_exists(cur, "rechecks"):
        cur.execute("""
            INSERT INTO rechecks (student_id, quiz_id, reason, status, created_at)
            VALUES (%s,%s,%s,'pending',%s)
        """, (session['user_id'], attempt['quiz_id'], tagged_reason, datetime.now()))
    else:
        cur.close()
        flash("Recheck feature is not available right now.", "error")
        return redirect(url_for('student_bp.student_feedback'))

    mysql.connection.commit()
    cur.close()
    flash(f"Recheck request sent to {recheck_target}.", "success")
    return redirect(url_for('student_bp.student_feedback'))


# -----------------------
# Extra: Quick API to mark suspicious or log cheating
# -----------------------
@student_bp.route('/attempt/<int:attempt_id>/mark-suspicious', methods=['POST'], endpoint='mark_suspicious')
def mark_suspicious(attempt_id):
    if session.get('role') not in ('teacher','admin'):
        return jsonify({"error":"not allowed"}), 403

    cur = mysql.connection.cursor()
    cur.execute("UPDATE attempts SET status=%s WHERE id=%s", ('suspicious', attempt_id))
    mysql.connection.commit()
    cur.close()
    return jsonify({"ok":True})

# -----------------------
# Student attempt details
# -----------------------
@student_bp.route('/attempts', endpoint='attempt_list')
def attempt_list():
    if not login_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT a.id, q.title AS quiz_title, q.total_marks, a.start_time, a.end_time, a.status, r.score
        FROM attempts a
        JOIN quizzes q ON a.quiz_id = q.id
        LEFT JOIN results r ON r.attempt_id = a.id
        WHERE a.student_id=%s
        ORDER BY a.start_time DESC
    """, (session['user_id'],))
    rows = cur.fetchall()
    cur.close()
    return render_template('student_attempts.html', attempts=rows)

@student_bp.route('/attempt/<int:attempt_id>/result', endpoint='view_result')
def view_result(attempt_id):
    if not login_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT r.score, q.total_marks
        FROM attempts a
        JOIN quizzes q ON a.quiz_id = q.id
        LEFT JOIN results r ON r.attempt_id = a.id
        WHERE a.id=%s AND a.student_id=%s
    """, (attempt_id, session['user_id']))
    row = cur.fetchone()
    cur.close()

    if not row:
        flash("Attempt not found.", "error")
        return redirect(url_for('student_bp.attempt_list'))

    score = row.get('score')
    total = row.get('total_marks') or 0
    if score is None:
        flash("Result is not available for this attempt yet.", "error")
        return redirect(url_for('student_bp.attempt_list'))

    return render_template('quiz_result.html', score=score, total=total)

# -----------------------
# Student Change Password
# -----------------------
@student_bp.route('/change-password', methods=['GET', 'POST'], endpoint='student_change_password')
def change_password():
    if not login_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()

    if request.method == 'POST':
        old_pass = request.form.get('old_password')
        new_pass = request.form.get('new_password')
        confirm_pass = request.form.get('confirm_password')

        cur.execute("SELECT password FROM users WHERE id=%s", (session['user_id'],))
        user = cur.fetchone()

        if not user or not check_password_hash(user['password'], old_pass):
            flash("Old password is incorrect!", "error")
            cur.close()
            return redirect(url_for('student_bp.student_change_password'))

        if new_pass != confirm_pass:
            flash("New passwords do not match!", "error")
            cur.close()
            return redirect(url_for('student_bp.student_change_password'))

        hashed = generate_password_hash(new_pass)
        cur.execute("UPDATE users SET password=%s WHERE id=%s", (hashed, session['user_id']))
        mysql.connection.commit()
        cur.close()

        flash("Password updated successfully!", "success")
        return redirect(url_for('student_bp.student_profile'))

    cur.close()
    return render_template("student_change_password.html")
