from flask import Blueprint, render_template, request, redirect, url_for, jsonify, abort, current_app
from flask_login import login_required, current_user
import sqlite3
import requests
from werkzeug.security import generate_password_hash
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
        baidu_cookie = request.form.get('baidu_cookie') or ''
        cur.execute('INSERT OR REPLACE INTO system_settings (key, value) VALUES ("app_name", ?)', (app_name,))
        cur.execute('INSERT OR REPLACE INTO system_settings (key, value) VALUES ("logo_url", ?)', (logo_url,))
        cur.execute('INSERT OR REPLACE INTO system_settings (key, value) VALUES ("baidu_cookie", ?)', (baidu_cookie,))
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
    cur.execute('SELECT id, title, summary, cover, source_url, keyword, deep_collected FROM reports WHERE committed = 0 ORDER BY id DESC')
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
    deep_title = (data.get('deep_title') or '').strip()
    if deep_title:
        cur.execute('UPDATE reports SET title = ?, deep_collected = 1, deep_summary = ?, deep_cover = ?, deep_content = ? WHERE id = ?', (deep_title, data.get('deep_summary',''), data.get('deep_cover',''), data.get('deep_content',''), rid))
    else:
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
            deep_title = (data.get('deep_title') or '').strip()
            if deep_title:
                cur.execute('UPDATE reports SET title = ?, deep_collected = 1, deep_summary = ?, deep_cover = ?, deep_content = ? WHERE id = ?', (deep_title, data.get('deep_summary',''), data.get('deep_cover',''), data.get('deep_content',''), rid))
            else:
                cur.execute('UPDATE reports SET deep_collected = 1, deep_summary = ?, deep_cover = ?, deep_content = ? WHERE id = ?', (data.get('deep_summary',''), data.get('deep_cover',''), data.get('deep_content',''), rid))
            updated += 1
        except Exception:
            continue
    conn.commit()
    conn.close()
    return jsonify({'updated': updated})

