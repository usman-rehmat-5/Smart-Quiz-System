# routes/teacher_routes.py
from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from extensions import mysql

teacher_bp = Blueprint('teacher_bp', __name__, template_folder='../templates/teacher')

def teacher_required():
    return 'user_id' in session and session.get('role') == 'teacher'

def _table_exists(cur, table_name):
    cur.execute("""
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema = DATABASE() AND table_name = %s
        LIMIT 1
    """, (table_name,))
    return cur.fetchone() is not None

def _column_exists(cur, table_name, column_name):
    cur.execute("""
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = DATABASE()
          AND table_name = %s
          AND column_name = %s
        LIMIT 1
    """, (table_name, column_name))
    return cur.fetchone() is not None

def ensure_quiz_publish_column():
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT COUNT(*) AS cnt
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'quizzes'
          AND COLUMN_NAME = 'is_published'
    """)
    exists = cur.fetchone()
    if not exists or int(exists.get('cnt', 0)) == 0:
        cur.execute("ALTER TABLE quizzes ADD COLUMN is_published TINYINT(1) NOT NULL DEFAULT 0")
        mysql.connection.commit()
    cur.close()

def ensure_question_marks_column():
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT COUNT(*) AS cnt
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'questions'
          AND COLUMN_NAME = 'marks'
    """)
    exists = cur.fetchone()
    if not exists or int(exists.get('cnt', 0)) == 0:
        cur.execute("ALTER TABLE questions ADD COLUMN marks INT NOT NULL DEFAULT 1")
        mysql.connection.commit()
    cur.close()

def ensure_question_correct_options_column():
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT COUNT(*) AS cnt
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'questions'
          AND COLUMN_NAME = 'correct_options'
    """)
    exists = cur.fetchone()
    if not exists or int(exists.get('cnt', 0)) == 0:
        cur.execute("ALTER TABLE questions ADD COLUMN correct_options VARCHAR(20) NULL")
        mysql.connection.commit()
    cur.close()

def ensure_quiz_metadata_columns():
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT COUNT(*) AS cnt
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'quizzes'
          AND COLUMN_NAME = 'semester'
    """)
    semester_exists = cur.fetchone()
    if not semester_exists or int(semester_exists.get('cnt', 0)) == 0:
        cur.execute("ALTER TABLE quizzes ADD COLUMN semester VARCHAR(50) NULL")
        mysql.connection.commit()

    cur.execute("""
        SELECT COUNT(*) AS cnt
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'quizzes'
          AND COLUMN_NAME = 'subject'
    """)
    subject_exists = cur.fetchone()
    if not subject_exists or int(subject_exists.get('cnt', 0)) == 0:
        cur.execute("ALTER TABLE quizzes ADD COLUMN subject VARCHAR(120) NULL")
        mysql.connection.commit()
    cur.close()

