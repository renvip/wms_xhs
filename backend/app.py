import logging
import sys
from pathlib import Path
from flask import Flask, send_from_directory, jsonify
from flask_cors import CORS
from backend.config import Config
from flask_migrate import Migrate
from flask_jwt_extended import JWTManager
from werkzeug.exceptions import TooManyRequests
from backend.extensions import limiter
from backend.routes import register_routes
from backend.database import db

logger = logging.getLogger(__name__)

def setup_logging():
    """配置日志系统"""
    # 创建根日志器
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)

    # 清除已有的处理器
    root_logger.handlers.clear()

    # 控制台处理器 - 详细格式
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG)
    console_format = logging.Formatter(
        '\n%(asctime)s | %(levelname)-8s | %(name)s\n'
        '  └─ %(message)s',
        datefmt='%H:%M:%S'
    )
    console_handler.setFormatter(console_format)
    root_logger.addHandler(console_handler)

    # 设置各模块的日志级别
    logging.getLogger('backend').setLevel(logging.DEBUG)
    logging.getLogger('werkzeug').setLevel(logging.INFO)
    logging.getLogger('urllib3').setLevel(logging.WARNING)

    return root_logger


def create_app():
    # 设置日志
    logger = setup_logging()
    logger.info("🚀 正在启动 万木生 AI图文生成器...")

    # 检查是否存在前端构建产物（Docker 环境）
    frontend_dist = Path(__file__).parent.parent / 'frontend' / 'dist'
    if frontend_dist.exists():
        logger.info("📦 检测到前端构建产物，启用静态文件托管模式")
        app = Flask(
            __name__,
            static_folder=str(frontend_dist),
            static_url_path=''
        )
    else:
        logger.info("🔧 开发模式，前端请单独启动")
        app = Flask(__name__)

    app.config.from_object(Config)

    # 初始化扩展（数据库、迁移、JWT 认证、限流）
    db.init_app(app)
    Migrate(app, db)
    JWTManager(app)
    limiter.init_app(app)

    # 限流触发时返回 JSON（而非默认 HTML），便于前端拦截器统一提示
    @app.errorhandler(TooManyRequests)
    def handle_rate_limit(e):
        return jsonify({"msg": "请求过于频繁，请稍后再试", "error": "rate_limited"}), 429

    # 开发环境下自动建表（生产环境请使用 flask migrate）
    with app.app_context():
        import backend.models  # noqa: F401  确保模型已注册
        db.create_all()
        _ensure_sqlite_columns()
        _migrate_money_to_cents()
        _bootstrap_admin_user()
        _seed_default_plans()

    CORS(app, resources={
        r"/api/*": {
            "origins": Config.CORS_ORIGINS,
            "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
            "allow_headers": ["Content-Type", "Authorization"],
        }
    })

    # 注册所有 API 路由
    register_routes(app)

    # 启动时验证配置
    _validate_config_on_startup(logger)

    # 根据是否有前端构建产物决定根路由行为
    if frontend_dist.exists():
        @app.route('/')
        def serve_index():
            return send_from_directory(app.static_folder, 'index.html')

        # 处理 Vue Router 的 HTML5 History 模式
        @app.errorhandler(404)
        def fallback(e):
            return send_from_directory(app.static_folder, 'index.html')
    else:
        @app.route('/')
        def index():
            return {
                "message": "万木生 AI图文生成器 API",
                "version": "0.1.0",
                "endpoints": {
                    "health": "/api/health",
                    "outline": "POST /api/outline",
                    "generate": "POST /api/generate",
                    "images": "GET /api/images/<filename>"
                }
            }

    return app


