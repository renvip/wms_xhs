from datetime import datetime
from backend.database import db

class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    balance = db.Column(db.Float, default=0.0)
    subscription_end = db.Column(db.DateTime, nullable=True)
    is_admin = db.Column(db.Boolean, default=False)

    # Custom API Keys
    custom_api_key_text = db.Column(db.String(256), nullable=True)
    custom_api_key_image = db.Column(db.String(256), nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<User {self.username}>'

class Plan(db.Model):
    """售卖套餐（订阅时长或充值额度），价格由管理员在后台随时调整"""
    __tablename__ = 'plans'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)                 # 展示名称，如「月度订阅」
    type = db.Column(db.String(20), nullable=False)                 # SUBSCRIPTION / BALANCE
    price = db.Column(db.Float, nullable=False)                     # 售价（元）
    value = db.Column(db.Float, nullable=False)                     # SUBSCRIPTION: 天数；BALANCE: 充值金额
    active = db.Column(db.Boolean, default=True)                    # 是否上架
    sort_order = db.Column(db.Integer, default=0)                   # 展示排序
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class GiftCode(db.Model):
    __tablename__ = 'gift_codes'

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(64), unique=True, nullable=False)
    type = db.Column(db.String(20), nullable=False)  # BALANCE, SUBSCRIPTION
    value = db.Column(db.Float, nullable=False)      # Amount or Days
    status = db.Column(db.String(20), default='UNUSED') # UNUSED, USED, EXPIRED
    batch_no = db.Column(db.String(32), nullable=True)  # 批次号（用于发卡平台导出对账）

    used_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    used_at = db.Column(db.DateTime, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Transaction(db.Model):
    __tablename__ = 'transactions'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False) # Negative for deduction, positive for recharge
    description = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