def ensure_quiz_type_subjective():
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT COLUMN_TYPE AS column_type
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'quizzes'
          AND COLUMN_NAME = 'quiz_type'
        LIMIT 1
    """)
    row = cur.fetchone() or {}
    col_type = (row.get('column_type') or '').lower()
    if col_type and 'subjective' not in col_type:
        cur.execute("""
            ALTER TABLE quizzes
            MODIFY quiz_type ENUM('academic','entrance','subjective') NOT NULL
        """)
        mysql.connection.commit()
    cur.close()

def _normalize_correct_options(raw_values):
    values = []
    if raw_values is None:
        raw_values = []
    if isinstance(raw_values, str):
        raw_values = [v.strip() for v in raw_values.split(",") if v.strip()]
    for raw in raw_values:
        try:
            n = int(raw)
        except (TypeError, ValueError):
            continue
        if n in (1, 2, 3, 4) and n not in values:
            values.append(n)
    if not values:
        values = [1]
    values.sort()
    return values

@teacher_bp.route('/dashboard')
def teacher_dashboard():
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))
    cur = mysql.connection.cursor()
    cur.execute("SELECT id,title,quiz_type,created_at FROM quizzes WHERE created_by=%s ORDER BY id DESC LIMIT 6", (session['user_id'],))
    my_quizzes = cur.fetchall()
    cur.close()
    return render_template('teacher_dashboard.html', my_quizzes=my_quizzes)

@teacher_bp.route('/create-quiz', methods=['GET','POST'])
def teacher_create_quiz():
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))
    cur = mysql.connection.cursor()
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        quiz_type = request.form.get('quiz_type')
        if quiz_type not in ('academic', 'entrance', 'subjective'):
            quiz_type = 'academic'
        semester = (request.form.get('semester') or '').strip() or None
        subject = (request.form.get('subject') or '').strip() or None
        time_limit = request.form.get('time_limit') or None
        total_marks = request.form.get('total_marks') or 0
        cur.execute("SELECT department_id, section_id FROM users WHERE id=%s", (session['user_id'],))
        teacher_meta = cur.fetchone() or {}
        department_id = teacher_meta.get('department_id')
        section_id = teacher_meta.get('section_id')
        cur.execute(
            """
            INSERT INTO quizzes
            (title,description,quiz_type,time_limit,total_marks,created_by,department_id,section_id,semester,subject,created_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            (title, description, quiz_type, time_limit, total_marks, session['user_id'], department_id, section_id, semester, subject, datetime.now())
        )
        mysql.connection.commit()
        quiz_id = cur.lastrowid

        question_texts = request.form.getlist('question_text[]')
        option1_list = request.form.getlist('option1[]')
        option2_list = request.form.getlist('option2[]')
        option3_list = request.form.getlist('option3[]')
        option4_list = request.form.getlist('option4[]')
        correct_list = request.form.getlist('correct_options[]')
        marks_list = request.form.getlist('question_marks[]')

        added_count = 0
        is_subjective = quiz_type == 'subjective'
        for i, qtext_raw in enumerate(question_texts):
            qtext = (qtext_raw or '').strip()
            o1 = (option1_list[i] if i < len(option1_list) else '').strip()
            o2 = (option2_list[i] if i < len(option2_list) else '').strip()
            o3 = (option3_list[i] if i < len(option3_list) else '').strip()
            o4 = (option4_list[i] if i < len(option4_list) else '').strip()
            correct_raw = (correct_list[i] if i < len(correct_list) else '1').strip()
            marks_raw = (marks_list[i] if i < len(marks_list) else '1').strip()

            if not qtext:
                continue
            if not is_subjective and not (o1 and o2 and o3 and o4):
                continue

            if is_subjective:
                o1 = o2 = o3 = o4 = None
                correct = None
                correct_csv = None
            else:
                correct_values = _normalize_correct_options(correct_raw)
                correct = correct_values[0]
                correct_csv = ",".join(str(v) for v in correct_values)

            try:
                marks = int(marks_raw)
            except (TypeError, ValueError):
                marks = 1
            if marks < 1:
                marks = 1

            cur.execute(
                """
                INSERT INTO questions
                (quiz_id, question_text, option1, option2, option3, option4, correct_option, correct_options, marks)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (quiz_id, qtext, o1, o2, o3, o4, correct, correct_csv, marks)
            )
            added_count += 1

        if added_count:
            mysql.connection.commit()
        cur.close()
        if added_count:
            flash(f"Quiz created with {added_count} question(s). You can add more questions.", "success")
        else:
            flash("Quiz created. Now add questions to complete your quiz.", "success")
        return redirect(url_for('teacher_bp.teacher_add_question', quiz_id=quiz_id))
    cur.close()
    return render_template('teacher_create_quiz.html')

@teacher_bp.route('/manage-quizzes')
def teacher_manage_quizzes():
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))
    cur = mysql.connection.cursor()

    has_subject_col = _column_exists(cur, 'quizzes', 'subject')
    has_subject_id_col = _column_exists(cur, 'quizzes', 'subject_id') and _table_exists(cur, 'subjects')
    has_semester_col = _column_exists(cur, 'quizzes', 'semester')
    has_semester_id_col = _column_exists(cur, 'quizzes', 'semester_id') and _table_exists(cur, 'semesters')

    if has_subject_col:
        subject_select = "MAX(q.subject) AS subject_name"
        subject_join = ""
    elif has_subject_id_col:
        subject_select = "MAX(sub.name) AS subject_name"
        subject_join = "LEFT JOIN subjects sub ON q.subject_id = sub.id"
    else:
        subject_select = "NULL AS subject_name"
        subject_join = ""

    if has_semester_col:
        semester_select = "MAX(q.semester) AS semester_name"
        semester_join = ""
    elif has_semester_id_col:
        semester_select = "MAX(sem.name) AS semester_name"
        semester_join = "LEFT JOIN semesters sem ON q.semester_id = sem.id"
    else:
        semester_select = "MAX(sec.name) AS semester_name"
        semester_join = ""

    query = f"""
        SELECT
            q.id,
            q.title,
            q.quiz_type,
            q.created_at,
            q.is_published,
            COUNT(qq.id) AS question_count,
            MAX(COALESCE(d.name, ud.name)) AS department_name,
            {semester_select},
            {subject_select}
        FROM quizzes q
        LEFT JOIN questions qq ON qq.quiz_id = q.id
        LEFT JOIN departments d ON q.department_id = d.id
        LEFT JOIN users u ON q.created_by = u.id
        LEFT JOIN departments ud ON u.department_id = ud.id
        LEFT JOIN sections sec ON q.section_id = sec.id
        {semester_join}
        {subject_join}
        WHERE q.created_by=%s
        GROUP BY q.id, q.title, q.quiz_type, q.created_at, q.is_published
        ORDER BY q.id DESC
    """
    cur.execute(query, (session['user_id'],))
    quizzes = cur.fetchall()
    cur.close()
    return render_template('teacher_manage_quizzes.html', quizzes=quizzes)

@teacher_bp.route('/quiz/<int:quiz_id>/publish', methods=['POST'])
def teacher_publish_quiz(quiz_id):
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))
    cur = mysql.connection.cursor()
    cur.execute("UPDATE quizzes SET is_published=1 WHERE id=%s AND created_by=%s", (quiz_id, session['user_id']))
    mysql.connection.commit()
    cur.close()
    flash("Quiz published. Students can now see it.", "success")
    return redirect(url_for('teacher_bp.teacher_manage_quizzes'))

@teacher_bp.route('/quiz/<int:quiz_id>/unpublish', methods=['POST'])
def teacher_unpublish_quiz(quiz_id):
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))
    cur = mysql.connection.cursor()
    cur.execute("UPDATE quizzes SET is_published=0 WHERE id=%s AND created_by=%s", (quiz_id, session['user_id']))
    mysql.connection.commit()
    cur.close()
    flash("Quiz unpublished. Students can no longer see it.", "success")
    return redirect(url_for('teacher_bp.teacher_manage_quizzes'))

@teacher_bp.route('/question-bank')
def teacher_question_bank():
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT
            q.id,
            q.quiz_id,
            qq.title AS quiz_title,
            qq.quiz_type,
            q.question_text,
            q.option1,
            q.option2,
            q.option3,
            q.option4,
            q.correct_option,
            q.correct_options,
            q.marks
        FROM questions q
        JOIN quizzes qq ON q.quiz_id = qq.id
        WHERE qq.created_by = %s
        ORDER BY q.id DESC
    """, (session['user_id'],))
    questions = cur.fetchall()

    cur.execute("SELECT id, title FROM quizzes WHERE created_by=%s ORDER BY id DESC", (session['user_id'],))
    quizzes = cur.fetchall()
    cur.close()

    return render_template('manage_questions.html', questions=questions, quizzes=quizzes)

