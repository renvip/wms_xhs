"""
管理后台 API 路由

仅限管理员访问（admin_required），包含：
- 套餐管理：CRUD，价格随时可调
- 礼品卡：批量生成、列表、导出 CSV（对接发卡平台）
- 用户列表
"""

import csv
import io
import secrets
import uuid
from datetime import datetime

from flask import Blueprint, request, jsonify, Response
from werkzeug.security import generate_password_hash
from backend.database import db
from backend.models import User, Plan, GiftCode, Transaction
from .utils import admin_required


def create_admin_blueprint():
    admin_bp = Blueprint('admin', __name__)

    # ==================== 套餐管理 ====================

    @admin_bp.route('/plans', methods=['GET'])
    @admin_required
    def list_plans():
        plans = Plan.query.order_by(Plan.sort_order.asc(), Plan.id.asc()).all()
        return jsonify({"success": True, "plans": [_plan_to_dict(p) for p in plans]}), 200

    @admin_bp.route('/plans', methods=['POST'])
    @admin_required
    def create_plan():
        """
        新建套餐。

        金额单位：分（integer）—— SUBSCRIPTION 的 value 为天数，BALANCE 的 value/price 为分；
        前端表单以元输入，提交前 ×100。
        """
        data = request.get_json() or {}
        name = (data.get('name') or '').strip()
        plan_type = data.get('type')
        price = data.get('price')
        value = data.get('value')

        if not name or plan_type not in ('SUBSCRIPTION', 'BALANCE'):
            return jsonify({"success": False, "error": "参数错误：需要 name 和合法的 type"}), 400

        try:
            price, value = int(price), int(value)
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "价格与面值必须为整数（分/天）"}), 400
        if price <= 0 or value <= 0:
            return jsonify({"success": False, "error": "价格与面值必须大于 0"}), 400

        plan = Plan(
            name=name,
            type=plan_type,
            price=price,
            value=value,
            active=bool(data.get('active', True)),
            sort_order=int(data.get('sort_order', 0)),
        )
        db.session.add(plan)
        db.session.commit()
        return jsonify({"success": True, "plan": _plan_to_dict(plan)}), 201

    @admin_bp.route('/plans/<int:plan_id>', methods=['PUT'])
    @admin_required
    def update_plan(plan_id: int):
        """更新套餐（金额单位：分 / 天，integer）"""
        plan = Plan.query.get(plan_id)
        if not plan:
            return jsonify({"success": False, "error": "套餐不存在"}), 404

        data = request.get_json() or {}
        if 'name' in data:
            plan.name = (data['name'] or '').strip() or plan.name
        if 'type' in data:
            if data['type'] not in ('SUBSCRIPTION', 'BALANCE'):
                return jsonify({"success": False, "error": "type 不合法"}), 400
            plan.type = data['type']
        if 'price' in data:
            try:
                price = int(data['price'])
            except (TypeError, ValueError):
                return jsonify({"success": False, "error": "价格必须为整数（分）"}), 400
            if price <= 0:
                return jsonify({"success": False, "error": "价格必须大于 0"}), 400
            plan.price = price
        if 'value' in data:
            try:
                value = int(data['value'])
            except (TypeError, ValueError):
                return jsonify({"success": False, "error": "面值必须为整数（分/天）"}), 400
            if value <= 0:
                return jsonify({"success": False, "error": "面值必须大于 0"}), 400
            plan.value = value
        if 'active' in data:
            plan.active = bool(data['active'])
        if 'sort_order' in data:
            plan.sort_order = int(data['sort_order'])

        db.session.commit()
        return jsonify({"success": True, "plan": _plan_to_dict(plan)}), 200

    @admin_bp.route('/plans/<int:plan_id>', methods=['DELETE'])
    @admin_required
    def delete_plan(plan_id: int):
        plan = Plan.query.get(plan_id)
        if not plan:
            return jsonify({"success": False, "error": "套餐不存在"}), 404
        db.session.delete(plan)
        db.session.commit()
        return jsonify({"success": True}), 200

    # ==================== 礼品卡管理 ====================

    @admin_bp.route('/cards/generate', methods=['POST'])
    @admin_required
    def generate_cards():
        """
        批量生成礼品卡

        请求体：
        - count: 生成数量（1-500，默认 1）
        - plan_id: 关联套餐（推荐，自动使用套餐类型/面值）
        - type: 手动指定类型 BALANCE / SUBSCRIPTION（未传 plan_id 时必填）
        - value: 手动指定面值（BALANCE 为分、SUBSCRIPTION 为天数；未传 plan_id 时必填）
        """
        data = request.get_json() or {}
        count = int(data.get('count', 1))
        if count < 1 or count > 500:
            return jsonify({"success": False, "error": "count 需在 1-500 之间"}), 400

        plan = None
        if data.get('plan_id'):
            plan = Plan.query.get(int(data['plan_id']))
            if not plan:
                return jsonify({"success": False, "error": "套餐不存在"}), 404
            card_type, value = plan.type, plan.value
        else:
            card_type, value = data.get('type'), data.get('value')
            try:
                value = int(value)
            except (TypeError, ValueError):
                value = 0
            if card_type not in ('BALANCE', 'SUBSCRIPTION') or value <= 0:
                return jsonify({"success": False, "error": "需要 plan_id 或合法的 type/value"}), 400

        batch_no = datetime.utcnow().strftime('%Y%m%d') + '-' + uuid.uuid4().hex[:8]
        codes = []
        for _ in range(count):
            code_str = secrets.token_hex(8).upper()
            gc = GiftCode(code=code_str, type=card_type, value=value, batch_no=batch_no)
            db.session.add(gc)
            codes.append(code_str)

        db.session.commit()
        return jsonify({
            "success": True,
            "batch_no": batch_no,
            "type": card_type,
            "value": value,
            "count": len(codes),
            "codes": codes,
        }), 201

    @admin_bp.route('/cards', methods=['GET'])
    @admin_required
    def list_cards():
        """礼品卡列表（分页 + 状态筛选 + 批次筛选）"""
        page = int(request.args.get('page', 1))
        page_size = min(int(request.args.get('page_size', 20)), 100)
        status = request.args.get('status')
        batch_no = request.args.get('batch_no')

        query = GiftCode.query
        if status:
            query = query.filter_by(status=status)
        if batch_no:
            query = query.filter_by(batch_no=batch_no)

        pagination = query.order_by(GiftCode.id.desc()).paginate(
            page=page, per_page=page_size, error_out=False
        )
        return jsonify({
            "success": True,
            "total": pagination.total,
            "page": page,
            "page_size": page_size,
            "cards": [_card_to_dict(c) for c in pagination.items],
        }), 200

    @admin_bp.route('/cards/export', methods=['GET'])
    @admin_required
    def export_cards():
        """
        导出礼品卡 CSV（对接发卡平台）

        默认导出指定批次（batch_no）中未使用的卡；
        不传 batch_no 时导出全部未使用的卡。
        """
        batch_no = request.args.get('batch_no')
        include_used = request.args.get('include_used') == 'true'

        query = GiftCode.query
        if batch_no:
            query = query.filter_by(batch_no=batch_no)
        if not include_used:
            query = query.filter_by(status='UNUSED')

        cards = query.order_by(GiftCode.id.asc()).all()

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(['code', 'type', 'value', 'status', 'batch_no', 'created_at'])
        for c in cards:
            writer.writerow([c.code, c.type, c.value, c.status, c.batch_no or '', c.created_at])

        filename = f"giftcards_{batch_no or 'all'}.csv"
        return Response(
            '\ufeff' + output.getvalue(),  # BOM 保证 Excel 打开不乱码
            mimetype='text/csv',
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )

    # ==================== 用户管理 ====================

    @admin_bp.route('/users', methods=['GET'])
    @admin_required
    def list_users():
        page = int(request.args.get('page', 1))
        page_size = min(int(request.args.get('page_size', 20)), 100)

        pagination = User.query.order_by(User.id.asc()).paginate(
            page=page, per_page=page_size, error_out=False
        )
        now = datetime.utcnow()
        return jsonify({
            "success": True,
            "total": pagination.total,
            "page": page,
            "page_size": page_size,
            "users": [{
                "id": u.id,
                "username": u.username,
                "balance": u.balance,
                "subscription_active": bool(u.subscription_end and u.subscription_end > now),
                "subscription_end": u.subscription_end,
                "is_admin": bool(u.is_admin),
                "created_at": u.created_at,
            } for u in pagination.items],
        }), 200

    @admin_bp.route('/users/<int:user_id>/reset_password', methods=['POST'])
    @admin_required
    def reset_user_password(user_id: int):
        """管理员重置用户密码（用户忘密码时的兜底手段）

        注意：已签发的 JWT 在到期前仍然有效（无状态 token）。
        如需立即踢出用户，未来可引入 token 版本号机制。
        """
        user = User.query.get(user_id)
        if not user:
            return jsonify({"success": False, "error": "用户不存在"}), 404

        data = request.get_json() or {}
        new_password = (data.get('new_password') or '').strip()
        if len(new_password) < 6:
            return jsonify({"success": False, "error": "新密码至少 6 位"}), 400

        user.password_hash = generate_password_hash(new_password)
        db.session.commit()
        return jsonify({"success": True, "msg": f"用户 [{user.username}] 密码已重置"}), 200

    return admin_bp


def _plan_to_dict(p: Plan) -> dict:
    # price/value 单位：分（BALANCE）或天（SUBSCRIPTION）
    return {
        "id": p.id,
        "name": p.name,
        "type": p.type,
        "price": p.price,
        "value": p.value,
        "active": bool(p.active),
        "sort_order": p.sort_order,
    }


def _card_to_dict(c: GiftCode) -> dict:
    return {
        "id": c.id,
        "code": c.code,
        "type": c.type,
        "value": c.value,
        "status": c.status,
        "batch_no": c.batch_no,
        "used_by_id": c.used_by_id,
        "used_at": c.used_at,
        "created_at": c.created_at,
    }
