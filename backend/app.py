import logging
import sys
from pathlib import Path
from flask import Flask, send_from_directory
from flask_cors import CORS
from backend.config import Config
from flask_migrate import Migrate
from flask_jwt_extended import JWTManager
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
    logger.info("🚀 正在启动 红墨 AI图文生成器...")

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

    # 初始化扩展（数据库、迁移、JWT 认证）
    db.init_app(app)
    Migrate(app, db)
    JWTManager(app)

    # 开发环境下自动建表（生产环境请使用 flask migrate）
    with app.app_context():
        import backend.models  # noqa: F401  确保模型已注册
        db.create_all()
        _ensure_sqlite_columns()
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
                "message": "红墨 AI图文生成器 API",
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


def _bootstrap_admin_user():
    """保证系统至少有一个管理员：若没有任何管理员，将最早注册的用户提升为管理员"""
    from backend.database import db
    from backend.models import User

    if User.query.filter_by(is_admin=True).first():
        return
    first_user = User.query.order_by(User.id.asc()).first()
    if first_user:
        first_user.is_admin = True
        db.session.commit()
        logger.info(f"已将用户 [{first_user.username}] 提升为管理员")


def _seed_default_plans():
    """套餐表为空时写入默认套餐（价格可在管理后台随时调整）"""
    from backend.database import db
    from backend.models import Plan

    if Plan.query.count() > 0:
        return

    default_plans = [
        Plan(name='月度订阅', type='SUBSCRIPTION', price=9.9, value=30, sort_order=1),
        Plan(name='季度订阅', type='SUBSCRIPTION', price=25, value=90, sort_order=2),
        Plan(name='半年订阅', type='SUBSCRIPTION', price=45, value=180, sort_order=3),
        Plan(name='年度订阅', type='SUBSCRIPTION', price=88, value=365, sort_order=4),
        Plan(name='充值 ¥10', type='BALANCE', price=10, value=10, sort_order=5),
        Plan(name='充值 ¥50', type='BALANCE', price=50, value=50, sort_order=6),
        Plan(name='充值 ¥100', type='BALANCE', price=100, value=100, sort_order=7),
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
