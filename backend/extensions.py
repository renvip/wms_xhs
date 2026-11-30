"""
Flask 扩展实例（避免循环导入，路由模块与 app.py 共享）

- limiter: 接口限流（登录/注册/兑换码防爆破），key 按客户端 IP
"""
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
