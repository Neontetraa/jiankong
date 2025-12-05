from flask import Blueprint, render_template, request, jsonify, Response, stream_with_context
from flask_login import login_required
from .crawler import collect_baidu_news, collect_baidu_news_stream, deep_collect_from_url, collect_xinhua_sichuan, collect_baidu_portal
from flask import current_app
import os
import sqlite3
import json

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
    pages = int(request.args.get('pages', '1'))
    current_app.logger.info(f'collect start keyword={keyword} limit={limit} pages={pages}')
    data = collect_baidu_news(keyword, cookie_override=cookie, limit=limit, pages=pages)
    current_app.logger.info(f'collect done keyword={keyword} count={len(data)}')
    return jsonify({'keyword': keyword, 'items': data})

@bp.route('/api/collect_xinhua')
@login_required
def api_collect_xinhua():
    limit = int(request.args.get('limit', '20'))
    kw = (request.args.get('kw') or '').strip()
    current_app.logger.info(f'collect_xinhua start limit={limit} kw={kw}')
    data = collect_xinhua_sichuan(limit=limit, keyword=kw or None)
    current_app.logger.info(f'collect_xinhua done count={len(data)}')
    return jsonify({'items': data})

@bp.route('/api/collect_baidu_portal')
@login_required
def api_collect_baidu_portal():
    limit = int(request.args.get('limit', '20'))
    kw = (request.args.get('kw') or '').strip()
    data = collect_baidu_portal(limit=limit, keyword=kw or None)
    return jsonify({'items': data})

@bp.route('/api/collect_stream')
@login_required
def api_collect_stream():
    keyword = request.args.get('keyword', '').strip()
    if not keyword:
        return Response('event:error\ndata:{"error":"keyword required"}\n\n', mimetype='text/event-stream')
    limit = int(request.args.get('limit', '10'))
    pages = int(request.args.get('pages', '1'))
    def generate():
        try:
            current_app.logger.info(f'collect_stream start keyword={keyword} limit={limit} pages={pages}')
            yield 'event:progress\ndata:{"progress":1}\n\n'
            items = []
            total = max(1, limit) * max(1, pages)
            for step in collect_baidu_news_stream(keyword, limit=limit, pages=pages):
                items.append(step['item'])
                pct = int(1 + (len(items) / max(1, total)) * 99)
                yield f'event:progress\ndata:{json.dumps({"progress":pct})}\n\n'
                yield f'event:item\ndata:{json.dumps(step["item"], ensure_ascii=False)}\n\n'
                if len(items) % 5 == 0 or len(items) == total:
                    try:
                        t = step['item'].get('title','')
                    except Exception:
                        t = ''
                    current_app.logger.info(f'collect_stream progress {len(items)}/{total} title={t}')
            payload = {'keyword': keyword, 'items': items}
            yield f'event:result\ndata:{json.dumps(payload, ensure_ascii=False)}\n\n'
            current_app.logger.info(f'collect_stream done keyword={keyword} count={len(items)}')
        except Exception as e:
            err = {'error': str(e)}
            current_app.logger.error(f'collect_stream error keyword={keyword} err={e}')
            yield f'event:error\ndata:{json.dumps(err)}\n\n'
    headers = {
        'Cache-Control': 'no-cache',
        'X-Accel-Buffering': 'no',
        'Content-Type': 'text/event-stream',
        'Connection': 'keep-alive'
    }
    return Response(stream_with_context(generate()), headers=headers)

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
        deep = it.get('deep') or {}
        deep_summary = (deep.get('deep_summary','') or '').strip()
        deep_cover = (deep.get('deep_cover','') or '').strip()
        deep_content = (deep.get('deep_content','') or '').strip()
        deep_collected = 1 if (deep_summary or deep_cover or deep_content) else 0
        invalid = 0
        if not title or title == '无标题': invalid += 1
        if not source_url or not (source_url.startswith('http://') or source_url.startswith('https://')): invalid += 1
        if not source or source == '未知来源': invalid += 1
        if invalid >= 1:
            continue
        if not cover:
            cover = 'data:image/svg+xml;charset=utf-8,' + (
                '<svg xmlns="http://www.w3.org/2000/svg" width="160" height="100"><rect width="100%" height="100%" fill="#e5e7eb"/><text x="50%" y="50%" dominant-baseline="middle" text-anchor="middle" fill="#9ca3af" font-size="14">无封面</text></svg>'
            )
        cur.execute('SELECT id FROM reports WHERE source_url = ?', (source_url,))
        exist = cur.fetchone()
        if exist:
            cur.execute('UPDATE reports SET title = ?, summary = ?, cover = ?, source = ?, keyword = ?, deep_collected = ?, deep_summary = ?, deep_cover = ?, deep_content = ?, committed = 1 WHERE id = ?', (title, summary, cover, source, keyword, deep_collected, deep_summary, deep_cover, deep_content, exist[0]))
        else:
            cur.execute(
                'INSERT INTO reports (title, summary, cover, source_url, source, keyword, committed, deep_collected, deep_summary, deep_cover, deep_content, created_at) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, datetime("now"))',
                (title, summary, cover, source_url, source, keyword, deep_collected, deep_summary, deep_cover, deep_content)
            )
        saved += 1
    conn.commit()
    current_app.logger.info(f'save_reports keyword={keyword} saved={saved}')
    conn.close()
    return jsonify({'saved': saved})

