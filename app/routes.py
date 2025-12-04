from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required
from .crawler import collect_baidu_news
from flask import current_app
import sqlite3

bp = Blueprint('main', __name__)

@bp.route('/')
@login_required
def index():
    return render_template('index.html')

@bp.route('/reports')
@login_required
def reports():
    return render_template('reports.html')

@bp.route('/latest')
@login_required
def latest():
    return render_template('latest.html')

@bp.route('/collect')
@login_required
def collect_page():
    return render_template('collect.html')

@bp.route('/api/collect')
@login_required
def api_collect():
    keyword = request.args.get('keyword', '').strip()
    if not keyword:
        return jsonify({'error': 'keyword required'}), 400
    cookie = request.args.get('cookie', '').strip() or None
    limit = int(request.args.get('limit', '10'))
    data = collect_baidu_news(keyword, cookie_override=cookie, limit=limit)
    return jsonify({'keyword': keyword, 'items': data})

@bp.route('/api/save_reports', methods=['POST'])
@login_required
def api_save_reports():
    payload = request.get_json(silent=True) or {}
    items = payload.get('items') or []
    keyword = payload.get('keyword') or ''
    if not items:
        return jsonify({'saved': 0}), 200
    db_path = current_app.config['DATABASE']
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    saved = 0
    for it in items:
        title = (it.get('title','') or '').strip()
        summary = (it.get('summary','') or '').strip()
        cover = (it.get('cover','') or '').strip()
        source_url = (it.get('url','') or '').strip()
        source = (it.get('source','') or '').strip()
        invalid = 0
        if not title or title == '无标题': invalid += 1
        if not summary: invalid += 1
        if not cover: invalid += 1
        if not source_url or not (source_url.startswith('http://') or source_url.startswith('https://')): invalid += 1
        if not source or source == '未知来源': invalid += 1
        if invalid >= 1:
            continue
        cur.execute(
            'INSERT INTO reports (title, summary, cover, source_url, source, keyword, created_at) VALUES (?, ?, ?, ?, ?, ?, datetime("now"))',
            (title, summary, cover, source_url, source, keyword)
        )
        saved += 1
    conn.commit()
    conn.close()
    return jsonify({'saved': saved})
