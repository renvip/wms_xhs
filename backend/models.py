from datetime import datetime
from backend.database import db


class Cents(db.TypeDecorator):
    """金额字段（整数分）。

    旧表的列声明是 FLOAT，SQLite 类型亲和会把整数值存成 real，
    ORM 读出来变成 float。用 TypeDecorator 在读写两端强制 int，
    保证业务层永远是整数分，无需重建列。
    """
    impl = db.Integer
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else int(round(value))

    def process_result_value(self, value, dialect):
        return None if value is None else int(value)


class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    # 余额单位：分（整数），避免浮点精度问题；展示时由前端 /100 转元
    balance = db.Column(Cents, default=0)
    subscription_end = db.Column(db.DateTime, nullable=True)
    is_admin = db.Column(db.Boolean, default=False)

    # 订阅用户每日生图用量（防成本倒挂）：按北京时间日期滚动重置
    daily_images_used = db.Column(db.Integer, default=0)
    daily_usage_date = db.Column(db.String(10), nullable=True)  # 'YYYY-MM-DD'（北京时间）

    # Custom API Keys（旧字段，仅保留列兼容；已由下方完整服务商配置取代）
    custom_api_key_text = db.Column(db.String(256), nullable=True)
    custom_api_key_image = db.Column(db.String(256), nullable=True)

    # 用户级自定义模型服务商（模型工厂）：完整配置 dict，结构与管理端 yaml provider 一致
    # （type/api_key/base_url/model/endpoint_type/async_poll/...），非空即绕开平台计费
    custom_text_provider = db.Column(db.JSON, nullable=True)
    custom_image_provider = db.Column(db.JSON, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<User {self.username}>'

class Plan(db.Model):
    """售卖套餐（订阅时长或充值额度），价格由管理员在后台随时调整"""
    __tablename__ = 'plans'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)                 # 展示名称，如「月度订阅」
    type = db.Column(db.String(20), nullable=False)                 # SUBSCRIPTION / BALANCE
    price = db.Column(Cents, nullable=False)                        # 售价（分）
    value = db.Column(Cents, nullable=False)                        # SUBSCRIPTION: 天数；BALANCE: 到账金额（分）
    active = db.Column(db.Boolean, default=True)                    # 是否上架
    sort_order = db.Column(db.Integer, default=0)                   # 展示排序
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class GiftCode(db.Model):
    __tablename__ = 'gift_codes'

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(64), unique=True, nullable=False)
    type = db.Column(db.String(20), nullable=False)  # BALANCE, SUBSCRIPTION
    value = db.Column(Cents, nullable=False)         # BALANCE: 面值（分）；SUBSCRIPTION: 天数
    status = db.Column(db.String(20), default='UNUSED') # UNUSED, USED, EXPIRED
    batch_no = db.Column(db.String(32), nullable=True)  # 批次号（用于发卡平台导出对账）

    used_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    used_at = db.Column(db.DateTime, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Transaction(db.Model):
    __tablename__ = 'transactions'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    amount = db.Column(Cents, nullable=False)      # 金额（分）：负数扣费，正数充值/退款
    description = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class AppMeta(db.Model):
    """应用内部键值存储（如数据库迁移标记）"""
    __tablename__ = 'app_meta'

    key = db.Column(db.String(64), primary_key=True)
    value = db.Column(db.String(255), nullable=False)
