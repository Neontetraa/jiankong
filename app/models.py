from flask_login import UserMixin
import sqlite3
from flask import current_app

class User(UserMixin):
    def __init__(self, id, username, role):
        self.id = id
        self.username = username
        self.role = role

    @staticmethod
    def get(user_id):
        db_path = current_app.config['DATABASE']
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("SELECT id, username, role FROM users WHERE id = ?", (user_id,))
        user_data = cur.fetchone()
        conn.close()
        if not user_data:
            return None
        return User(id=user_data[0], username=user_data[1], role=user_data[2])

    @staticmethod
    def get_by_username(username):
        db_path = current_app.config['DATABASE']
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("SELECT id, username, role, password_hash FROM users WHERE username = ?", (username,))
        user_data = cur.fetchone()
        conn.close()
        return user_data  # Returns tuple or None
