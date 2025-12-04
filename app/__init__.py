from flask import Flask
from .routes import bp as main_bp
from .auth import bp as auth_bp
from .admin import bp as admin_bp
from .db import init_db
from flask_login import LoginManager
from .models import User
import os
import sqlite3
import logging

def create_app():
    app = Flask(__name__, static_folder=os.path.join(os.getcwd(), 'static'), template_folder=os.path.join(os.getcwd(), 'templates'))
    app.secret_key = 'your_secret_key_here'  # Should be in .env in production
    
    db_path = os.path.join(os.getcwd(), 'migrations', 'app.db')
    init_db(db_path)
    app.config['DATABASE'] = db_path
    
    # Initialize Flask-Login
    login_manager = LoginManager()
    login_manager.login_view = 'auth.login'
    login_manager.init_app(app)
    
    @login_manager.user_loader
    def load_user(user_id):
        return User.get(user_id)

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    app.logger.setLevel(logging.INFO)
    
    @app.context_processor
    def inject_settings():
        db_path = app.config['DATABASE']
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("SELECT value FROM system_settings WHERE key='app_name'")
        row1 = cur.fetchone()
        cur.execute("SELECT value FROM system_settings WHERE key='logo_url'")
        row2 = cur.fetchone()
        conn.close()
        return {
            'app_name': row1[0] if row1 else '政企智能舆情分析报告生成智能体应用系统',
            'logo_url': row2[0] if row2 else ''
        }
    return app