def _ensure_sqlite_columns():
    """SQLite 不支持 create_all 增量加列，对已有表补齐新增字段"""
    from sqlalchemy import text
    from backend.database import db

    migrations = {
        'users': [
            ("is_admin", "ALTER TABLE users ADD COLUMN is_admin BOOLEAN DEFAULT 0"),
            ("daily_images_used", "ALTER TABLE users ADD COLUMN daily_images_used INTEGER DEFAULT 0"),
            ("daily_usage_date", "ALTER TABLE users ADD COLUMN daily_usage_date VARCHAR(10)"),
            # 用户级自定义模型服务商配置（模型工厂），JSON 序列化为 TEXT
            ("custom_text_provider", "ALTER TABLE users ADD COLUMN custom_text_provider TEXT"),
            ("custom_image_provider", "ALTER TABLE users ADD COLUMN custom_image_provider TEXT"),
        ],
        'gift_codes': [
            ("batch_no", "ALTER TABLE gift_codes ADD COLUMN batch_no VARCHAR(32)"),
        ],
    }

    for table, columns in migrations.items():
        existing = [
            row[1] for row in db.session.execute(text(f"PRAGMA table_info({table})")).fetchall()
        ]
        if not existing:
            continue  # 表不存在（create_all 刚建好，无需处理）
        for column_name, ddl in columns:
            if column_name not in existing:
                logger.info(f"数据库迁移: 为 {table} 添加列 {column_name}")
                db.session.execute(text(ddl))
    db.session.commit()


def _migrate_money_to_cents():
    """
    一次性迁移：历史金额字段从「元（Float）」换算为「分（Integer）」。

    背景：早期余额/价格用 Float 存元，产生 8.7999… 这类浮点误差；
    现全链路统一整数分。通过 app_meta 表的 money_unit 标记保证只执行一次
    （SQLite 不改列声明类型，不能靠列类型判断是否已迁移）。
    """
    from sqlalchemy import text
    from backend.database import db
    from backend.models import AppMeta

    marker = db.session.get(AppMeta, 'money_unit')
    if marker and marker.value == 'cents':
        return  # 已迁移

    # 仅当存在旧数据表时才换算（全新库 create_all 后无需处理）
    tables = [
        row[0] for row in db.session.execute(
            text("SELECT name FROM sqlite_master WHERE type='table'")
        ).fetchall()
    ]
    if 'users' in tables:
        db.session.execute(text(
            "UPDATE users SET balance = CAST(ROUND(balance * 100) AS INTEGER)"
        ))
        logger.info("金额迁移: users.balance 元 → 分")
    if 'transactions' in tables:
        db.session.execute(text(
            "UPDATE transactions SET amount = CAST(ROUND(amount * 100) AS INTEGER)"
        ))
        logger.info("金额迁移: transactions.amount 元 → 分")
    # Plan/GiftCode 的 value 双语义：SUBSCRIPTION 是天数（不动），BALANCE 是元（×100）
    if 'plans' in tables:
        db.session.execute(text(
            "UPDATE plans SET price = CAST(ROUND(price * 100) AS INTEGER), "
            "value = CASE WHEN type='BALANCE' THEN CAST(ROUND(value * 100) AS INTEGER) ELSE CAST(value AS INTEGER) END"
        ))
        logger.info("金额迁移: plans.price / plans.value(BALANCE) 元 → 分")
    if 'gift_codes' in tables:
        db.session.execute(text(
            "UPDATE gift_codes SET "
            "value = CASE WHEN type='BALANCE' THEN CAST(ROUND(value * 100) AS INTEGER) ELSE CAST(value AS INTEGER) END"
        ))
        logger.info("金额迁移: gift_codes.value(BALANCE) 元 → 分")

    db.session.merge(AppMeta(key='money_unit', value='cents'))
    db.session.commit()
    logger.info("金额迁移完成，已写入 money_unit=cents 标记")


def _bootstrap_admin_user():
    """
    管理员引导：

    1) .env 配置了 ADMIN_USERNAME + ADMIN_PASSWORD 时，确保该账号存在且为管理员
       （生产环境推荐方式，消除"首位注册者抢注管理员"的漏洞）；
    2) 未配置且系统中没有任何管理员时，将最早注册的用户提升为管理员（本地开发兜底）。
    """
    from werkzeug.security import generate_password_hash
    from backend.database import db
    from backend.models import User

    username, password = Config.ADMIN_USERNAME, Config.ADMIN_PASSWORD
    if username and password:
        user = User.query.filter_by(username=username).first()
        if not user:
            user = User(
                username=username,
                password_hash=generate_password_hash(password),
                is_admin=True,
            )
            db.session.add(user)
            db.session.commit()
            logger.info(f"已根据环境变量创建管理员账号 [{username}]")
        elif not user.is_admin:
            user.is_admin = True
            db.session.commit()
            logger.info(f"已将环境变量指定账号 [{username}] 提升为管理员")
        return

    if User.query.filter_by(is_admin=True).first():
        return
    first_user = User.query.order_by(User.id.asc()).first()
    if first_user:
        first_user.is_admin = True
        db.session.commit()
        logger.info(f"已将用户 [{first_user.username}] 提升为管理员"
                    f"（提示：生产环境请在 .env 配置 ADMIN_USERNAME/ADMIN_PASSWORD）")


