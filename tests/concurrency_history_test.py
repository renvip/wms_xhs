"""
历史记录 index.json 并发安全验证脚本

模拟多用户同时完成生成时对 HistoryService 的并发调用，
验证 _IndexFileLock + 原子写后索引记录不丢失、不损坏。

运行方式（项目根目录）：
    uv run python tests/concurrency_history_test.py
"""

import json
import os
import shutil
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.services.history import HistoryService, _IndexFileLock


def make_service(tmp: str) -> HistoryService:
    """真实 HistoryService，但把存储目录指向临时路径，不碰生产数据"""
    svc = HistoryService()
    svc.history_dir = tmp
    svc.index_file = os.path.join(tmp, "index.json")
    svc._index_lock = _IndexFileLock(os.path.join(tmp, ".index.lock"))
    with open(svc.index_file, "w", encoding="utf-8") as f:
        json.dump({"records": []}, f, ensure_ascii=False)
    return svc


def load_index(svc) -> dict:
    with open(svc.index_file, "r", encoding="utf-8") as f:
        return json.load(f)


def test_concurrent_create():
    """20 线程并发 create_record：索引必须一条不丢"""
    tmp = tempfile.mkdtemp(prefix="hist_cc_")
    try:
        svc = make_service(tmp)
        n = 20
        barrier = threading.Barrier(n)
        errors = []

        def worker(i):
            try:
                barrier.wait()  # 同一瞬间起跑，最大化竞争
                svc.create_record(
                    topic=f"并发笔记{i}",
                    outline={"pages": [{"title": f"第{i}页"}]},
                    user_id=i % 3 + 1,
                )
            except Exception as e:  # noqa: BLE001
                errors.append(f"worker{i}: {e}")

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors, f"create_record 抛异常: {errors}"
        index = load_index(svc)
        ids = [r["id"] for r in index["records"]]
        assert len(index["records"]) == n, f"索引记录数 {len(index['records'])} != {n}（并发丢失！）"
        assert len(set(ids)) == n, f"索引 id 有重复：{n - len(set(ids))} 条"
        # 记录文件也应全部落盘
        for rid in ids:
            assert os.path.exists(svc._get_record_path(rid)), f"记录文件缺失: {rid}"
        print(f"✅ 并发 create：{n} 线程 → 索引 {len(index['records'])} 条，无丢失无重复")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_concurrent_update_and_read():
    """并发 update + list/search/stat 读：读写互不撕裂、索引始终是合法 JSON"""
    tmp = tempfile.mkdtemp(prefix="hist_cu_")
    try:
        svc = make_service(tmp)
        rid = svc.create_record(topic="基础笔记", outline={"pages": [{"title": "p1"}]}, user_id=1)

        n = 10
        barrier = threading.Barrier(n + 2)  # 10 写 + 2 读，全部同一起跑线
        errors = []

        def writer(i):
            try:
                barrier.wait()
                svc.update_record(rid, status=f"completed", thumbnail=f"img{i}.png")
            except Exception as e:  # noqa: BLE001
                errors.append(f"writer{i}: {e}")

        def reader():
            try:
                barrier.wait()
                for _ in range(20):
                    svc.list_records(user_id=1)
                    svc.get_statistics(user_id=1)
                    svc.search_records("笔记", user_id=1)
            except Exception as e:  # noqa: BLE001
                errors.append(f"reader: {e}")

        threads = [threading.Thread(target=writer, args=(i,)) for i in range(n)]
        threads += [threading.Thread(target=reader) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors, f"并发读写抛异常: {errors}"
        index = load_index(svc)
        assert len(index["records"]) == 1, "update 并发不应增删记录"
        assert index["records"][0]["status"] == "completed"
        assert index["records"][0]["thumbnail"].startswith("img")
        print(f"✅ 并发 update+读：10 写 2 读交错，索引合法且最终状态一致（thumbnail={index['records'][0]['thumbnail']}）")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_concurrent_delete():
    """并发 delete：先造 10 条，10 线程各删一条，索引必须清空且不报错"""
    tmp = tempfile.mkdtemp(prefix="hist_cd_")
    try:
        svc = make_service(tmp)
        ids = [svc.create_record(topic=f"删除{i}", outline={"pages": []}, user_id=1) for i in range(10)]

        barrier = threading.Barrier(10)
        errors = []

        def deleter(rid):
            try:
                barrier.wait()
                assert svc.delete_record(rid), f"删除失败: {rid}"
            except Exception as e:  # noqa: BLE001
                errors.append(str(e))

        threads = [threading.Thread(target=deleter, args=(rid,)) for rid in ids]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors, f"delete_record 抛异常: {errors}"
        index = load_index(svc)
        assert len(index["records"]) == 0, f"删除后索引应清空，剩 {len(index['records'])} 条"
        print(f"✅ 并发 delete：10 条记录 10 线程并发删，索引清空无残留")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_reentrant_lock():
    """可重入：同线程锁内再调 update_record（模拟 scan_and_sync 路径），不死锁"""
    tmp = tempfile.mkdtemp(prefix="hist_re_")
    try:
        svc = make_service(tmp)
        rid = svc.create_record(topic="重入笔记", outline={"pages": [{"title": "p1"}]}, user_id=1)

        result = {}

        def nested():
            try:
                with svc._index_lock:  # 外层持锁（scan_and_sync 场景）
                    ok = svc.update_record(rid, status="completed")  # 内层再次加锁
                result["ok"] = ok
            except Exception as e:  # noqa: BLE001
                result["error"] = e

        t = threading.Thread(target=nested, daemon=True)
        t.start()
        t.join(timeout=5)
        assert not t.is_alive(), "可重入锁死锁！同线程嵌套加锁 5 秒未返回"
        assert result.get("ok"), f"嵌套 update_record 失败: {result}"
        print("✅ 可重入锁：同线程锁内嵌套 update_record 正常返回，无死锁")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    test_concurrent_create()
    test_concurrent_update_and_read()
    test_concurrent_delete()
    test_reentrant_lock()
    print("\n全部并发测试通过 🎉")
