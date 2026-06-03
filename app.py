from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import requests
import hashlib
import sqlite3
import os
from datetime import datetime
from functools import wraps

app = Flask(__name__)
app.secret_key = 'MANTRIPK_SECRET_2024_XYZ'

BASE_URL = "https://mantripk.com/lottery-backend/glserver"

# Shared requests session
api_session = requests.Session()
api_session.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://mantripk.com/",
    "Origin": "https://mantripk.com",
    "Content-Type": "application/x-www-form-urlencoded"
})

# ====================== DATABASE ======================
def get_db():
    db = sqlite3.connect('database.db')
    db.row_factory = sqlite3.Row
    return db

def init_db():
    db = get_db()
    db.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            balance REAL DEFAULT 0.0,
            total_earned REAL DEFAULT 0.0,
            tasks_completed INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            mobile TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            earned REAL DEFAULT 0.0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS withdrawals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            status TEXT DEFAULT 'pending',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
    ''')
    db.commit()
    db.close()

def md5(text):
    return hashlib.md5(text.encode()).hexdigest()

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

# ====================== AUTH DECORATOR ======================
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

# ====================== PAGES ======================
@app.route('/')
def index():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    tasks = db.execute('SELECT * FROM tasks WHERE user_id = ? ORDER BY created_at DESC LIMIT 10', (session['user_id'],)).fetchall()
    db.close()
    if not user:
        session.clear()
        return redirect(url_for('login'))
    return render_template('index.html', user=dict(user), tasks=[dict(t) for t in tasks])

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('index'))
    if request.method == 'POST':
        data = request.json or request.form
        email    = str(data.get('email', '')).strip()
        password = str(data.get('password', '')).strip()
        if not email or not password:
            return jsonify({'success': False, 'message': 'All fields required'})
        db = get_db()
        user = db.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
        db.close()
        if not user or user['password'] != hash_password(password):
            return jsonify({'success': False, 'message': 'Invalid email or password'})
        session['user_id'] = user['id']
        session['username'] = user['username']
        return jsonify({'success': True, 'message': 'Login successful'})
    return render_template('login.html')

@app.route('/register_user', methods=['GET', 'POST'])
def register_user():
    if 'user_id' in session:
        return redirect(url_for('index'))
    if request.method == 'POST':
        data     = request.json or request.form
        username = str(data.get('username', '')).strip()
        email    = str(data.get('email', '')).strip()
        password = str(data.get('password', '')).strip()
        if not username or not email or not password:
            return jsonify({'success': False, 'message': 'All fields required'})
        if len(password) < 6:
            return jsonify({'success': False, 'message': 'Password must be at least 6 characters'})
        db = get_db()
        try:
            db.execute(
                'INSERT INTO users (username, email, password) VALUES (?, ?, ?)',
                (username, email, hash_password(password))
            )
            db.commit()
            user = db.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
            session['user_id'] = user['id']
            session['username'] = user['username']
            db.close()
            return jsonify({'success': True, 'message': 'Account created successfully!'})
        except sqlite3.IntegrityError as e:
            db.close()
            if 'username' in str(e):
                return jsonify({'success': False, 'message': 'Username already taken'})
            return jsonify({'success': False, 'message': 'Email already registered'})
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/dashboard_data')
@login_required
def dashboard_data():
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    tasks = db.execute(
        'SELECT * FROM tasks WHERE user_id = ? ORDER BY created_at DESC',
        (session['user_id'],)
    ).fetchall()
    db.close()
    return jsonify({
        'balance': user['balance'],
        'total_earned': user['total_earned'],
        'tasks_completed': user['tasks_completed'],
        'tasks': [dict(t) for t in tasks]
    })

# ====================== TASK COMPLETE ======================
@app.route('/task/complete', methods=['POST'])
@login_required
def task_complete():
    data   = request.json
    mobile = data.get('mobile', '')
    db     = get_db()
    db.execute(
        'INSERT INTO tasks (user_id, mobile, status, earned) VALUES (?, ?, ?, ?)',
        (session['user_id'], mobile, 'completed', 20.0)
    )
    db.execute(
        'UPDATE users SET balance = balance + 20, total_earned = total_earned + 20, tasks_completed = tasks_completed + 1 WHERE id = ?',
        (session['user_id'],)
    )
    db.commit()
    db.close()
    return jsonify({'success': True, 'earned': 20})

# ====================== MANTRIPK API ======================
@app.route('/api/sendOTP', methods=['POST'])
@login_required
def send_otp():
    data   = request.json
    mobile = data.get('mobile', '')
    try:
        r = api_session.post(f"{BASE_URL}/smsserver/getCode", params={"mobile": mobile}, timeout=30)
        return jsonify(r.json())
    except Exception as e:
        return jsonify({"res": 0, "resMsg": str(e)})

@app.route('/api/register', methods=['POST'])
@login_required
def api_register():
    data     = request.json
    mobile   = data.get('mobile', '')
    password = data.get('password', '')
    code     = data.get('code', '')
    referral = data.get('referral', '')
    ph       = md5(password)
    try:
        params = {"mobile": mobile, "password": ph, "code": code}
        if referral: params['recommendation'] = referral
        r = api_session.post(f"{BASE_URL}/user/regist", params=params, timeout=30)
        return jsonify(r.json())
    except Exception as e:
        return jsonify({"res": 0, "resMsg": str(e)})

@app.route('/api/login', methods=['POST'])
@login_required
def api_login():
    data     = request.json
    mobile   = data.get('mobile', '')
    password = data.get('password', '')
    ph       = md5(password)
    try:
        r    = api_session.post(f"{BASE_URL}/user/login", params={"mobile": mobile, "password": ph}, timeout=30)
        resp = r.json()
        if resp.get('res') == 1:
            token = resp.get('obj', {}).get('token', '')
            if token:
                api_session.headers.update({'web-token': token, 'app-token': token})
                api_session.cookies.set('token', token, domain='mantripk.com')
        return jsonify(resp)
    except Exception as e:
        return jsonify({"res": 0, "resMsg": str(e)})

@app.route('/api/userInfo', methods=['POST'])
@login_required
def api_user_info():
    try:
        r = api_session.post(f"{BASE_URL}/user/findUserInfo", timeout=30)
        return jsonify(r.json())
    except Exception as e:
        return jsonify({"res": 0, "resMsg": str(e)})

@app.route('/api/addBankCard', methods=['POST'])
@login_required
def api_add_bank():
    data = request.json
    try:
        params = {
            "mobileNumber": data.get('mobileNumber', ''),
            "IFSCCode":     data.get('IFSCCode', ''),
            "UPIAccount":   data.get('UPIAccount', ''),
            "email":        data.get('email', ''),
            "bankName":     data.get('bankName', ''),
            "bankType":     data.get('bankType', '3'),
            "actualName":   data.get('actualName', ''),
            "code":         data.get('code', '')
        }
        r = api_session.post(f"{BASE_URL}/cash/addBankCard", params=params, timeout=30)
        return jsonify(r.json())
    except Exception as e:
        return jsonify({"res": 0, "resMsg": str(e)})

@app.route('/api/changeWithdrawPsw', methods=['POST'])
@login_required
def api_withdraw_psw():
    data     = request.json
    mobile   = data.get('mobile', '')
    password = data.get('password', '')
    code     = data.get('code', '')
    ph       = md5(password)
    try:
        r = api_session.post(
            f"{BASE_URL}/user/changeWithdrawPsw",
            params={"mobile": mobile, "code": code, "password": ph},
            timeout=30
        )
        return jsonify(r.json())
    except Exception as e:
        return jsonify({"res": 0, "resMsg": str(e)})

if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5000)