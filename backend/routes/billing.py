from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from backend.database import db
from backend.extensions import limiter
from backend.models import User, GiftCode, Transaction, Plan
from backend.services.billing import fen_to_yuan_str
from datetime import datetime, timedelta

billing_bp = Blueprint('billing', __name__)

@billing_bp.route('/plans', methods=['GET'])
def list_plans():
    """公开接口：当前上架的套餐（前台展示价格用）

    金额单位：分（integer），前端展示时 /100 转元
    """
    plans = Plan.query.filter_by(active=True).order_by(
        Plan.sort_order.asc(), Plan.id.asc()
    ).all()
    return jsonify({
        "success": True,
        "plans": [{
            "id": p.id,
            "name": p.name,
            "type": p.type,
            "price": p.price,
            "value": p.value,
        } for p in plans],
    }), 200

@billing_bp.route('/cards/redeem', methods=['POST'])
@jwt_required()
@limiter.limit("3 per minute")  # 兑换码可被穷举，按 IP 限流
def redeem_card():
    user_id = int(get_jwt_identity())
    data = request.get_json()
    code_str = data.get('code')

    if not code_str:
        return jsonify({"msg": "Code is required"}), 400

    # Find the code
    gift_code = GiftCode.query.filter_by(code=code_str, status='UNUSED').first()
    if not gift_code:
        return jsonify({"msg": "Invalid or used code"}), 404

    user = User.query.get(user_id)
    
    # Apply code
    if gift_code.type == 'BALANCE':
        user.balance += gift_code.value  # 分 + 分
        msg = f"兑换成功，到账 ¥{fen_to_yuan_str(gift_code.value)}"
    elif gift_code.type == 'SUBSCRIPTION':
        # 已订阅则在到期时间上顺延，否则从现在起算
        now = datetime.utcnow()
        if user.subscription_end and user.subscription_end > now:
            user.subscription_end += timedelta(days=gift_code.value)
        else:
            user.subscription_end = now + timedelta(days=gift_code.value)
        msg = f"兑换成功，订阅已延长 {gift_code.value} 天"
    else:
        return jsonify({"msg": "Unknown code type"}), 500

    # Mark as used
    gift_code.status = 'USED'
    gift_code.used_by_id = user.id
    gift_code.used_at = datetime.utcnow()

    # Record transaction
    txn = Transaction(
        user_id=user.id,
        amount=gift_code.value if gift_code.type == 'BALANCE' else 0, # Subscription value isn't balance
        description=f"Redeemed {gift_code.type}: {code_str}"
    )
    
    db.session.add(txn)
    db.session.commit()

    return jsonify({"msg": msg, "balance": user.balance, "subscription_end": user.subscription_end}), 200

@billing_bp.route('/transactions', methods=['GET'])
@jwt_required()
def get_transactions():
    user_id = int(get_jwt_identity())
    txns = Transaction.query.filter_by(user_id=user_id).order_by(Transaction.created_at.desc()).limit(50).all()

    # amount 单位：分（integer），负数扣费、正数充值/退款
    return jsonify([{
        "id": t.id,
        "amount": t.amount,
        "description": t.description,
        "created_at": t.created_at
    } for t in txns]), 200
