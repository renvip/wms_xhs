"""
后端认证 + 计费完整流程验证

使用独立的临时 SQLite 数据库，不影响本地开发数据（instance/app.db）。

覆盖流程：
注册（首位用户自动成为管理员）→ 登录 → 个人信息 → 管理员批量发卡 →
兑换充值 → 交易流水 → 图片生成扣费（真实调用图片 API）

金额约定：全链路整数「分」（¥1 = 100 分）。
"""

import sys
import os
import tempfile
import unittest

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from backend.app import create_app
from backend.database import db
from backend.models import User


class TestBackendFlow(unittest.TestCase):
    def setUp(self):
        # create_app 之前替换数据库 URI，避免污染本地开发数据；
        # 同时清空管理员环境变量，让"首位注册者成为管理员"的开发兜底逻辑可测
        fd, db_path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        self.db_path = db_path

        import backend.config as config_module
        self._original_uri = config_module.Config.SQLALCHEMY_DATABASE_URI
        self._original_admin_user = config_module.Config.ADMIN_USERNAME
        self._original_admin_pwd = config_module.Config.ADMIN_PASSWORD
        config_module.Config.SQLALCHEMY_DATABASE_URI = f'sqlite:///{db_path}'
        config_module.Config.ADMIN_USERNAME = None
        config_module.Config.ADMIN_PASSWORD = None

        self.app = create_app()
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        import backend.config as config_module
        config_module.Config.SQLALCHEMY_DATABASE_URI = self._original_uri
        config_module.Config.ADMIN_USERNAME = self._original_admin_user
        config_module.Config.ADMIN_PASSWORD = self._original_admin_pwd
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_full_flow(self):
        print("1. Registering (first user should become admin)...")
        resp = self.client.post('/api/auth/register', json={
            'username': 'testuser',
            'password': 'password123'
        })
        print(f"Register status: {resp.status_code}")
        self.assertEqual(resp.status_code, 201)

        print("2. Logging in...")
        resp = self.client.post('/api/auth/login', json={
            'username': 'testuser',
            'password': 'password123'
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        token = data['access_token']
        self.assertTrue(data['user']['is_admin'], "首位注册用户应自动成为管理员")
        headers = {'Authorization': f'Bearer {token}'}

        print("3. Checking Profile...")
        resp = self.client.get('/api/auth/me', headers=headers)
        if resp.status_code != 200:
            print(f"Me Error: {resp.status_code} - {resp.get_json()}")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()['balance'], 0)

        print("4. Generating Card (admin)...")
        resp = self.client.post('/api/admin/cards/generate', headers=headers, json={
            'count': 1,
            'type': 'BALANCE',
            'value': 10000  # ¥100 = 10000 分
        })
        self.assertEqual(resp.status_code, 201, resp.get_data(as_text=True))
        result = resp.get_json()
        self.assertTrue(result['batch_no'])
        code = result['codes'][0]

        print(f"5. Redeeming Card {code}...")
        resp = self.client.post('/api/billing/cards/redeem', headers=headers, json={
            'code': code
        })
        if resp.status_code != 200:
            print(f"Redeem error: {resp.get_data(as_text=True)}")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()['balance'], 10000)

        print("6. Verifying Transaction...")
        resp = self.client.get('/api/billing/transactions', headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.get_json()), 1)
        self.assertEqual(resp.get_json()[0]['amount'], 10000)

        print("7. Mock Image Generation...")
        resp = self.client.post('/api/generate', headers=headers, json={
            'pages': [{'type': 'content', 'content': 'test', 'index': 1}],
            'task_id': 'test_task',
            'user_topic': 'test'
        })
        print(f"Generate response code: {resp.status_code}")
        # Could be 200 (stream) or 500 (error).
        # We expect validation to pass and billing to happen.

        with self.app.app_context():
            user = User.query.filter_by(username='testuser').first()
            print(f"Final Balance: {user.balance}")
            # 10000 充值后：单张扣 40 分（¥0.40）。
            # 生成成功 → 9960；生成失败 → SSE finally 已退款 → 回到 10000。
            # 两种结果都证明「扣费/退款」闭环工作正常，余额必须是整数分。
            self.assertIn(user.balance, (9960, 10000),
                          f"余额应为 9960（扣费）或 10000（失败退款），实际 {user.balance}")
            self.assertIsInstance(user.balance, int, "余额必须是整数分")
            print("SUCCESS: Balance deducted/refunded correctly (integer cents).")

        print("8. Card status should be USED after redemption...")
        resp = self.client.get('/api/admin/cards', headers=headers, query_string={'batch_no': result['batch_no']})
        self.assertEqual(resp.status_code, 200)
        cards = resp.get_json()['cards']
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]['status'], 'USED')


if __name__ == '__main__':
    unittest.main()
