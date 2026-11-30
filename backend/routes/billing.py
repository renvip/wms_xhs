from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from backend.database import db
from backend.models import User, GiftCode, Transaction, Plan
from datetime import datetime, timedelta

billing_bp = Blueprint('billing', __name__)

@billing_bp.route('/plans', methods=['GET'])
def list_plans():
    """公开接口：当前上架的套餐（前台展示价格用）"""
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
        user.balance += gift_code.value
        msg = f"Recharged {gift_code.value} balance"
    elif gift_code.type == 'SUBSCRIPTION':
        # If already subscribed, extend time?
        now = datetime.utcnow()
        if user.subscription_end and user.subscription_end > now:
            user.subscription_end += timedelta(days=gift_code.value)
        else:
            user.subscription_end = now + timedelta(days=gift_code.value)
        msg = f"Extended subscription by {gift_code.value} days"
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

    return jsonify([{
        "id": t.id,
        "amount": t.amount,
        "description": t.description,
        "created_at": t.created_at
    } for t in txns]), 200