@teacher_bp.route('/question/<int:question_id>/edit', methods=['GET', 'POST'])
def teacher_edit_question(question_id):
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT q.*, qq.id AS quiz_id, qq.title AS quiz_title
        FROM questions q
        JOIN quizzes qq ON q.quiz_id = qq.id
        WHERE q.id=%s AND qq.created_by=%s
    """, (question_id, session['user_id']))
    q = cur.fetchone()
    if not q:
        cur.close()
        return "Question not found or access denied", 404

    if request.method == 'POST':
        qtext = request.form.get('question_text')
        o1 = request.form.get('option1')
        o2 = request.form.get('option2')
        o3 = request.form.get('option3')
        o4 = request.form.get('option4')
        correct_values = _normalize_correct_options(request.form.getlist('correct_option'))
        correct = correct_values[0]
        correct_csv = ",".join(str(v) for v in correct_values)
        marks_raw = request.form.get('marks')
        try:
            marks = int(marks_raw)
        except (TypeError, ValueError):
            marks = 1
        if marks < 1:
            marks = 1
        cur.execute("""
            UPDATE questions
            SET question_text=%s, option1=%s, option2=%s, option3=%s, option4=%s, correct_option=%s, correct_options=%s, marks=%s
            WHERE id=%s
        """, (qtext, o1, o2, o3, o4, correct, correct_csv, marks, question_id))
        mysql.connection.commit()
        cur.close()
        flash("Question updated", "success")
        return redirect(url_for('teacher_bp.teacher_question_bank'))

    cur.execute("SELECT id, title FROM quizzes WHERE id=%s", (q['quiz_id'],))
    quiz = cur.fetchone()
    cur.close()
    return render_template('teacher_edit_question.html', q=q, quiz=quiz)

@teacher_bp.route('/question/<int:question_id>/delete')
def teacher_delete_question(question_id):
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    cur.execute("""
        DELETE aa
        FROM attempt_answers aa
        JOIN questions q ON aa.question_id = q.id
        JOIN quizzes qq ON q.quiz_id = qq.id
        WHERE q.id=%s AND qq.created_by=%s
    """, (question_id, session['user_id']))

    cur.execute("""
        DELETE q FROM questions q
        JOIN quizzes qq ON q.quiz_id = qq.id
        WHERE q.id=%s AND qq.created_by=%s
    """, (question_id, session['user_id']))
    deleted = cur.rowcount
    mysql.connection.commit()
    cur.close()
    if deleted:
        flash("Question deleted", "success")
    else:
        flash("Question not found or access denied.", "error")
    return redirect(url_for('teacher_bp.teacher_question_bank'))

@teacher_bp.route('/question/<int:question_id>/copy', methods=['POST'])
def teacher_copy_question(question_id):
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))

    target_quiz_id = request.form.get('target_quiz_id')
    if not target_quiz_id:
        flash("Select a target quiz to copy this question.", "error")
        return redirect(url_for('teacher_bp.teacher_question_bank'))

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT q.question_text, q.option1, q.option2, q.option3, q.option4, q.correct_option, q.correct_options, q.marks
        FROM questions q
        JOIN quizzes qq ON q.quiz_id = qq.id
        WHERE q.id=%s AND qq.created_by=%s
    """, (question_id, session['user_id']))
    src = cur.fetchone()
    if not src:
        cur.close()
        flash("Question not found or access denied.", "error")
        return redirect(url_for('teacher_bp.teacher_question_bank'))

    cur.execute("SELECT id FROM quizzes WHERE id=%s AND created_by=%s", (target_quiz_id, session['user_id']))
    target = cur.fetchone()
    if not target:
        cur.close()
        flash("Target quiz not found.", "error")
        return redirect(url_for('teacher_bp.teacher_question_bank'))

    cur.execute("""
        INSERT INTO questions (quiz_id, question_text, option1, option2, option3, option4, correct_option, correct_options, marks)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, (
        int(target_quiz_id),
        src['question_text'],
        src['option1'],
        src['option2'],
        src['option3'],
        src['option4'],
        src['correct_option'],
        src.get('correct_options'),
        src.get('marks', 1)
    ))
    mysql.connection.commit()
    cur.close()
    flash("Question copied to selected quiz.", "success")
    return redirect(url_for('teacher_bp.teacher_question_bank'))

@teacher_bp.route('/quiz-results')
def teacher_quiz_results():
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT
            q.id AS quiz_id,
            q.title AS quiz_title,
            u.fullname AS student_name,
            r.score,
            COALESCE(q.total_marks, 0) AS total_marks,
            r.taken_on
        FROM results r
        JOIN attempts a ON r.attempt_id = a.id
        JOIN quizzes q ON a.quiz_id = q.id
        JOIN users u ON a.student_id = u.id
        WHERE q.created_by = %s
        ORDER BY r.taken_on DESC
    """, (session['user_id'],))
    results = cur.fetchall()
    cur.close()

    return render_template('teacher_results.html', results=results)

