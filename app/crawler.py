import requests
from bs4 import BeautifulSoup
from bs4 import UnicodeDammit
from urllib.parse import urlparse
from urllib.parse import urljoin
import sqlite3
from flask import current_app
import time
import threading
import json

def _is_dirty(item: dict) -> bool:
    invalid = 0
    title = (item.get('title') or '').strip()
    summary = (item.get('summary') or '').strip()
    cover = (item.get('cover') or '').strip()
    url = (item.get('url') or '').strip()
    source = (item.get('source') or '').strip() or 'unknown'
    if not title or title == '无标题' or title.lower() in ('untitled','null'):
        invalid += 1
    if not summary:
        invalid += 1
    if not cover:
        invalid += 1
    if not url or not (url.startswith('http://') or url.startswith('https://')):
        invalid += 1
    if not source or source == '未知来源' or source == 'unknown':
        invalid += 1
    return invalid >= 1

def _get_cookie():
    db_path = current_app.config['DATABASE']
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT value FROM system_settings WHERE key='baidu_cookie'")
    row = cur.fetchone()
    conn.close()
    return row[0] if row and row[0] else None

_RATE_LOCK = threading.Lock()
_LAST_FETCH = 0.0
_MIN_INTERVAL_SEC = 3.0

def _respect_rate_limit():
    global _LAST_FETCH
    with _RATE_LOCK:
        now = time.monotonic()
        wait = _MIN_INTERVAL_SEC - (now - _LAST_FETCH)
        if wait > 0:
            time.sleep(wait)
            now = time.monotonic()
    _LAST_FETCH = now

def _resolve_url(url, headers):
    if not url:
        return url
    try:
        r = requests.head(url, headers=headers, allow_redirects=True, timeout=6)
        return r.url or url
    except Exception:
        return url

def _enrich_item(item: dict, headers: dict):
    if (item.get('summary') and item.get('cover')):
        return item
    url = item.get('url')
    if not url:
        return item
    try:
        _respect_rate_limit()
        r2 = requests.get(url, headers=headers, timeout=8)
        def _to_html(resp):
            try:
                enc = (resp.encoding or '').lower()
            except Exception:
                enc = ''
            if not enc or enc in ('iso-8859-1','ascii'):
                try:
                    dammit = UnicodeDammit(resp.content, ["utf-8","gbk","gb2312","big5","gb18030"])
                    return dammit.unicode_markup or resp.text
                except Exception:
                    return resp.text
            try:
                return resp.content.decode(enc, errors='ignore')
            except Exception:
                try:
                    dammit = UnicodeDammit(resp.content, ["utf-8","gbk","gb2312","big5","gb18030"])
                    return dammit.unicode_markup or resp.text
                except Exception:
                    return resp.text
        s2 = BeautifulSoup(_to_html(r2), 'html.parser')
        if not item.get('summary'):
            desc = s2.select_one('meta[name="description"]')
            if not desc:
                desc = s2.select_one('meta[property="og:description"]') or s2.select_one('meta[name="twitter:description"]')
            if desc and (desc.get('content') or '').strip():
                item['summary'] = desc.get('content').strip()
        if not item.get('cover'):
            img = s2.select_one('meta[property="og:image"]') or s2.select_one('meta[name="twitter:image"]')
            if img and (img.get('content') or '').strip():
                item['cover'] = img.get('content').strip()
    except Exception:
        pass
    return item

def collect_baidu_news(keyword: str, cookie_override: str | None = None, limit: int = 10, pages: int = 1):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
        'Referer': 'https://www.baidu.com/',
    }
    cookie = cookie_override if cookie_override is not None else _get_cookie()
    if cookie:
        headers['Cookie'] = cookie
    items = []
    total_needed = max(1, pages) * max(1, limit)
    for page in range(max(1, pages)):
        params = {'wd': keyword, 'ie': 'utf-8', 'pn': page * limit}
        _respect_rate_limit()
        resp = requests.get('https://www.baidu.com/s', params=params, headers=headers, timeout=10)
        soup = BeautifulSoup(resp.text, 'html.parser')
        for box in soup.select('#content_left .result, #content_left .c-container'):
            a = box.select_one('h3 a') or box.select_one('a')
            title = a.get_text(strip=True) if a else ''
            url = a.get('href') if a else ''
            summary_el = box.select_one('.c-abstract, .c-summary, .abstract, .summary, .content__text, .news-summary')
            summary = summary_el.get_text(' ', strip=True) if summary_el else ''
            img_el = box.select_one('img')
            cover = img_el.get('src') if img_el else ''
            final_url = _resolve_url(url, headers)
            source = ''
            try:
                source = urlparse(final_url).netloc
            except Exception:
                source = ''
            candidate = {
                'title': title,
                'summary': summary,
                'cover': cover,
                'url': final_url,
                'source': source if source else 'unknown',
            }
            candidate = _enrich_item(candidate, headers)
            if not _is_dirty(candidate):
                items.append(candidate)
                if len(items) >= total_needed:
                    break
    return items