@bp.route('/crawl/delete/<int:rid>', methods=['POST'])
@login_required
def crawl_delete_single(rid: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('SELECT id FROM reports WHERE id = ?', (rid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return jsonify({'deleted': 0}), 404
    cur.execute('DELETE FROM reports WHERE id = ?', (rid,))
    conn.commit()
    conn.close()
    return jsonify({'deleted': 1})

@bp.route('/crawl/delete_batch', methods=['POST'])
@login_required
def crawl_delete_batch():
    payload = request.get_json(silent=True) or {}
    ids = payload.get('ids') or []
    if not ids:
        return jsonify({'deleted': 0})
    conn = get_conn()
    cur = conn.cursor()
    deleted = 0
    for rid in ids:
        try:
            cur.execute('DELETE FROM reports WHERE id = ?', (rid,))
            deleted += 1
        except Exception:
            continue
    conn.commit()
    conn.close()
    return jsonify({'deleted': deleted})

@bp.route('/crawl/commit/<int:rid>', methods=['POST'])
@login_required
def crawl_commit_single(rid: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('SELECT id FROM reports WHERE id = ?', (rid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return jsonify({'committed': 0}), 404
    cur.execute('UPDATE reports SET committed = 1 WHERE id = ?', (rid,))
    conn.commit()
    conn.close()
    return jsonify({'committed': 1})

@bp.route('/crawl/commit_batch', methods=['POST'])
@login_required
def crawl_commit_batch():
    payload = request.get_json(silent=True) or {}
    ids = payload.get('ids') or []
    if not ids:
        return jsonify({'committed': 0})
    conn = get_conn()
    cur = conn.cursor()
    committed = 0
    for rid in ids:
        try:
            cur.execute('UPDATE reports SET committed = 1 WHERE id = ?', (rid,))
            committed += 1
        except Exception:
            continue
    conn.commit()
    conn.close()
    return jsonify({'committed': committed})
@bp.route('/warehouse', methods=['GET'])
@login_required
def warehouse_manage():
    conn = get_conn()
    cur = conn.cursor()
    q = (request.args.get('q') or '').strip()
    keyword = (request.args.get('keyword') or '').strip()
    sql = 'SELECT id, title, summary, cover, source_url, source, deep_collected, created_at FROM reports WHERE committed = 1'
    params = []
    if q:
        sql += ' AND (title LIKE ? OR summary LIKE ?)'
        params.append(f'%{q}%')
        params.append(f'%{q}%')
    if keyword:
        sql += ' AND keyword LIKE ?'
        params.append(f'%{keyword}%')
    sql += ' ORDER BY id DESC'
    cur.execute(sql, params)
    rows = cur.fetchall()
    conn.close()
    return render_template('admin_warehouse.html', rows=rows, q=q, keyword=keyword)

@bp.route('/warehouse/preview/<int:rid>', methods=['GET'])
@login_required
def warehouse_preview(rid: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('SELECT id, title, summary, cover, source_url, keyword, deep_summary, deep_cover, deep_content FROM reports WHERE id = ? AND committed = 1', (rid,))
    r = cur.fetchone()
    conn.close()
    if not r:
        return jsonify({'error': 'not found'}), 404
    item = {
        'id': r[0],
        'title': r[1],
        'summary': r[2],
        'cover': r[3],
        'source_url': r[4],
        'keyword': r[5],
        'deep_summary': r[6],
        'deep_cover': r[7],
        'deep_content': r[8],
    }
    return jsonify({'item': item})

@bp.route('/warehouse/rules', methods=['GET'])
@login_required
def warehouse_rules_query():
    host = (request.args.get('source') or '').strip()
    if not host:
        return jsonify({'rules': []})
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('SELECT id, site, title_xpath, content_xpath, request_headers FROM crawl_rules WHERE visible = 1 ORDER BY updated_at DESC')
    all_rules = cur.fetchall()
    cur.execute('SELECT rule_id FROM crawl_rule_bindings WHERE host = ?', (host,))
    bound = {row[0] for row in cur.fetchall()}
    conn.close()
    rules = []
    for r in all_rules:
        rid, site, txp, cxp, headers = r
        rules.append({'id': rid, 'site': site or '', 'title_xpath': txp or '', 'content_xpath': cxp or '', 'request_headers': headers or '', 'bound': (rid in bound) or (site == host)})
    return jsonify({'rules': rules})

@bp.route('/warehouse/bind_rules', methods=['POST'])
@login_required
def warehouse_bind_rules():
    payload = request.get_json(silent=True) or {}
    host = (payload.get('source') or '').strip()
    rule_ids = payload.get('rule_ids') or []
    if not host or not rule_ids:
        return jsonify({'bound': 0})
    conn = get_conn()
    cur = conn.cursor()
    added = 0
    for rid in rule_ids:
        try:
            cur.execute('INSERT INTO crawl_rule_bindings (host, rule_id, created_at) VALUES (?, ?, datetime("now"))', (host, int(rid)))
            added += 1
        except Exception:
            continue
    conn.commit()
    conn.close()
    return jsonify({'bound': added})

@bp.route('/warehouse/unbind_rule', methods=['POST'])
@login_required
def warehouse_unbind_rule():
    payload = request.get_json(silent=True) or {}
    host = (payload.get('source') or '').strip()
    rid = int(payload.get('rule_id') or 0)
    if not host or not rid:
        return jsonify({'unbound': 0})
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('DELETE FROM crawl_rule_bindings WHERE host = ? AND rule_id = ?', (host, rid))
    conn.commit()
    conn.close()
    return jsonify({'unbound': 1})

@bp.route('/warehouse/collect/<int:rid>', methods=['POST'])
@login_required
def warehouse_collect_with_rules(rid: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('SELECT source_url FROM reports WHERE id = ?', (rid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return jsonify({'updated': 0}), 404
    url = row[0]
    data = deep_collect_from_url(url)
    deep_title = (data.get('deep_title') or '').strip()
    if deep_title:
        cur.execute('UPDATE reports SET title = ?, deep_collected = 1, deep_summary = ?, deep_cover = ?, deep_content = ? WHERE id = ?', (deep_title, data.get('deep_summary',''), data.get('deep_cover',''), data.get('deep_content',''), rid))
    else:
        cur.execute('UPDATE reports SET deep_collected = 1, deep_summary = ?, deep_cover = ?, deep_content = ? WHERE id = ?', (data.get('deep_summary',''), data.get('deep_cover',''), data.get('deep_content',''), rid))
    conn.commit()
    conn.close()
    return jsonify({'updated': 1})

@bp.route('/warehouse/delete/<int:rid>', methods=['POST'])
@login_required
def warehouse_delete_single(rid: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('DELETE FROM reports WHERE id = ? AND committed = 1', (rid,))
    conn.commit()
    conn.close()
    return jsonify({'deleted': 1})

@bp.route('/warehouse/delete_batch', methods=['POST'])
@login_required
def warehouse_delete_batch():
    payload = request.get_json(silent=True) or {}
    ids = payload.get('ids') or []
    if not ids:
        return jsonify({'deleted': 0})
    conn = get_conn()
    cur = conn.cursor()
    deleted = 0
    for rid in ids:
        try:
            cur.execute('DELETE FROM reports WHERE id = ? AND committed = 1', (rid,))
            deleted += 1
        except Exception:
            continue
    conn.commit()
    conn.close()
    return jsonify({'deleted': deleted})

@bp.route('/warehouse/analyze', methods=['POST'])
@login_required
def warehouse_analyze():
    payload = request.get_json(silent=True) or {}
    return jsonify({'ok': False, 'message': 'AI分析入口预留', 'echo': payload})

@bp.route('/rules', methods=['GET', 'POST'])
@login_required
def rules_manage():
    conn = get_conn()
    cur = conn.cursor()
    if request.method == 'POST':
        site = (request.form.get('site') or '').strip()
        title_xpath = (request.form.get('title_xpath') or '').strip()
        content_xpath = (request.form.get('content_xpath') or '').strip()
        request_headers = (request.form.get('request_headers') or '').strip()
        if site:
            cur.execute('INSERT INTO crawl_rules (site, title_xpath, content_xpath, request_headers, visible, created_at, updated_at) VALUES (?, ?, ?, ?, 1, datetime("now"), datetime("now"))', (site, title_xpath, content_xpath, request_headers))
            conn.commit()
        conn.close()
        return redirect(url_for('admin.rules_manage'))
    cur.execute('SELECT id, site, title_xpath, content_xpath, request_headers, created_at, updated_at FROM crawl_rules WHERE visible = 1 ORDER BY id DESC')
    rows = cur.fetchall()
    conn.close()
    return render_template('admin_rules.html', rows=rows)

@bp.route('/rules/<int:rid>/update', methods=['POST'])
@login_required
def rules_update(rid: int):
    payload = request.get_json(silent=True)
    conn = get_conn()
    cur = conn.cursor()
    if payload:
        site = (payload.get('site') or '').strip()
        title_xpath = (payload.get('title_xpath') or '').strip()
        content_xpath = (payload.get('content_xpath') or '').strip()
        request_headers = (payload.get('request_headers') or '').strip()
        cur.execute('UPDATE crawl_rules SET site = ?, title_xpath = ?, content_xpath = ?, request_headers = ?, updated_at = datetime("now") WHERE id = ?', (site, title_xpath, content_xpath, request_headers, rid))
        conn.commit()
        conn.close()
        return jsonify({'updated': 1})
    conn.close()
    return jsonify({'updated': 0}), 400

@bp.route('/rules/<int:rid>/delete', methods=['POST'])
@login_required
def rules_delete(rid: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('DELETE FROM crawl_rules WHERE id = ?', (rid,))
    conn.commit()
    conn.close()
    return jsonify({'deleted': 1})

@bp.route('/rules/<int:rid>/copy', methods=['POST'])
@login_required
def rules_copy(rid: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('SELECT site, title_xpath, content_xpath, request_headers FROM crawl_rules WHERE id = ?', (rid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return jsonify({'copied': 0}), 404
    site, title_xpath, content_xpath, request_headers = row[0] or '', row[1] or '', row[2] or '', row[3] or ''
    new_site = (site or '') + '(复制)'
    cur.execute('INSERT INTO crawl_rules (site, title_xpath, content_xpath, request_headers, visible, created_at, updated_at) VALUES (?, ?, ?, ?, 0, datetime("now"), datetime("now"))', (new_site, title_xpath, content_xpath, request_headers))
    new_id = cur.lastrowid
    conn.commit()
    conn.close()
    return jsonify({'copied': 1, 'id': new_id})

@bp.route('/ai_engine', methods=['GET'])
@login_required
def ai_engine_manage():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('SELECT id, provider, api_url, api_key, name, enabled FROM ai_models ORDER BY id DESC')
    models = cur.fetchall()
    conn.close()
    return render_template('admin_ai.html', models=models)

@bp.route('/ai_engine/add', methods=['POST'])
@login_required
def ai_engine_add():
    payload = request.get_json(silent=True) or {}
    provider = (payload.get('provider') or '').strip()
    name = (payload.get('name') or '').strip()
    url = (payload.get('api_url') or '').strip()
    key = (payload.get('api_key') or '').strip()
    if not provider or not name or not url or not key:
        return jsonify({'ok': False, 'error': 'invalid'})
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('INSERT INTO ai_models (provider, name, api_url, api_key, enabled, created_at, updated_at) VALUES (?, ?, ?, ?, 1, datetime("now"), datetime("now"))', (provider, name, url, key))
    conn.commit()
    conn.close()
    return jsonify({'ok': True})

@bp.route('/ai_engine/<int:mid>/update', methods=['POST'])
@login_required
def ai_engine_update(mid: int):
    payload = request.get_json(silent=True) or {}
    provider = (payload.get('provider') or '').strip()
    name = (payload.get('name') or '').strip()
    url = (payload.get('api_url') or '').strip()
    key = (payload.get('api_key') or '').strip()
    if not provider or not name or not url or not key:
        return jsonify({'ok': False, 'error': 'invalid'})
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('UPDATE ai_models SET provider = ?, name = ?, api_url = ?, api_key = ?, updated_at = datetime("now") WHERE id = ?', (provider, name, url, key, mid))
    conn.commit()
    conn.close()
    return jsonify({'ok': True})

@bp.route('/ai_engine/<int:mid>/delete', methods=['POST'])
@login_required
def ai_engine_delete(mid: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('DELETE FROM ai_models WHERE id = ?', (mid,))
    conn.commit()
    conn.close()
    return jsonify({'ok': True})

@bp.route('/ai_engine/<int:mid>/get', methods=['GET'])
@login_required
def ai_engine_get(mid: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('SELECT id, provider, name, api_url, api_key, enabled FROM ai_models WHERE id = ?', (mid,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return jsonify({'ok': False}), 404
    return jsonify({'ok': True, 'data': {'id': row[0], 'provider': row[1], 'name': row[2], 'url': row[3], 'key': row[4], 'enabled': row[5]}})

@bp.route('/ai_engine/<int:mid>/toggle', methods=['POST'])
@login_required
def ai_engine_toggle(mid: int):
    payload = request.get_json(silent=True) or {}
    enabled = int(payload.get('enabled', 0))
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('UPDATE ai_models SET enabled = ?, updated_at = datetime("now") WHERE id = ?', (enabled, mid))
    conn.commit()
    conn.close()
    return jsonify({'ok': True})

@bp.route('/ai_engine/<int:mid>/chat', methods=['POST'])
@login_required
def ai_engine_chat(mid: int):
    payload = request.get_json(silent=True) or {}
    messages = payload.get('messages') or []
    if not messages:
        return jsonify({'ok': False, 'error': 'empty messages'})
    
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('SELECT provider, api_url, api_key, name FROM ai_models WHERE id = ?', (mid,))
    row = cur.fetchone()
    conn.close()
    
    if not row:
        return jsonify({'ok': False, 'error': 'model not found'})
        
    provider, api_url, api_key, model_name = row
    
    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json'
    }
    
    target_url = api_url.rstrip('/')
    if not target_url.endswith('/chat/completions') and '/chat/completions' not in target_url:
        lower_url = target_url.lower()
        if target_url.endswith('/v1') or ('openai' in lower_url or 'deepseek' in lower_url or 'siliconflow' in lower_url or 'dashscope' in lower_url or 'moonshot' in lower_url):
            target_url += '/chat/completions'
        
    data = {
        'model': model_name,
        'messages': messages,
        'stream': False
    }
    
    try:
        resp = requests.post(target_url, headers=headers, json=data, timeout=60)
        resp.raise_for_status()
        rj = resp.json()
        content = rj['choices'][0]['message']['content']
        return jsonify({'ok': True, 'content': content})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)})