@bp.route('/api/save_to_crawl', methods=['POST'])
@login_required
def api_save_to_crawl():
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
        deep = it.get('deep') or {}
        deep_summary = (deep.get('deep_summary','') or '').strip()
        deep_cover = (deep.get('deep_cover','') or '').strip()
        deep_content = (deep.get('deep_content','') or '').strip()
        deep_collected = 1 if (deep_summary or deep_cover or deep_content) else 0
        invalid = 0
        if not title or title == '无标题': invalid += 1
        if not source_url or not (source_url.startswith('http://') or source_url.startswith('https://')): invalid += 1
        if not source or source == '未知来源': invalid += 1
        if invalid >= 1:
            continue
        if not cover:
            cover = 'data:image/svg+xml;charset=utf-8,' + (
                '<svg xmlns="http://www.w3.org/2000/svg" width="160" height="100"><rect width="100%" height="100%" fill="#e5e7eb"/><text x="50%" y="50%" dominant-baseline="middle" text-anchor="middle" fill="#9ca3af" font-size="14">无封面</text></svg>'
            )
        cur.execute('SELECT id FROM reports WHERE source_url = ?', (source_url,))
        exist = cur.fetchone()
        if exist:
            cur.execute('UPDATE reports SET title = ?, summary = ?, cover = ?, source = ?, keyword = ?, deep_collected = ?, deep_summary = ?, deep_cover = ?, deep_content = ?, committed = 0 WHERE id = ?', (title, summary, cover, source, keyword, deep_collected, deep_summary, deep_cover, deep_content, exist[0]))
        else:
            cur.execute(
                'INSERT INTO reports (title, summary, cover, source_url, source, keyword, committed, deep_collected, deep_summary, deep_cover, deep_content, created_at) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, datetime("now"))',
                (title, summary, cover, source_url, source, keyword, deep_collected, deep_summary, deep_cover, deep_content)
            )
        saved += 1
    conn.commit()
    current_app.logger.info(f'save_to_crawl keyword={keyword} saved={saved}')
    conn.close()
    return jsonify({'saved': saved})

@bp.route('/api/db_optimize', methods=['POST'])
@login_required
def api_db_optimize():
    db_path = current_app.config['DATABASE']
    before = os.path.getsize(db_path) if os.path.exists(db_path) else 0
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute('PRAGMA journal_mode=WAL')
    cur.execute('PRAGMA synchronous=NORMAL')
    cur.execute('PRAGMA temp_store=MEMORY')
    cur.execute('ANALYZE')
    try:
        cur.execute('PRAGMA optimize')
    except Exception:
        pass
    conn.commit()
    conn.close()
    try:
        vac = sqlite3.connect(db_path)
        vac.execute('VACUUM')
        vac.close()
    except Exception:
        pass
    after = os.path.getsize(db_path) if os.path.exists(db_path) else 0
    return jsonify({'before_bytes': before, 'after_bytes': after})

@bp.route('/api/deep_collect', methods=['POST'])
@login_required
def api_deep_collect():
    body = request.get_json(silent=True) or {}
    url = (body.get('url') or '').strip()
    if not url:
        return jsonify({'error': 'url required'}), 400
    data = deep_collect_from_url(url)
    try:
        current_app.logger.info(f'deep_collect url={url} summary_len={len(data.get("deep_summary",""))} content_len={len(data.get("deep_content",""))}')
    except Exception:
        current_app.logger.info('deep_collect done')
    return jsonify({'url': url, 'deep': data})

@bp.route('/api/reports_list')
@login_required
def api_reports_list():
    q = (request.args.get('q') or '').strip()
    page = int(request.args.get('page', '1') or '1')
    per_page = int(request.args.get('per_page', '20') or '20')
    deep = request.args.get('deep')
    keyword = (request.args.get('keyword') or '').strip()
    if page < 1: page = 1
    if per_page < 1: per_page = 20
    db_path = current_app.config['DATABASE']
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    sql = 'SELECT id, title, summary, cover, source_url, source, keyword, deep_collected, created_at FROM reports WHERE committed = 1'
    conds = []
    params = []
    if q:
        conds.append('(title LIKE ? OR summary LIKE ?)')
        params.extend([f'%{q}%', f'%{q}%'])
    if keyword:
        conds.append('keyword = ?')
        params.append(keyword)
    if deep == '1':
        conds.append('deep_collected = 1')
    if conds:
        sql += ' AND ' + ' AND '.join(conds)
    sql += ' ORDER BY id DESC LIMIT ? OFFSET ?'
    params.extend([per_page, (page-1)*per_page])
    cur.execute(sql, params)
    rows = cur.fetchall()
    conn.close()
    items = []
    for r in rows:
        items.append({
            'id': r[0],
            'title': r[1],
            'summary': r[2],
            'cover': r[3],
            'source_url': r[4],
            'source': r[5],
            'keyword': r[6],
            'deep_collected': r[7],
            'created_at': r[8],
        })
    return jsonify({'items': items, 'page': page, 'per_page': per_page})

@bp.route('/api/report/<int:rid>')
@login_required
def api_report_detail(rid: int):
    db_path = current_app.config['DATABASE']
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute('SELECT id, title, summary, cover, source_url, source, keyword, deep_collected, deep_summary, deep_cover, deep_content, created_at FROM reports WHERE id = ?', (rid,))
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
        'source': r[5],
        'keyword': r[6],
        'deep_collected': r[7],
        'deep_summary': r[8],
        'deep_cover': r[9],
        'deep_content': r[10],
        'created_at': r[11],
    }
    return jsonify({'item': item})