def collect_baidu_news_stream(keyword: str, cookie_override: str | None = None, limit: int = 10, pages: int = 1):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
        'Referer': 'https://www.baidu.com/',
    }
    cookie = cookie_override if cookie_override is not None else _get_cookie()
    if cookie:
        headers['Cookie'] = cookie
    total_needed = max(1, pages) * max(1, limit)
    count = 0
    for page in range(max(1, pages)):
        params = {'wd': keyword, 'ie': 'utf-8', 'pn': page * limit}
        _respect_rate_limit()
        resp = requests.get('https://www.baidu.com/s', params=params, headers=headers, timeout=10)
        soup = BeautifulSoup(resp.text, 'html.parser')
        for box in soup.select('#content_left .result, #content_left .c-container'):
            a = box.select_one('h3 a') or box.select_one('a')
            title = a.get_text(strip=True) if a else ''
            url = a.get('href') if a else ''
            summary_el = box.select_one('.c-abstract, .abstract, .summary, .content__text, .news-summary')
            summary = summary_el.get_text(' ', strip=True) if summary_el else ''
            img_el = box.select_one('img')
            cover = img_el.get('src') if img_el else ''
            final_url = _resolve_url(url, headers)
            source = ''
            try:
                source = urlparse(final_url).netloc
            except Exception:
                source = ''
            candidate = {
                'title': title,
                'summary': summary,
                'cover': cover,
                'url': final_url,
                'source': source if source else 'unknown',
            }
            # Enrich missing fields before filtering
            candidate = _enrich_item(candidate, headers)
            if _is_dirty(candidate):
                continue
            count += 1
            yield {'index': count, 'item': candidate}
            if count >= total_needed:
                break