def _seed_default_plans():
    """套餐表为空时写入默认套餐（价格可在管理后台随时调整）

    金额单位：分。SUBSCRIPTION 的 value 为天数，BALANCE 的 value 为到账分。
    """
    from backend.database import db
    from backend.models import Plan

    if Plan.query.count() > 0:
        return

    default_plans = [
        Plan(name='月度订阅', type='SUBSCRIPTION', price=990, value=30, sort_order=1),
        Plan(name='季度订阅', type='SUBSCRIPTION', price=2500, value=90, sort_order=2),
        Plan(name='半年订阅', type='SUBSCRIPTION', price=4500, value=180, sort_order=3),
        Plan(name='年度订阅', type='SUBSCRIPTION', price=8800, value=365, sort_order=4),
        Plan(name='充值 ¥10', type='BALANCE', price=1000, value=1000, sort_order=5),
        Plan(name='充值 ¥50', type='BALANCE', price=5000, value=5000, sort_order=6),
        Plan(name='充值 ¥100', type='BALANCE', price=10000, value=10000, sort_order=7),
    ]
    db.session.add_all(default_plans)
    db.session.commit()
    logger.info(f"已写入 {len(default_plans)} 个默认套餐")


def _validate_config_on_startup(logger):
    """启动时验证配置"""
    from pathlib import Path
    import yaml

    logger.info("📋 检查配置文件...")

    # 检查 text_providers.yaml
    text_config_path = Path(__file__).parent.parent / 'text_providers.yaml'
    if text_config_path.exists():
        try:
            with open(text_config_path, 'r', encoding='utf-8') as f:
                text_config = yaml.safe_load(f) or {}
            active = text_config.get('active_provider', '未设置')
            providers = list(text_config.get('providers', {}).keys())
            logger.info(f"✅ 文本生成配置: 激活={active}, 可用服务商={providers}")

            # 检查激活的服务商是否有 API Key
            if active in text_config.get('providers', {}):
                provider = text_config['providers'][active]
                if not provider.get('api_key'):
                    logger.warning(f"⚠️  文本服务商 [{active}] 未配置 API Key")
                else:
                    logger.info(f"✅ 文本服务商 [{active}] API Key 已配置")
        except Exception as e:
            logger.error(f"❌ 读取 text_providers.yaml 失败: {e}")
    else:
        logger.warning("⚠️  text_providers.yaml 不存在，将使用默认配置")

    # 检查 image_providers.yaml
    image_config_path = Path(__file__).parent.parent / 'image_providers.yaml'
    if image_config_path.exists():
        try:
            with open(image_config_path, 'r', encoding='utf-8') as f:
                image_config = yaml.safe_load(f) or {}
            active = image_config.get('active_provider', '未设置')
            providers = list(image_config.get('providers', {}).keys())
            logger.info(f"✅ 图片生成配置: 激活={active}, 可用服务商={providers}")

            # 检查激活的服务商是否有 API Key
            if active in image_config.get('providers', {}):
                provider = image_config['providers'][active]
                if not provider.get('api_key'):
                    logger.warning(f"⚠️  图片服务商 [{active}] 未配置 API Key")
                else:
                    logger.info(f"✅ 图片服务商 [{active}] API Key 已配置")
        except Exception as e:
            logger.error(f"❌ 读取 image_providers.yaml 失败: {e}")
    else:
        logger.warning("⚠️  image_providers.yaml 不存在，将使用默认配置")

    logger.info("✅ 配置检查完成")


if __name__ == '__main__':
    app = create_app()
    app.run(
        host=Config.HOST,
        port=Config.PORT,
        debug=Config.DEBUG
    )
