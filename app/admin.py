from flask import Blueprint, render_template, request, redirect, url_for, abort, jsonify
from flask_login import login_required, current_user
import sqlite3
from werkzeug.security import generate_password_hash
from flask import current_app
from .crawler import deep_collect_from_url

bp = Blueprint('admin', __name__, url_prefix='/admin')

def get_conn():
    db_path = current_app.config['DATABASE']
    return sqlite3.connect(db_path)

@bp.before_request
def require_admin():
    if not current_user.is_authenticated:
        return redirect(url_for('auth.login'))
    if current_user.role != 'admin':
        return abort(403)

@bp.route('/users', methods=['GET', 'POST'])
@login_required
def users():
    conn = get_conn()
    cur = conn.cursor()
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        role = request.form.get('role') or 'user'
        if username and password:
            ph = generate_password_hash(password)
            try:
                cur.execute('INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, datetime("now"))', (username, ph, role))
                conn.commit()
            except sqlite3.IntegrityError:
                pass
        return redirect(url_for('admin.users'))
    cur.execute('SELECT id, username, role, created_at FROM users ORDER BY id ASC')
    users = cur.fetchall()
    conn.close()
    return render_template('admin_users.html', users=users)

@bp.route('/users/<int:user_id>/delete', methods=['POST'])
@login_required
def delete_user(user_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('DELETE FROM users WHERE id = ?', (user_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('admin.users'))

@bp.route('/users/<int:user_id>/role', methods=['POST'])
@login_required
def set_role(user_id):
    role = request.form.get('role')
    if role not in ('admin', 'user'):
        return redirect(url_for('admin.users'))
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('UPDATE users SET role = ? WHERE id = ?', (role, user_id))
    conn.commit()
    conn.close()
    return redirect(url_for('admin.users'))

@bp.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    conn = get_conn()
    cur = conn.cursor()
    if request.method == 'POST':
        app_name = request.form.get('app_name') or ''
        logo_url = request.form.get('logo_url') or ''
        cur.execute('INSERT OR REPLACE INTO system_settings (key, value) VALUES ("app_name", ?)', (app_name,))
        cur.execute('INSERT OR REPLACE INTO system_settings (key, value) VALUES ("logo_url", ?)', (logo_url,))
        conn.commit()
        conn.close()
        return redirect(url_for('admin.settings'))
    cur.execute('SELECT key, value FROM system_settings')
    rows = cur.fetchall()
    data = {k: v for k, v in rows}
    conn.close()
    return render_template('admin_settings.html', settings=data)

@bp.route('/crawl', methods=['GET'])
@login_required
def crawl_manage():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('SELECT id, title, source, cover, source_url, keyword, deep_collected, created_at FROM reports ORDER BY id DESC LIMIT 100')
    rows = cur.fetchall()
    conn.close()
    return render_template('admin_crawl.html', rows=rows)

@bp.route('/crawl/deep/<int:rid>', methods=['POST'])
@login_required
def crawl_deep_single(rid: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('SELECT source_url FROM reports WHERE id = ?', (rid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return jsonify({'updated': 0}), 404
    url = row[0]
    data = deep_collect_from_url(url)
    cur.execute('UPDATE reports SET deep_collected = 1, deep_summary = ?, deep_cover = ?, deep_content = ? WHERE id = ?', (data.get('deep_summary',''), data.get('deep_cover',''), data.get('deep_content',''), rid))
    conn.commit()
    conn.close()
    return jsonify({'updated': 1})

@bp.route('/crawl/deep_batch', methods=['POST'])
@login_required
def crawl_deep_batch():
    payload = request.get_json(silent=True) or {}
    ids = payload.get('ids') or []
    if not ids:
        return jsonify({'updated': 0})
    conn = get_conn()
    cur = conn.cursor()
    updated = 0
    for rid in ids:
        try:
            cur.execute('SELECT source_url FROM reports WHERE id = ?', (rid,))
            row = cur.fetchone()
            if not row:
                continue
            url = row[0]
            data = deep_collect_from_url(url)
            cur.execute('UPDATE reports SET deep_collected = 1, deep_summary = ?, deep_cover = ?, deep_content = ? WHERE id = ?', (data.get('deep_summary',''), data.get('deep_cover',''), data.get('deep_content',''), rid))
            updated += 1
        except Exception:
            continue
    conn.commit()
    conn.close()
    return jsonify({'updated': updated})
