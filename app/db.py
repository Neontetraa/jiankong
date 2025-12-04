import sqlite3
import os
from datetime import datetime
from werkzeug.security import generate_password_hash

def init_db(db_path: str):
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    
    # Create users table with password_hash and role
    cur.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            username TEXT UNIQUE NOT NULL, 
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            created_at TEXT
        )
    ''')

    # Create system_settings table
    cur.execute('''
        CREATE TABLE IF NOT EXISTS system_settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    ''')

    conn.commit()

    # Migrate existing users table to include password_hash and role if missing
    cur.execute('PRAGMA table_info(users)')
    cols = [row[1] for row in cur.fetchall()]
    if 'password_hash' not in cols:
        cur.execute("ALTER TABLE users ADD COLUMN password_hash TEXT NOT NULL DEFAULT ''")
    if 'role' not in cols:
        cur.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")
    conn.commit()

    # Initialize default admin if not exists
    cur.execute('SELECT COUNT(1) FROM users WHERE username = ?', ('admin',))
    count = cur.fetchone()[0]
    if count == 0:
        # Default password for admin is 'admin123'
        password_hash = generate_password_hash('admin123')
        cur.execute(
            'INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)', 
            ('admin', password_hash, 'admin', datetime.utcnow().isoformat())
        )
        conn.commit()
        print("Initialized default admin user (password: admin123)")
    else:
        # Ensure existing admin has password_hash and admin role
        cur.execute('SELECT password_hash, role FROM users WHERE username = ?', ('admin',))
        row = cur.fetchone()
        if row:
            ph, r = row
            update_needed = False
            if not ph:
                ph = generate_password_hash('admin123')
                update_needed = True
            if r != 'admin':
                r = 'admin'
                update_needed = True
            if update_needed:
                cur.execute('UPDATE users SET password_hash = ?, role = ? WHERE username = ?', (ph, r, 'admin'))
                conn.commit()

    # Initialize default normal user Neon
    cur.execute('SELECT COUNT(1) FROM users WHERE username = ?', ('Neon',))
    neon_count = cur.fetchone()[0]
    if neon_count == 0:
        neon_password_hash = generate_password_hash('123')
        cur.execute(
            'INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)',
            ('Neon', neon_password_hash, 'user', datetime.utcnow().isoformat())
        )
        conn.commit()

    # Initialize default admin user gm
    cur.execute('SELECT COUNT(1) FROM users WHERE username = ?', ('gm',))
    gm_count = cur.fetchone()[0]
    if gm_count == 0:
        gm_password_hash = generate_password_hash('123')
        cur.execute(
            'INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)',
            ('gm', gm_password_hash, 'admin', datetime.utcnow().isoformat())
        )
        conn.commit()
    else:
        # Ensure gm is admin with password
        cur.execute('SELECT password_hash, role FROM users WHERE username = ?', ('gm',))
        row = cur.fetchone()
        if row:
            ph, r = row
            update_needed = False
            if not ph:
                ph = generate_password_hash('123')
                update_needed = True
            if r != 'admin':
                r = 'admin'
                update_needed = True
            if update_needed:
                cur.execute('UPDATE users SET password_hash = ?, role = ? WHERE username = ?', (ph, r, 'gm'))
                conn.commit()
    
    # Initialize default settings
    cur.execute("INSERT OR IGNORE INTO system_settings (key, value) VALUES ('app_name', '政企智能舆情分析报告生成智能体应用系统')")
    cur.execute("INSERT OR IGNORE INTO system_settings (key, value) VALUES ('logo_url', '')")
    conn.commit()

    # Create reports table
    cur.execute('''
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            summary TEXT,
            cover TEXT,
            source_url TEXT,
            source TEXT,
            keyword TEXT,
            deep_collected INTEGER DEFAULT 0,
            deep_summary TEXT,
            deep_cover TEXT,
            deep_content TEXT,
            created_at TEXT
        )
    ''')
    conn.commit()

    # Migrate reports table to ensure deep fields exist
    cur.execute('PRAGMA table_info(reports)')
    rcols = [row[1] for row in cur.fetchall()]
    if 'deep_collected' not in rcols:
        cur.execute("ALTER TABLE reports ADD COLUMN deep_collected INTEGER DEFAULT 0")
    if 'deep_summary' not in rcols:
        cur.execute("ALTER TABLE reports ADD COLUMN deep_summary TEXT")
    if 'deep_cover' not in rcols:
        cur.execute("ALTER TABLE reports ADD COLUMN deep_cover TEXT")
    if 'deep_content' not in rcols:
        cur.execute("ALTER TABLE reports ADD COLUMN deep_content TEXT")
    conn.commit()

    conn.close()