@teacher_bp.route('/recheck-requests')
def teacher_recheck_requests():
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    rows = []
    if _table_exists(cur, "recheck_requests"):
        cur.execute("""
            SELECT rr.id, u.fullname AS student_name, q.title AS quiz_title, rr.reason, rr.status, rr.created_at
            FROM recheck_requests rr
            JOIN users u ON rr.student_id = u.id
            JOIN attempts a ON rr.attempt_id = a.id
            JOIN quizzes q ON a.quiz_id = q.id
            WHERE q.created_by = %s
              AND rr.reason LIKE '[Target:teacher]%%'
            ORDER BY rr.id DESC
        """, (session['user_id'],))
        rows = cur.fetchall()
    elif _table_exists(cur, "rechecks"):
        cur.execute("""
            SELECT r.id, u.fullname AS student_name, q.title AS quiz_title, r.reason, r.status, r.created_at
            FROM rechecks r
            JOIN users u ON r.student_id = u.id
            JOIN quizzes q ON r.quiz_id = q.id
            WHERE q.created_by = %s
              AND r.reason LIKE '[Target:teacher]%%'
            ORDER BY r.id DESC
        """, (session['user_id'],))
        rows = cur.fetchall()

    for r in rows:
        r["reason"] = (r.get("reason") or "").replace("[Target:teacher] ", "").replace("[Target:admin] ", "")
    cur.close()
    return render_template("teacher_recheck_requests.html", requests=rows)