def deep_collect_from_url(url: str, headers_override: dict | None = None):
    headers = headers_override or {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Connection': 'keep-alive',
    }
    def _fetch_rules(u: str):
        try:
            host = urlparse(u).netloc
        except Exception:
            host = ''
        if not host:
            return {'host':'', 'rules': []}
        db_path = current_app.config['DATABASE']
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute('SELECT site, title_xpath, content_xpath, request_headers FROM crawl_rules WHERE site = ? ORDER BY updated_at DESC, id DESC', (host,))
        rows = cur.fetchall()
        cur.execute('SELECT r.site, r.title_xpath, r.content_xpath, r.request_headers FROM crawl_rule_bindings b JOIN crawl_rules r ON b.rule_id = r.id WHERE b.host = ? ORDER BY r.updated_at DESC, r.id DESC', (host,))
        rows2 = cur.fetchall()
        conn.close()
        merged = []
        for r in rows + rows2:
            merged.append({'site': r[0] or host, 'title_xpath': r[1] or '', 'content_xpath': r[2] or '', 'request_headers': r[3] or ''})
        return {'host': host, 'rules': merged}
    def _xpath_to_css(xp: str) -> str:
        s = xp.strip()
        if not s:
            return ''
        s = s.replace('//', ' ').replace('/', ' > ')
        s = s.replace('[@id="', '#').replace('"]', '')
        s = s.replace('[@class="', '.').replace('"]', '')
        return ' '.join([p for p in s.split() if p])
    try:
        rulepack = _fetch_rules(url)
        rules = rulepack.get('rules') or []
        if rules:
            try:
                # 合并所有规则覆盖的请求头
                for rjtext in [r.get('request_headers') for r in rules if r.get('request_headers')]:
                    try:
                        rj = json.loads(rjtext)
                        if isinstance(rj, dict):
                            headers.update({str(k): str(v) for k, v in rj.items()})
                    except Exception:
                        continue
            except Exception:
                pass
        _respect_rate_limit()
        r = requests.get(url, headers=headers, timeout=10)
        def _to_html(resp):
            try:
                enc = (resp.encoding or '').lower()
            except Exception:
                enc = ''
            if not enc or enc in ('iso-8859-1','ascii'):
                try:
                    dammit = UnicodeDammit(resp.content, ["utf-8","gbk","gb2312","big5","gb18030"])
                    return dammit.unicode_markup or resp.text
                except Exception:
                    return resp.text
            try:
                return resp.content.decode(enc, errors='ignore')
            except Exception:
                try:
                    dammit = UnicodeDammit(resp.content, ["utf-8","gbk","gb2312","big5","gb18030"])
                    return dammit.unicode_markup or resp.text
                except Exception:
                    return resp.text
        s = BeautifulSoup(_to_html(r), 'html.parser')
        content_el = None
        title_text = ''
        matched_title_css = ''
        matched_content_css = ''
        # Try rules in order
        for rule in rules:
            cxp = _xpath_to_css(rule.get('content_xpath') or '')
            txp = _xpath_to_css(rule.get('title_xpath') or '')
            if txp:
                tnode = s.select_one(txp)
                if tnode:
                    title_text = tnode.get_text(' ', strip=True)
                    matched_title_css = txp
            if cxp:
                found = s.select(cxp)
                if found:
                    content_text = '\n'.join([el.get_text('\n', strip=True) for el in found])
                    matched_content_css = cxp
                    desc = s.select_one('meta[name="description"]') or s.select_one('meta[property="og:description"]') or s.select_one('meta[name="twitter:description"]')
                    deep_summary = (desc.get('content').strip() if desc and desc.get('content') else '')
                    img = s.select_one('meta[property="og:image"]') or s.select_one('meta[name="twitter:image"]')
                    deep_cover = (img.get('content').strip() if img and img.get('content') else '')
                    return {
                        'deep_title': title_text,
                        'deep_summary': deep_summary,
                        'deep_cover': deep_cover,
                        'deep_content': content_text
                    }
        # Fallback selectors
        fallback_selectors = ['article', '.article', '.content', '.article-content', '.article__content', '#content', '.post', '.news-content']
        for sel in fallback_selectors:
            content_el = s.select_one(sel)
            if content_el:
                matched_content_css = sel
                break
        content_text = ''
        if content_el:
            content_text = content_el.get_text('\n', strip=True)
        # Title fallback
        if not title_text:
            tnode = s.select_one('h1') or s.select_one('title')
            if tnode:
                title_text = tnode.get_text(' ', strip=True)
                matched_title_css = matched_title_css or ('h1' if tnode.name.lower() == 'h1' else 'title')
        desc = s.select_one('meta[name="description"]') or s.select_one('meta[property="og:description"]') or s.select_one('meta[name="twitter:description"]')
        deep_summary = (desc.get('content').strip() if desc and desc.get('content') else '')
        img = s.select_one('meta[property="og:image"]') or s.select_one('meta[name="twitter:image"]')
        deep_cover = (img.get('content').strip() if img and img.get('content') else '')
        # If a rule exists but content selector failed, and a fallback matched, auto update rule
        try:
            if rules and matched_content_css:
                db_path = current_app.config['DATABASE']
                conn2 = sqlite3.connect(db_path)
                cur2 = conn2.cursor()
                try:
                    # Update the most recent rule for this host
                    host = rulepack.get('host') or ''
                    cur2.execute('UPDATE crawl_rules SET content_xpath = ?, title_xpath = CASE WHEN ? != "" THEN ? ELSE title_xpath END, updated_at = datetime("now") WHERE site = ?', (matched_content_css, matched_title_css, matched_title_css, host))
                    conn2.commit()
                except Exception:
                    pass
                conn2.close()
        except Exception:
            pass
        return {
            'deep_title': title_text,
            'deep_summary': deep_summary,
            'deep_cover': deep_cover,
            'deep_content': content_text
        }
    except Exception:
        return {'deep_summary': '', 'deep_cover': '', 'deep_content': ''}

