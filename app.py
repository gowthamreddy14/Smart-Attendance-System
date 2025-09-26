from flask import Flask, render_template, request, redirect, url_for
import sqlite3
from modules import face_recognition_module as frm
import pandas as pd
from datetime import datetime

app = Flask(__name__)
DB = 'database.db'

# -------------------- DATABASE INIT --------------------
def init_db():
    with sqlite3.connect(DB) as conn:
        c = conn.cursor()
        c.execute('''
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY,
                name TEXT,
                class TEXT
            )
        ''')
        c.execute('''
            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER,
                date TEXT,
                time TEXT
            )
        ''')
        c.execute('''
            CREATE TABLE IF NOT EXISTS admins (
                username TEXT PRIMARY KEY,
                password TEXT
            )
        ''')

        # default admin
        c.execute("SELECT COUNT(*) FROM admins")
        if c.fetchone()[0] == 0:
            c.execute("INSERT INTO admins (username, password) VALUES (?, ?)", ('admin', '14201'))

init_db()

# -------------------- AUTH --------------------
@app.route('/')
def home():
    return render_template('login.html')

@app.route('/student_login', methods=['POST'])
def student_login():
    return render_template('student_dashboard.html')

@app.route('/admin_login', methods=['POST'])
def admin_login():
    username = request.form['username']
    password = request.form['password']

    with sqlite3.connect(DB) as conn:
        c = conn.cursor()
        c.execute("SELECT * FROM admins WHERE username = ? AND password = ?", (username, password))
        result = c.fetchone()

    if result:
        return render_template('admin_dashboard.html')
    else:
        return "❌ Invalid admin username or password!"

# -------------------- STUDENT MGMT --------------------
@app.route('/register_student', methods=['GET', 'POST'])
def register_student():
    if request.method == 'POST':
        student_id = int(request.form['id'])  # numeric ID
        name = request.form['name']
        class_name = request.form['class']

        with sqlite3.connect(DB) as conn:
            c = conn.cursor()
            c.execute("INSERT INTO students (id, name, class) VALUES (?, ?, ?)",
                      (student_id, name, class_name))

        frm.capture_and_save_face(student_id)
        return redirect(url_for('admin_dashboard'))
    return render_template('register_student.html')

@app.route('/remove_student', methods=['GET', 'POST'])
def remove_student():
    with sqlite3.connect(DB) as conn:
        c = conn.cursor()
        if request.method == 'POST':
            student_id = int(request.form['id'])
            c.execute("DELETE FROM students WHERE id = ?", (student_id,))
        c.execute("SELECT * FROM students")
        students = c.fetchall()
    return render_template('remove_student.html', students=students)

# -------------------- DASHBOARD --------------------
@app.route('/admin_dashboard')
def admin_dashboard():
    return render_template('admin_dashboard.html')

# -------------------- ATTENDANCE --------------------
@app.route('/mark_attendance')
def mark_attendance():
    student_id = frm.recognize_face_and_get_id()
    if student_id:
        now = datetime.now()
        date_value = now.strftime('%Y-%m-%d')
        time_value = now.strftime('%H:%M:%S')

        with sqlite3.connect(DB) as conn:
            c = conn.cursor()
            c.execute("INSERT INTO attendance (student_id, date, time) VALUES (?, ?, ?)",
                      (int(student_id), date_value, time_value))
            c.execute("SELECT name FROM students WHERE id = ?", (student_id,))
            name = c.fetchone()[0]

        return render_template('attendance_success.html',
                               name=name, date=date_value, time=time_value)
    else:
        return "Face not recognized! Try again."

# -------------------- DAILY REPORT --------------------
@app.route('/attendance_report', methods=['GET'])
def attendance_report():
    selected_class = request.args.get("class")

    with sqlite3.connect(DB) as conn:
        df = pd.read_sql_query("""
            SELECT a.student_id, s.name, s.class, a.date, a.time
            FROM attendance a
            JOIN students s ON a.student_id = s.id
        """, conn)

    if df.empty:
        return render_template(
            'attendance_report.html',
            reports=None, classes=[], selected_class=None
        )

    # classes list
    classes = sorted(df['class'].unique())

    # filter
    if selected_class:
        df = df[df['class'] == selected_class]

    # group by class+date → student names
    grouped = (
        df.groupby(['class', 'date'])['name']
          .apply(lambda x: ", ".join(sorted(x.unique())))
          .reset_index(name='students_present')
    )

    reports = grouped.to_dict(orient='records')

    return render_template(
        'attendance_report.html',
        reports=reports,
        classes=classes,
        selected_class=selected_class
    )

# -------------------- MONTHLY REPORT --------------------
@app.route('/monthly_report')
def monthly_report():
    selected_class = request.args.get("class")
    selected_month = request.args.get("month")

    with sqlite3.connect(DB) as conn:
        df = pd.read_sql_query("""
            SELECT a.student_id, s.name, s.class, a.date
            FROM attendance a
            JOIN students s ON a.student_id = s.id
        """, conn)

    if df.empty:
        return render_template(
            'monthly_report.html',
            reports=None, classes=[], months=[], selected_class=None, selected_month=None
        )

    # extract month
    df['month'] = pd.to_datetime(df['date']).dt.strftime('%Y-%m')

    classes = sorted(df['class'].unique())
    months = sorted(df['month'].unique())

    if selected_class:
        df = df[df['class'] == selected_class]
    if selected_month:
        df = df[df['month'] == selected_month]

    # group by class+month+student → count unique days
    grouped = (
        df.groupby(['class', 'month', 'name'])['date']
          .nunique()
          .reset_index(name='days_present')
    )

    reports = grouped.to_dict(orient='records')

    return render_template(
        'monthly_report.html',
        reports=reports,
        classes=classes,
        months=months,
        selected_class=selected_class,
        selected_month=selected_month
    )

# -------------------- MAIN --------------------
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