@teacher_bp.route('/recheck/<int:req_id>/approve')
def teacher_approve_recheck(req_id):
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    done = False
    if _table_exists(cur, "recheck_requests"):
        cur.execute("""
            UPDATE recheck_requests rr
            JOIN attempts a ON rr.attempt_id = a.id
            JOIN quizzes q ON a.quiz_id = q.id
            SET rr.status='accepted'
            WHERE rr.id=%s AND q.created_by=%s
        """, (req_id, session['user_id']))
        done = cur.rowcount > 0
    elif _table_exists(cur, "rechecks"):
        cur.execute("""
            UPDATE rechecks r
            JOIN quizzes q ON r.quiz_id = q.id
            SET r.status='approved'
            WHERE r.id=%s AND q.created_by=%s
        """, (req_id, session['user_id']))
        done = cur.rowcount > 0
    mysql.connection.commit()
    cur.close()

    if done:
        flash("Recheck request approved.", "success")
    else:
        flash("Request not found or access denied.", "error")
    return redirect(url_for('teacher_bp.teacher_recheck_requests'))

@teacher_bp.route('/recheck/<int:req_id>/reject')
def teacher_reject_recheck(req_id):
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    done = False
    if _table_exists(cur, "recheck_requests"):
        cur.execute("""
            UPDATE recheck_requests rr
            JOIN attempts a ON rr.attempt_id = a.id
            JOIN quizzes q ON a.quiz_id = q.id
            SET rr.status='rejected'
            WHERE rr.id=%s AND q.created_by=%s
        """, (req_id, session['user_id']))
        done = cur.rowcount > 0
    elif _table_exists(cur, "rechecks"):
        cur.execute("""
            UPDATE rechecks r
            JOIN quizzes q ON r.quiz_id = q.id
            SET r.status='rejected'
            WHERE r.id=%s AND q.created_by=%s
        """, (req_id, session['user_id']))
        done = cur.rowcount > 0
    mysql.connection.commit()
    cur.close()

    if done:
        flash("Recheck request rejected.", "success")
    else:
        flash("Request not found or access denied.", "error")
    return redirect(url_for('teacher_bp.teacher_recheck_requests'))

@teacher_bp.route('/quiz/<int:quiz_id>/edit', methods=['GET','POST'])
def teacher_edit_quiz(quiz_id):
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))
    cur = mysql.connection.cursor()
    cur.execute("SELECT * FROM quizzes WHERE id=%s AND created_by=%s", (quiz_id, session['user_id']))
    quiz = cur.fetchone()
    if not quiz:
        cur.close()
        return "Not found or permission denied", 404
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        quiz_type = request.form.get('quiz_type')
        if quiz_type not in ('academic', 'entrance', 'subjective'):
            quiz_type = 'academic'
        semester = (request.form.get('semester') or '').strip() or None
        subject = (request.form.get('subject') or '').strip() or None
        time_limit = request.form.get('time_limit') or None
        total_marks = request.form.get('total_marks') or 0
        cur.execute(
            "UPDATE quizzes SET title=%s, description=%s, quiz_type=%s, semester=%s, subject=%s, time_limit=%s, total_marks=%s WHERE id=%s",
            (title, description, quiz_type, semester, subject, time_limit, total_marks, quiz_id)
        )
        mysql.connection.commit()
        cur.close()
        flash("Quiz updated","success")
        return redirect(url_for('teacher_bp.teacher_manage_quizzes'))
    cur.close()
    return render_template('teacher_edit_quiz.html', quiz=quiz)

