"""端到端 API 测试：与前端碳成本综合测算模块对齐，含上传会话隔离。

所有响应 JSON 键名使用 camelCase 命名。
数据保存在内存存储中，无需数据库。
"""
import os
import shutil
import sys
from io import BytesIO

# 关闭示例数据，确保测试隔离纯净
os.environ["SEED_SAMPLE_DATA"] = "0"

# 确保能导入项目根目录下的包（main / app / func）
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openpyxl import Workbook

from fastapi.testclient import TestClient

from func.store import store
from main import app


def _build_self_excel(output: float = 1000, cao: float = 90.0) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(["生产批次", "生产日期", "生石灰产量(t)", "自产石灰有效CaO含量(%)",
               "石灰石消耗量", "石灰石CaCO3含量(%)", "窑炉燃料消耗",
               "燃料低位发热量", "燃料碳含量(%)"])
    ws.append([f"SC-{output}", "2026-07-01", output, cao, 1800, 96.0, 120, 25.0, 51.0])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_purchased_excel(unit_price: float = 300, cao: float = 90.0) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(["采购批次", "采购日期", "供应商", "采购量(t)", "单价(元/t)", "CaO含量(%)"])
    ws.append([f"CG-{unit_price}", "2026-07-02", "测试供应商A", 500, unit_price, cao])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def run_tests():
    """运行全部接口测试。"""
    # 重置内存存储，确保测试隔离纯净
    store.reset()

    passed = 0
    failed = 0

    with TestClient(app) as client:
        # 1. 健康检查
        r = client.get("/api/health")
        assert r.status_code == 200, f"健康检查失败: {r.status_code}"
        assert r.json()["status"] == "ok"
        passed += 1

        # 2. 根路径
        r = client.get("/")
        assert r.status_code == 200
        passed += 1

        # 3. 碳市场品种查询（默认 CEA综合，碳价 86.5）
        r = client.get("/api/carbon-market")
        assert r.status_code == 200
        assert r.json()["marketType"] == "CEA综合"
        assert float(r.json()["carbonPrice"]) == 86.5
        passed += 1

        # 4. 切换碳市场品种（碳价自动同步）
        r = client.put("/api/carbon-market", json={"marketType": "CEA北京"})
        assert r.status_code == 200
        assert r.json()["marketType"] == "CEA北京"
        assert float(r.json()["carbonPrice"]) == 92.0
        passed += 1

        # 5. 未知碳市场品种应 400
        r = client.put("/api/carbon-market", json={"marketType": "不存在的品种"})
        assert r.status_code == 400
        passed += 1

        # 6. 碳价查询（含预设列表）
        r = client.get("/api/carbon-price")
        assert r.status_code == 200
        assert "presetPrices" in r.json()
        assert len(r.json()["presetPrices"]) > 0
        passed += 1

        # 7. 自产配置查询（默认值）
        r = client.get("/api/self-produced/config")
        assert r.status_code == 200
        assert "unitFullCost" in r.json()
        passed += 1

        # 8. 数值型输入更新自产生石灰单位完全成本（camelCase 入参）
        r = client.put("/api/self-produced/config", json={"unitFullCost": 268})
        assert r.status_code == 200
        assert float(r.json()["unitFullCost"]) == 268.0
        passed += 1

        # 9. 自产配置非法值（负数）应 422
        r = client.put("/api/self-produced/config", json={"unitFullCost": -10})
        assert r.status_code == 422
        passed += 1

        # 10. 重置碳市场为 CEA综合（恢复默认碳价 86.5，保证测算结果可断言）
        r = client.put("/api/carbon-market", json={"marketType": "CEA综合"})
        assert r.status_code == 200
        assert float(r.json()["carbonPrice"]) == 86.5
        passed += 1

        # 11. 上传自产台账 A（output=1000, cao=90）— 返回文档信息 + 批次预览
        r = client.post("/api/self-produced/upload",
                        files={"file": ("self_a.xlsx", _build_self_excel(1000, 90.0),
                                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
        assert r.status_code == 200, f"自产上传A失败: {r.text}"
        body = r.json()
        doc = body["document"]
        assert doc["importedCount"] == 1
        assert doc["documentType"] == "self_produced"
        assert doc["originalFilename"] == "self_a.xlsx"
        assert doc["fileSize"] > 0
        assert doc["savedPath"] and doc["savedPath"].startswith("data/self_produced/")
        assert doc["uploadSessionId"]
        self_session_a = doc["uploadSessionId"]
        assert self_session_a and len(self_session_a) > 0
        # 验证批次预览（含全部字段，与模板一致）
        assert len(body["batches"]) == 1
        b0 = body["batches"][0]
        assert b0["output"] == 1000.0
        assert b0["caoContent"] == 90.0
        assert b0["batchNo"] and b0["productionDate"]
        assert b0["limestoneConsumption"] == 1800.0
        assert b0["limestoneCaco3"] == 96.0
        assert b0["fuelConsumption"] == 120.0
        assert b0["fuelLowHeat"] == 25.0
        assert b0["fuelCarbon"] == 51.0
        passed += 1

        # 12. 上传外购台账 A（unit_price=300, cao=90）— 返回文档信息 + 批次预览
        r = client.post("/api/purchased/upload",
                        files={"file": ("pur_a.xlsx", _build_purchased_excel(300, 90.0),
                                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
        assert r.status_code == 200, f"外购上传A失败: {r.text}"
        body = r.json()
        doc = body["document"]
        assert doc["importedCount"] == 1
        assert doc["documentType"] == "purchased"
        assert doc["originalFilename"] == "pur_a.xlsx"
        assert doc["savedPath"] and doc["savedPath"].startswith("data/purchased/")
        pur_session_a = doc["uploadSessionId"]
        assert pur_session_a and len(pur_session_a) > 0
        # 验证批次预览
        assert len(body["batches"]) == 1
        b0 = body["batches"][0]
        assert b0["unitPrice"] == 300.0
        assert b0["caoContent"] == 90.0
        assert b0["supplier"] and b0["quantity"]
        passed += 1

        # 13. 上传自产台账 B（output=2000, cao=92）— 不同会话
        r = client.post("/api/self-produced/upload",
                        files={"file": ("self_b.xlsx", _build_self_excel(2000, 92.0),
                                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
        assert r.status_code == 200
        self_session_b = r.json()["document"]["uploadSessionId"]
        assert self_session_b != self_session_a, "两次上传的 session_id 不应相同"
        passed += 1

        # 14. 上传外购台账 B（unit_price=400, cao=92）— 不同会话
        r = client.post("/api/purchased/upload",
                        files={"file": ("pur_b.xlsx", _build_purchased_excel(400, 92.0),
                                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
        assert r.status_code == 200
        pur_session_b = r.json()["document"]["uploadSessionId"]
        assert pur_session_b != pur_session_a
        passed += 1

        # 14b. 查询上传文档列表（应返回 4 条，含全部类型）
        r = client.get("/api/upload-documents")
        assert r.status_code == 200
        docs = r.json()
        assert docs["total"] == 4
        assert len(docs["items"]) == 4
        assert docs["items"][0]["documentType"] in ("self_produced", "purchased")
        passed += 1

        # 14c. 按类型筛选文档列表（self_produced 应返回 2 条）
        r = client.get("/api/upload-documents?document_type=self_produced")
        assert r.status_code == 200
        docs = r.json()
        assert docs["total"] == 2
        assert all(item["documentType"] == "self_produced" for item in docs["items"])
        passed += 1

        # 14d. 下载自产台账模板（应保存到 data/sample/）
        r = client.get("/api/template/self-produced")
        assert r.status_code == 200
        assert "spreadsheet" in r.headers.get("content-type", "")
        assert os.path.exists("data/sample/self_produced_template.xlsx")
        assert os.path.getsize("data/sample/self_produced_template.xlsx") > 0
        passed += 1

        # 14e. 下载外购台账模板（应保存到 data/sample/）
        r = client.get("/api/template/purchased")
        assert r.status_code == 200
        assert os.path.exists("data/sample/purchased_template.xlsx")
        assert os.path.getsize("data/sample/purchased_template.xlsx") > 0
        passed += 1

        # 15. 测算默认取最新会话（应为 B：self=2000/92, pur=400/92）
        r = client.post("/api/calculation/run")
        assert r.status_code == 200, f"测算失败: {r.text}"
        d = r.json()
        assert d["session"]["selfSessionId"] == self_session_b
        assert d["session"]["purchasedSessionId"] == pur_session_b
        # 验证用的是 B 的数据：自产总产量应为 2000
        assert d["selfProduced"]["totalOutput"] == 2000.0
        # 外购总采购量应为 500
        assert d["purchased"]["totalQuantity"] == 500.0
        assert "prosAndCons" in d
        passed += 1

        # 16. 显式指定会话 A 测算（self=1000/90, pur=300/90）
        r = client.post(f"/api/calculation/run"
                        f"?self_session_id={self_session_a}&purchased_session_id={pur_session_a}")
        assert r.status_code == 200, f"会话A测算失败: {r.text}"
        d_a = r.json()
        assert d_a["session"]["selfSessionId"] == self_session_a
        assert d_a["session"]["purchasedSessionId"] == pur_session_a
        # 验证用的是 A 的数据：自产总产量应为 1000
        assert d_a["selfProduced"]["totalOutput"] == 1000.0
        passed += 1

        # 17. 验证两次测算结果不同（证明隔离生效）
        assert d["selfProduced"]["totalOutput"] != d_a["selfProduced"]["totalOutput"], \
            "不同会话的测算结果不应相同，隔离失败"
        passed += 1

        # 18. 指定不存在的 session_id 应 400
        r = client.post("/api/calculation/run?self_session_id=NOT-EXIST")
        assert r.status_code == 400
        passed += 1

        # 19. 优缺点结构完整性
        pac = d["prosAndCons"]
        assert "selfProduced" in pac and "purchased" in pac
        assert isinstance(pac["selfProduced"]["pros"], list) and len(pac["selfProduced"]["pros"]) > 0
        assert isinstance(pac["selfProduced"]["cons"], list) and len(pac["selfProduced"]["cons"]) > 0
        assert isinstance(pac["purchased"]["pros"], list) and len(pac["purchased"]["pros"]) > 0
        assert isinstance(pac["purchased"]["cons"], list) and len(pac["purchased"]["cons"]) > 0
        passed += 1

        # 20. Swagger 文档
        r = client.get("/docs")
        assert r.status_code == 200
        passed += 1

        # 21. 404 测试
        r = client.get("/api/nonexistent")
        assert r.status_code == 404
        passed += 1

    # ── 持平场景：直接验证优缺点函数逻辑（不依赖数据库）──
    from app.routers import _build_pros_and_cons
    fake_self = {"unitComprehensiveCost": 333.33, "weightedAvgCao": 90.0,
                 "totalCarbonCost": 50000.0, "totalCo2Emission": 578.0}
    fake_pur = {"unitComprehensiveCost": 333.33, "totalEffectiveCao": 900.0,
                "batchDetails": [{"caoContent": 90.0, "quantity": 1000, "effectiveCao": 900.0}]}
    fake_cmp = {"betterOption": "purchased", "betterLabel": "两者持平",
                "savingPerTonCao": 0.0, "savingPercentage": 0.0}
    pac = _build_pros_and_cons(fake_self, fake_pur, fake_cmp)
    self_text = " ".join(pac["selfProduced"]["pros"]) + " " + " ".join(pac["selfProduced"]["cons"])
    pur_text = " ".join(pac["purchased"]["pros"]) + " " + " ".join(pac["purchased"]["cons"])
    assert "更低" not in self_text and "高出" not in self_text, f"持平场景自产描述错误: {self_text}"
    assert "更低" not in pur_text and "高出" not in pur_text, f"持平场景外购描述错误: {pur_text}"
    assert "持平" in self_text and "持平" in pur_text, "持平场景未出现'持平'字样"
    passed += 1

    print(f"\n{'='*50}")
    print(f"测试结果: {passed} 通过, {failed} 失败")
    print(f"{'='*50}")

    # 清理测试产生的 data 目录
    try:
        if os.path.exists("data"):
            shutil.rmtree("data")
    except PermissionError:
        pass
    # 重置内存存储，避免影响后续运行
    store.reset()

    return failed == 0


if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)
