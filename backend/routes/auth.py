from flask import Blueprint, request, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity
from backend.database import db
from backend.extensions import limiter
from backend.models import User
from backend.services import billing
from backend.routes.utils import mask_api_key
from datetime import timedelta

auth_bp = Blueprint('auth', __name__)

# 按客户端 IP 限流，防止注册滥发与密码暴力破解
REGISTER_LIMIT = "5 per minute"
LOGIN_LIMIT = "8 per minute"

# 用户级自定义服务商配置允许的字段白名单（结构与管理端 yaml provider 一致）
_PROVIDER_ALLOWED_FIELDS = (
    'type', 'api_key', 'base_url', 'model', 'endpoint_type',
    'high_concurrency', 'short_prompt', 'async_poll',
    'poll_timeout', 'image_size', 'size', 'quality', 'response_format',
)
_PROVIDER_TYPES = ('google_genai', 'google_gemini', 'openai_compatible', 'image_api')


def _sanitize_user_provider(data) -> dict | None | str:
    """
    校验并清洗用户提交的自定义服务商配置。

    返回值：
    - dict：合法配置（仅白名单字段）
    - None：显式清除（值为 null）
    - str：错误消息（校验失败）
    """
    if data is None:
        return None
    if not isinstance(data, dict):
        return "服务商配置必须是对象"

    ptype = (data.get('type') or '').strip()
    if ptype not in _PROVIDER_TYPES:
        return f"不支持的服务商类型: {ptype or '(空)'}"

    # api_key 编辑时允许留空（= 保留原值，由路由层处理）；base_url/model 必填
    for field in ('base_url', 'model'):
        value = data.get(field)
        if not (isinstance(value, str) and value.strip()):
            return f"缺少必填字段: {field}"

    cleaned = {}
    for field in _PROVIDER_ALLOWED_FIELDS:
        if field not in data:
            continue
        value = data[field]
        if isinstance(value, str):
            value = value.strip()
        cleaned[field] = value
    return cleaned


def _provider_for_response(config) -> dict | None:
    """用户级服务商配置脱敏：api_key 不回传，给 api_key_masked 与 has_api_key"""
    if not config:
        return None
    out = {k: v for k, v in config.items() if k != 'api_key'}
    key = config.get('api_key') or ''
    out['has_api_key'] = bool(key)
    if key:
        out['api_key_masked'] = mask_api_key(key)
    return out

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

        # 用户级自定义模型服务商（模型工厂）：完整配置保存/清除
        for field in ('custom_text_provider', 'custom_image_provider'):
            if field in data:
                cleaned = _sanitize_user_provider(data[field])
                if isinstance(cleaned, str):
                    return jsonify({"msg": cleaned}), 400
                # 编辑时 api_key 留空 = 保留已存值
                if isinstance(cleaned, dict) and not cleaned.get('api_key'):
                    existing = getattr(user, field) or {}
                    cleaned['api_key'] = existing.get('api_key') or ''
                    if not cleaned['api_key']:
                        return jsonify({"msg": "缺少必填字段: api_key"}), 400
                setattr(user, field, cleaned)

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
        # 自定义模型服务商（脱敏：api_key 不回传）
        "custom_text_provider": _provider_for_response(user.custom_text_provider),
        "custom_image_provider": _provider_for_response(user.custom_image_provider),
    }), 200