@teacher_bp.route('/quiz/<int:quiz_id>/add-question', methods=['GET','POST'])
def teacher_add_question(quiz_id):
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))
    cur = mysql.connection.cursor()
    cur.execute("SELECT id, title, quiz_type FROM quizzes WHERE id=%s AND created_by=%s", (quiz_id, session['user_id']))
    quiz = cur.fetchone()
    if not quiz:
        cur.close()
        return "Access denied", 403
    is_subjective = (quiz.get('quiz_type') or '').lower() == 'subjective'
    if request.method == 'POST':
        qtext = (request.form.get('question_text') or '').strip()
        o1 = (request.form.get('option1') or '').strip()
        o2 = (request.form.get('option2') or '').strip()
        o3 = (request.form.get('option3') or '').strip()
        o4 = (request.form.get('option4') or '').strip()
        marks_raw = request.form.get('marks')
        try:
            marks = int(marks_raw)
        except (TypeError, ValueError):
            marks = 1
        if marks < 1:
            marks = 1

        if not qtext:
            cur.close()
            flash("Question text is required.", "error")
            return redirect(url_for('teacher_bp.teacher_add_question', quiz_id=quiz_id))

        if is_subjective:
            o1 = o2 = o3 = o4 = None
            correct = None
            correct_csv = None
        else:
            if not (o1 and o2 and o3 and o4):
                cur.close()
                flash("All four options are required for objective quizzes.", "error")
                return redirect(url_for('teacher_bp.teacher_add_question', quiz_id=quiz_id))
            correct_values = _normalize_correct_options(request.form.getlist('correct_option'))
            correct = correct_values[0]
            correct_csv = ",".join(str(v) for v in correct_values)

        cur.execute("INSERT INTO questions (quiz_id,question_text,option1,option2,option3,option4,correct_option,correct_options,marks) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (quiz_id,qtext,o1,o2,o3,o4,correct,correct_csv,marks))
        mysql.connection.commit()
        cur.close()
        flash("Question added","success")
        return redirect(url_for('teacher_bp.teacher_add_question', quiz_id=quiz_id))
    cur.execute("""
        SELECT id, question_text, correct_option, correct_options, marks
        FROM questions
        WHERE quiz_id=%s
        ORDER BY id DESC
        LIMIT 20
    """, (quiz_id,))
    existing_questions = cur.fetchall()
    cur.close()
    return render_template('teacher_add_question.html', quiz=quiz, existing_questions=existing_questions)

@teacher_bp.route('/quiz/<int:quiz_id>/attempts')
def teacher_quiz_attempts(quiz_id):
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))
    cur = mysql.connection.cursor()
    cur.execute("SELECT created_by FROM quizzes WHERE id=%s", (quiz_id,))
    owner = cur.fetchone()
    if not owner or owner['created_by'] != session['user_id']:
        cur.close()
        return "Not allowed", 403
    cur.execute("""
        SELECT a.id as attempt_id, u.fullname as student_name, r.score, a.start_time, a.status
        FROM attempts a
        JOIN users u ON a.student_id = u.id
        LEFT JOIN results r ON r.attempt_id = a.id
        WHERE a.quiz_id = %s
        ORDER BY a.start_time DESC
    """, (quiz_id,))
    attempts = cur.fetchall()
    cur.close()
    return render_template('teacher_quiz_attempts.html', attempts=attempts, quiz_id=quiz_id)