def collect_xinhua_sichuan(limit: int = 20, keyword: str | None = None):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Connection': 'keep-alive',
        'Referer': 'https://sc.news.cn/',
    }
    _respect_rate_limit()
    try:
        r = requests.get('https://sc.news.cn/scyw.htm', headers=headers, timeout=8)
    except Exception:
        r = requests.get('http://sc.news.cn/scyw.htm', headers=headers, timeout=8)
    def _to_html(resp):
        try:
            enc = (resp.encoding or '').lower()
        except Exception:
            enc = ''
        if not enc or enc in ('iso-8859-1','ascii'):
            try:
                dammit = UnicodeDammit(resp.content, ["utf-8","gbk","gb2312","big5","gb18030"])
                return dammit.unicode_markup or resp.text
            except Exception:
                return resp.text
        try:
            return resp.content.decode(enc, errors='ignore')
        except Exception:
            try:
                dammit = UnicodeDammit(resp.content, ["utf-8","gbk","gb2312","big5","gb18030"])
                return dammit.unicode_markup or resp.text
            except Exception:
                return resp.text
    s = BeautifulSoup(_to_html(r), 'html.parser')
    items = []
    seen = set()
    for a in s.select('a'):
        href = a.get('href') or ''
        text = a.get_text(strip=True)
        if not href or not text:
            continue
        if not href.startswith('http'):
            href = urljoin('https://sc.news.cn/scyw.htm', href)
        if 'news.cn' not in href:
            continue
        if href in seen:
            continue
        seen.add(href)
        title = text
        img_el = a.select_one('img')
        cover = img_el.get('src') if img_el else ''
        summary = ''
        parent = a.parent
        if parent:
            p = parent.find('p')
            if p:
                summary = p.get_text(' ', strip=True)
        try:
            source = urlparse(href).netloc
        except Exception:
            source = 'news.cn'
        candidate = {
            'title': title,
            'summary': summary,
            'cover': cover,
            'url': href,
            'source': source if source else 'news.cn',
        }
        if not candidate.get('summary') or not candidate.get('cover'):
            candidate = _enrich_item(candidate, headers)
        if _is_dirty(candidate):
            continue
        items.append(candidate)
        if len(items) >= limit:
            break
    if keyword:
        kw = keyword.strip()
        if kw:
            items = [it for it in items if (kw in (it.get('title') or '')) or (kw in (it.get('summary') or ''))]
    if not items and keyword:
        try:
            fallback = collect_baidu_news(keyword, limit=limit, pages=1)
            items = [it for it in fallback if 'news.cn' in (it.get('source') or '') or 'xinhuanet' in (it.get('source') or '')]
        except Exception:
            pass
    return items

def collect_baidu_portal(limit: int = 20, keyword: str | None = None):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Connection': 'keep-alive',
        'Referer': 'https://news.baidu.com/',
    }
    cookie = _get_cookie()
    if cookie:
        headers['Cookie'] = cookie
    urls = [
        'https://news.baidu.com/',
        'https://news.baidu.com/guonei',
        'https://news.baidu.com/guoji',
        'https://news.baidu.com/finance',
        'https://news.baidu.com/tech',
        'https://news.baidu.com/internet',
        'https://news.baidu.com/mil',
        'https://news.baidu.com/ent',
        'https://news.baidu.com/sports',
    ]
    items = []
    seen = set()
    kw = (keyword or '').strip()
    for page_url in urls:
        if len(items) >= limit:
            break
        _respect_rate_limit()
        try:
            r = requests.get(page_url, headers=headers, timeout=10)
        except Exception:
            r = requests.get(page_url.replace('https://','http://'), headers=headers, timeout=10)
        def _to_html(resp):
            try:
                enc = (resp.encoding or '').lower()
            except Exception:
                enc = ''
            if not enc or enc in ('iso-8859-1','ascii'):
                try:
                    dammit = UnicodeDammit(resp.content, ["utf-8","gbk","gb2312","big5","gb18030"])
                    return dammit.unicode_markup or resp.text
                except Exception:
                    return resp.text
            try:
                return resp.content.decode(enc, errors='ignore')
            except Exception:
                try:
                    dammit = UnicodeDammit(resp.content, ["utf-8","gbk","gb2312","big5","gb18030"])
                    return dammit.unicode_markup or resp.text
                except Exception:
                    return resp.text
        s = BeautifulSoup(_to_html(r), 'html.parser')
        selectors = ['#pane-news a', '.hotnews a', '.news-item a', '.news-title a', '.ulist a', '.list a', '.col-news a', '.col-focus a', 'a']
        for sel in selectors:
            if len(items) >= limit:
                break
            for a in s.select(sel):
                href = a.get('href') or ''
                title = a.get_text(strip=True)
                if not href or not title:
                    continue
                if href.startswith('/'):
                    href = urljoin(page_url, href)
                if href.startswith('javascript'):
                    continue
                final_url = _resolve_url(href, headers)
                try:
                    host = urlparse(final_url).netloc
                except Exception:
                    host = ''
                if not host:
                    continue
                # 排除站内导航链接，仅保留详情页或外部来源
                if 'news.baidu.com' in host:
                    continue
                key = final_url
                if key in seen:
                    continue
                if kw and (kw not in title):
                    continue
                seen.add(key)
                it = {
                    'title': title,
                    'summary': '',
                    'cover': '',
                    'url': final_url,
                    'source': host,
                }
                it = _enrich_item(it, headers)
                items.append(it)
                if len(items) >= limit:
                    break
    if not items and kw:
        try:
            # 回退到新闻搜索，保证至少有结果
            items = collect_baidu_news(kw, limit=limit, pages=1)
        except Exception:
            pass
    return items
