from flask import Blueprint, request, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity
from backend.database import db
from backend.extensions import limiter
from backend.models import User
from backend.services import billing
from datetime import timedelta

auth_bp = Blueprint('auth', __name__)

# 按客户端 IP 限流，防止注册滥发与密码暴力破解
REGISTER_LIMIT = "5 per minute"
LOGIN_LIMIT = "8 per minute"

@auth_bp.route('/register', methods=['POST'])
@limiter.limit(REGISTER_LIMIT)
def register():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({"msg": "Username and password are required"}), 400

    if User.query.filter_by(username=username).first():
        return jsonify({"msg": "Username already exists"}), 409

    # Create new user
    hashed_password = generate_password_hash(password)
    new_user = User(username=username, password_hash=hashed_password)

    # 系统还没有管理员时，首个注册用户自动成为管理员
    if not User.query.filter_by(is_admin=True).first():
        new_user.is_admin = True

    db.session.add(new_user)
    db.session.commit()

    return jsonify({"msg": "User registered successfully"}), 201

@auth_bp.route('/login', methods=['POST'])
@limiter.limit(LOGIN_LIMIT)
def login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    user = User.query.filter_by(username=username).first()

    if not user or not check_password_hash(user.password_hash, password):
        return jsonify({"msg": "Bad username or password"}), 401

    access_token = create_access_token(identity=str(user.id), expires_delta=timedelta(days=7))
    return jsonify(
        access_token=access_token,
        user={
            "id": user.id,
            "username": user.username,
            "balance": user.balance,
            "is_admin": bool(user.is_admin),
        },
    ), 200

@auth_bp.route('/me', methods=['GET', 'PUT'])
@jwt_required()
def me():
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    
    if not user:
        return jsonify({"msg": "User not found"}), 404

    if request.method == 'PUT':
        data = request.get_json()
        if 'custom_api_key_text' in data:
            user.custom_api_key_text = data['custom_api_key_text']
        if 'custom_api_key_image' in data:
            user.custom_api_key_image = data['custom_api_key_image']
        
        db.session.commit()
        return jsonify({"msg": "Profile updated"}), 200

    # 订阅每日生图额度（前端「我的账户」展示今日剩余）；仅订阅有效时有意义
    today = billing._beijing_today()
    daily_used = user.daily_images_used if user.daily_usage_date == today else 0

    return jsonify({
        "id": user.id,
        "username": user.username,
        "balance": user.balance,
        "subscription_end": user.subscription_end,
        "is_admin": bool(user.is_admin),
        "daily_quota": {
            "used": daily_used,
            "limit": billing.SUBSCRIPTION_DAILY_LIMIT,
        },
        "custom_api_key_text": user.custom_api_key_text,
        "custom_api_key_image": user.custom_api_key_image
    }), 200
