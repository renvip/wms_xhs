"""
用户级自定义模型服务商路由（模型工厂）

- POST /api/user/providers/test：测试用户自己的服务商配置（文本/图片链路）。
  复用管理端 _test_provider_connection（纯函数式：type + config + purpose）。

与 /api/config/test（admin only）的区别：任何登录用户可测试自己的配置；
api_key 及其他字段缺省时从该用户已保存的配置补全（支持「测试已存配置」）。
"""

import logging
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from backend.database import db
from backend.models import User
from .config_routes import _test_provider_connection

logger = logging.getLogger(__name__)


def create_user_provider_blueprint():
    user_provider_bp = Blueprint('user_provider', __name__)

    @user_provider_bp.route('/user/providers/test', methods=['POST'])
    @jwt_required()
    def test_user_provider():
        """
        测试用户自定义服务商连接

        请求体：
        - purpose: 'text'（大纲文本链路）/ 'image'（真实生一张小图），默认 'image'
        - type/api_key/base_url/model/endpoint_type/async_poll/...：表单项，
          缺省字段自动从用户已保存的同用途配置补全
        """
        try:
            user = User.query.get(int(get_jwt_identity()))
            if not user:
                return jsonify({"success": False, "error": "用户不存在"}), 404

            data = request.get_json() or {}
            purpose = data.get('purpose') or 'image'
            saved = (user.custom_text_provider if purpose == 'text'
                     else user.custom_image_provider) or {}

            # 已存配置打底，请求体非空字段覆盖：兼容「弹窗测新表单」与「快速测已存配置」
            config = dict(saved)
            for key, value in data.items():
                if value not in (None, ''):
                    config[key] = value
            config.setdefault('async_poll', False)

            provider_type = config.get('type')
            if not provider_type:
                return jsonify({"success": False, "error": "缺少 type 参数"}), 400
            if not config.get('api_key'):
                return jsonify({"success": False, "error": "API Key 未配置"}), 400

            result = _test_provider_connection(provider_type, config, purpose=purpose)
            return jsonify(result), 200 if result['success'] else 400

        except Exception as e:
            logger.error(f"用户级服务商测试失败: {e}")
            return jsonify({"success": False, "error": str(e)}), 400

    return user_provider_bp
