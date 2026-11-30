"""
计费服务

集中管理按量计费逻辑：
- IMAGE_UNIT_PRICE：平台 Key 生成图片的单价（分/张）
- charge_for_images：按量扣费（余额不足返回失败）
- refund_images：失败退款
- is_subscribed：订阅是否有效（订阅用户用平台 Key 不计费）

金额约定：全链路使用整数「分」存储与计算，避免浮点精度问题；
对用户展示时由调用方 /100 转为元。
"""

import logging
import os
from datetime import datetime, timedelta, timezone

from flask import current_app
from sqlalchemy import text

from backend.database import db
from backend.models import User, Transaction

logger = logging.getLogger(__name__)

# 平台按量计费单价（分/张，即 ¥0.40），前端设置页展示的计费说明需与此保持一致
IMAGE_UNIT_PRICE = 40

# 订阅用户每日免费生图限额（张，发起即计含失败），北京时间 0 点重置；
# 0 表示不限制。可经环境变量 SUBSCRIPTION_DAILY_LIMIT 调整。
# 背景：订阅 9.9 元/月不限量会被恶意刷量导致 API 成本倒挂，必须设上限。
SUBSCRIPTION_DAILY_LIMIT = int(os.environ.get('SUBSCRIPTION_DAILY_LIMIT', '50'))

_CN_TZ = timezone(timedelta(hours=8))


def _beijing_today() -> str:
    """当前北京时间日期（YYYY-MM-DD），用于每日额度滚动重置"""
    return datetime.now(_CN_TZ).strftime('%Y-%m-%d')


def check_subscription_daily_quota(user: User, count: int) -> tuple:
    """
    订阅用户每日生图额度检查（发起生成前调用）。

    仅订阅用户的免费路径需要检查；按量用户受余额约束、自定义 Key 用户
    消耗自己的额度，均不检查。

    Returns:
        (ok, error_msg) — 超限时 error_msg 为面向用户的中文提示
    """
    limit = SUBSCRIPTION_DAILY_LIMIT
    if limit <= 0:
        return True, None

    today = _beijing_today()
    used = user.daily_images_used if user.daily_usage_date == today else 0
    remaining = limit - used

    if remaining <= 0:
        msg = (
            f"今日订阅免费额度已用完（每日 {limit} 张，北京时间 0 点重置）。\n"
            f"可在「系统设置」填写自己的图片 API Key 继续生成（不限量），"
            f"或使用余额按量计费（¥{fen_to_yuan_str(IMAGE_UNIT_PRICE)}/张）。"
        )
        logger.warning(f"订阅每日额度超限: user={user.username} used={used} limit={limit}")
        return False, msg

    if count > remaining:
        msg = (
            f"本次需生成 {count} 张，超过今日剩余额度（剩 {remaining} 张，每日 {limit} 张）。\n"
            f"请减少页数，或填写自己的图片 API Key（不限量）。"
        )
        logger.warning(f"订阅每日额度不足: user={user.username} 需 {count} 剩 {remaining}")
        return False, msg

    return True, None


def consume_subscription_quota(user_id: int, count: int):
    """
    累计订阅用户当日生图用量（发起即计，失败也计——第三方 API 调用成本已发生）。

    原子 SQL：日期不匹配时直接重置为本次用量（相当于滚动归零），
    避免并发请求下读-改-写的竞态。
    """
    today = _beijing_today()
    db.session.execute(text(
        "UPDATE users SET "
        "daily_usage_date = :today, "
        "daily_images_used = CASE WHEN daily_usage_date = :today "
        "THEN COALESCE(daily_images_used, 0) + :count ELSE :count END "
        "WHERE id = :uid"
    ), {"today": today, "count": count, "uid": user_id})
    db.session.commit()


def refund_subscription_quota(user_id: int, count: int):
    """
    退还订阅当日生图额度（SSE 中断/失败退款时调用），下限 0。

    仅扣减今日计数器；若日期已滚动重置，最多减到 0，无副作用。
    """
    if count <= 0:
        return
    db.session.execute(text(
        "UPDATE users SET "
        "daily_images_used = MAX(COALESCE(daily_images_used, 0) - :count, 0) "
        "WHERE id = :uid"
    ), {"count": count, "uid": user_id})
    db.session.commit()


def fen_to_yuan_str(amount: int) -> str:
    """分转元，用于日志与用户提示（如 880 -> '8.80'）"""
    return f"{amount / 100:.2f}"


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
        - 余额不足等: (False, 错误信息, 0)
    """
    cost = count * IMAGE_UNIT_PRICE  # 整数分，无精度损失

    with current_app.app_context():
        user = db.session.get(User, user_id)
        if not user:
            return False, "用户不存在", 0

        if user.balance < cost:
            msg = (
                f"余额不足：本次需 ¥{fen_to_yuan_str(cost)}，当前余额 ¥{fen_to_yuan_str(user.balance)}。\n"
                f"请到「系统设置 → 我的账户」兑换礼品卡充值，或在设置中填写自己的图片 API Key（免费）。"
            )
            logger.warning(f"扣费失败: user={user.username} 需 {cost}分 余额 {user.balance}分")
            return False, msg, 0

        user.balance -= cost
        db.session.add(Transaction(user_id=user_id, amount=-cost, description=description))
        db.session.commit()
        logger.info(f"扣费成功: user={user.username} -{cost}分 ({description})")
        return True, None, cost


def refund_images(user_id: int, count: int, description: str):
    """
    失败退款（生成失败时按失败张数退回）

    可在请求上下文之外调用（如 SSE 流结束时），内部自带 app context。
    """
    if count <= 0:
        return

    amount = count * IMAGE_UNIT_PRICE  # 整数分

    with current_app.app_context():
        user = db.session.get(User, user_id)
        if not user:
            logger.error(f"退款失败: 用户 {user_id} 不存在 ({description})")
            return

        user.balance += amount
        db.session.add(Transaction(user_id=user_id, amount=amount, description=description))
        db.session.commit()
        logger.info(f"退款成功: user={user.username} +{amount}分 ({description})")
