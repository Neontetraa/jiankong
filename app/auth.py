from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required
from werkzeug.security import check_password_hash
from app.models import User

bp = Blueprint('auth', __name__)

@bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user_data = User.get_by_username(username)
        
        if user_data and check_password_hash(user_data[3], password):
            user = User(id=user_data[0], username=user_data[1], role=user_data[2])
            remember = request.form.get('remember') == 'on'
            login_user(user, remember=remember)
            return redirect(url_for('main.index'))
        
        flash('用户名或密码错误', 'error')

    return render_template('login.html')

@bp.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('auth.login'))
