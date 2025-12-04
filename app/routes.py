from flask import Blueprint, render_template, request, jsonify, Response, stream_with_context
from flask_login import login_required
from .crawler import collect_baidu_news, collect_baidu_news_stream, deep_collect_from_url, collect_xinhua_sichuan
from flask import current_app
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
    current_app.logger.info(f'collect_xinhua start limit={limit}')
    data = collect_xinhua_sichuan(limit=limit)
    current_app.logger.info(f'collect_xinhua done count={len(data)}')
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
        if not summary: invalid += 1
        if not cover: invalid += 1
        if not source_url or not (source_url.startswith('http://') or source_url.startswith('https://')): invalid += 1
        if not source or source == '未知来源': invalid += 1
        if invalid >= 1:
            continue
        cur.execute(
            'INSERT INTO reports (title, summary, cover, source_url, source, keyword, deep_collected, deep_summary, deep_cover, deep_content, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime("now"))',
            (title, summary, cover, source_url, source, keyword, deep_collected, deep_summary, deep_cover, deep_content)
        )
        saved += 1
    conn.commit()
    current_app.logger.info(f'save_reports keyword={keyword} saved={saved}')
    conn.close()
    return jsonify({'saved': saved})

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
