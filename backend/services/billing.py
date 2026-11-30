"""
计费服务

集中管理按量计费逻辑：
- IMAGE_UNIT_PRICE：平台 Key 生成图片的单价（元/张）
- charge_for_images：按量扣费（余额不足返回失败）
- refund_images：失败退款
- is_subscribed：订阅是否有效（订阅用户用平台 Key 不计费）
"""

import logging
from datetime import datetime

from flask import current_app

from backend.database import db
from backend.models import User, Transaction

logger = logging.getLogger(__name__)

# 平台按量计费单价（元/张），前端设置页展示的计费说明需与此保持一致
IMAGE_UNIT_PRICE = 0.4


def is_subscribed(user: User) -> bool:
    """订阅是否仍在有效期内"""
    return bool(user.subscription_end and user.subscription_end > datetime.utcnow())


def charge_for_images(user_id: int, count: int, description: str) -> tuple:
    """
    按量扣费

    Args:
        user_id: 用户 ID
        count: 图片张数
        description: 交易描述

    Returns:
        (success, error_msg, charged_amount)
        - 成功扣费: (True, None, cost)
        - 余额不足等: (False, 错误信息, 0.0)
    """
    cost = round(count * IMAGE_UNIT_PRICE, 2)

    with current_app.app_context():
        user = db.session.get(User, user_id)
        if not user:
            return False, "用户不存在", 0.0

        if user.balance < cost:
            msg = (
                f"余额不足：本次需 ¥{cost:.2f}，当前余额 ¥{user.balance:.2f}。\n"
                f"请到「系统设置 → 我的账户」兑换礼品卡充值，或在设置中填写自己的图片 API Key（免费）。"
            )
            logger.warning(f"扣费失败: user={user.username} 需 ¥{cost} 余额 ¥{user.balance}")
            return False, msg, 0.0

        user.balance -= cost
        db.session.add(Transaction(user_id=user_id, amount=-cost, description=description))
        db.session.commit()
        logger.info(f"扣费成功: user={user.username} -¥{cost} ({description})")
        return True, None, cost


def refund_images(user_id: int, count: int, description: str):
    """
    失败退款（生成失败时按失败张数退回）

    可在请求上下文之外调用（如 SSE 流结束时），内部自带 app context。
    """
    if count <= 0:
        return

    amount = round(count * IMAGE_UNIT_PRICE, 2)

    with current_app.app_context():
        user = db.session.get(User, user_id)
        if not user:
            logger.error(f"退款失败: 用户 {user_id} 不存在 ({description})")
            return

        user.balance += amount
        db.session.add(Transaction(user_id=user_id, amount=amount, description=description))
        db.session.commit()
        logger.info(f"退款成功: user={user.username} +¥{amount} ({description})")
