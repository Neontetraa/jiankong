import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse
from urllib.parse import urljoin
import sqlite3
from flask import current_app
import time
import threading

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
        s2 = BeautifulSoup(r2.text, 'html.parser')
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
    try:
        _respect_rate_limit()
        r = requests.get(url, headers=headers, timeout=10)
        s = BeautifulSoup(r.text, 'html.parser')
        content_el = s.select_one('article, .article, .content, .article-content, .article__content, #content, .post, .news-content')
        content_text = ''
        if content_el:
            content_text = content_el.get_text('\n', strip=True)
        desc = s.select_one('meta[name="description"]') or s.select_one('meta[property="og:description"]') or s.select_one('meta[name="twitter:description"]')
        deep_summary = (desc.get('content').strip() if desc and desc.get('content') else '')
        img = s.select_one('meta[property="og:image"]') or s.select_one('meta[name="twitter:image"]')
        deep_cover = (img.get('content').strip() if img and img.get('content') else '')
        return {
            'deep_summary': deep_summary,
            'deep_cover': deep_cover,
            'deep_content': content_text
        }
    except Exception:
        return {'deep_summary': '', 'deep_cover': '', 'deep_content': ''}

def collect_xinhua_sichuan(limit: int = 20):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Connection': 'keep-alive',
        'Referer': 'http://sc.news.cn/',
    }
    _respect_rate_limit()
    r = requests.get('http://sc.news.cn/scyw.htm', headers=headers, timeout=10)
    s = BeautifulSoup(r.text, 'html.parser')
    items = []
    seen = set()
    for a in s.select('a'):
        href = a.get('href') or ''
        text = a.get_text(strip=True)
        if not href or not text:
            continue
        if not href.startswith('http'):
            href = urljoin('http://sc.news.cn/scyw.htm', href)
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
    return items