@teacher_bp.route('/attempt/<int:attempt_id>/evaluate', methods=['GET', 'POST'])
def teacher_evaluate_attempt(attempt_id):
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT a.id AS attempt_id, a.quiz_id, u.fullname AS student_name, q.title AS quiz_title, q.total_marks, q.quiz_type
        FROM attempts a
        JOIN users u ON a.student_id = u.id
        JOIN quizzes q ON a.quiz_id = q.id
        WHERE a.id=%s AND q.created_by=%s
    """, (attempt_id, session['user_id']))
    meta = cur.fetchone()
    if not meta:
        cur.close()
        return "Attempt not found or access denied", 404

    cur.execute("""
        SELECT aa.question_id, aa.selected_option, aa.is_correct, qs.question_text,
               aa.selected_options, aa.subjective_answer, qs.option1, qs.option2, qs.option3, qs.option4, qs.correct_option, qs.correct_options, qs.marks
        FROM attempt_answers aa
        JOIN questions qs ON aa.question_id = qs.id
        WHERE aa.attempt_id=%s
        ORDER BY aa.question_id
    """, (attempt_id,))
    answers = cur.fetchall()

    cur.execute("SELECT score FROM results WHERE attempt_id=%s", (attempt_id,))
    existing_result = cur.fetchone()

    if request.method == 'POST':
        score_raw = request.form.get('score')
        try:
            score = int(score_raw)
        except (TypeError, ValueError):
            score = 0

        max_marks = int(meta.get('total_marks') or len(answers))
        if score < 0:
            score = 0
        if score > max_marks:
            score = max_marks

        if existing_result:
            cur.execute("UPDATE results SET score=%s, taken_on=%s WHERE attempt_id=%s", (score, datetime.now(), attempt_id))
            flash("Result updated and published.", "success")
        else:
            cur.execute("INSERT INTO results (attempt_id, score, taken_on) VALUES (%s,%s,%s)", (attempt_id, score, datetime.now()))
            flash("Result published for student.", "success")
        mysql.connection.commit()
        quiz_id = meta['quiz_id']
        cur.close()
        return redirect(url_for('teacher_bp.teacher_quiz_attempts', quiz_id=quiz_id))

    cur.close()
    return render_template('teacher_evaluate_attempt.html', meta=meta, answers=answers, existing_result=existing_result)

@teacher_bp.route('/profile')
def teacher_profile():
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))
    cur = mysql.connection.cursor()
    cur.execute("SELECT id,fullname,email,department_id,section_id FROM users WHERE id=%s", (session['user_id'],))
    user = cur.fetchone()
    cur.close()
    return render_template('teacher_profile.html', user=user)

@teacher_bp.route('/contact-admin', methods=['GET', 'POST'])
def teacher_contact_admin():
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))

    if request.method == 'POST':
        topic = (request.form.get('topic') or 'general').strip()
        message = (request.form.get('message') or '').strip()
        if not message:
            flash("Message is required.", "error")
            return redirect(url_for('teacher_bp.teacher_contact_admin'))

        payload = f"[Teacher Contact:{topic}] {message}"
        cur = mysql.connection.cursor()
        cur.execute(
            "INSERT INTO feedback (user_id, message, created_at) VALUES (%s,%s,%s)",
            (session['user_id'], payload, datetime.now())
        )
        mysql.connection.commit()
        cur.close()
        flash("Message sent to admin.", "success")
        return redirect(url_for('teacher_bp.teacher_contact_admin'))

    return render_template('teacher_contact_admin.html')

@teacher_bp.route('/profile/edit', methods=['GET','POST'])
def teacher_edit_profile():
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))
    cur = mysql.connection.cursor()
    if request.method == 'POST':
        fullname = request.form.get('fullname')
        email = request.form.get('email')
        cur.execute("UPDATE users SET fullname=%s, email=%s WHERE id=%s", (fullname,email,session['user_id']))
        mysql.connection.commit()
        cur.close()
        flash("Profile updated","success")
        return redirect(url_for('teacher_bp.teacher_profile'))
    cur.execute("SELECT id,fullname,email FROM users WHERE id=%s", (session['user_id'],))
    user = cur.fetchone()
    cur.close()
    return render_template('teacher_edit_profile.html', user=user)

@teacher_bp.route('/change-password', methods=['GET','POST'])
def teacher_change_password():
    if not teacher_required():
        return redirect(url_for('auth_bp.login'))
    cur = mysql.connection.cursor()
    if request.method == 'POST':
        current = request.form.get('current_password')
        new = request.form.get('new_password')
        confirm = request.form.get('confirm_password')
        cur.execute("SELECT password FROM users WHERE id=%s", (session['user_id'],))
        u = cur.fetchone()
        if not u or not check_password_hash(u['password'], current):
            flash("Current password incorrect","error")
            cur.close()
            return redirect(url_for('teacher_bp.teacher_change_password'))
        if new != confirm:
            flash("Passwords do not match","error")
            cur.close()
            return redirect(url_for('teacher_bp.teacher_change_password'))
        hashed = generate_password_hash(new)
        cur.execute("UPDATE users SET password=%s WHERE id=%s", (hashed, session['user_id']))
        mysql.connection.commit()
        cur.close()
        flash("Password updated","success")
        return redirect(url_for('teacher_bp.teacher_profile'))
    cur.close()
    return render_template('teacher_change_password.html')
