"""碳成本综合测算系统 — 模拟演示脚本。

使用 FastAPI TestClient 在内存中模拟完整业务流程，无需启动真实服务器：
1. 健康检查
2. 切换碳市场品种 → 碳价自动同步
3. 更新自产单位完全成本
4. 生成并上传自产台账 Excel（3 批次）
5. 生成并上传外购台账 Excel（3 批次）
6. 执行测算 → 输出自产/外购对比结果与优缺点分析

运行方式：
    python simulate.py
"""
import os
import sys
from io import BytesIO

# ── 环境隔离：关闭示例数据，使用内存存储 ──
os.environ["SEED_SAMPLE_DATA"] = "0"

# 确保能导入 app 包
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from openpyxl import Workbook

from fastapi.testclient import TestClient

from func.store import store
from main import app


# ════════════════════════════════════════════════════════
#  模拟数据
# ════════════════════════════════════════════════════════

SELF_BATCHES = [
    # 生产批次, 生产日期, 生石灰产量(t), 自产石灰有效CaO含量(%), 石灰石消耗量, 石灰石CaCO3含量(%), 窑炉燃料消耗, 燃料低位发热量, 燃料碳含量(%)
    ("SC-2026-0601", "2026-06-01", 4200, 91.2, 7560, 96.5, 520, 25.0, 52),
    ("SC-2026-0608", "2026-06-08", 3850, 90.5, 7010, 95.8, 485, 24.5, 50),
    ("SC-2026-0615", "2026-06-15", 4100, 92.0, 7380, 97.0, 505, 25.5, 51),
]

PURCHASED_BATCHES = [
    # 采购批次, 采购日期, 供应商, 采购量(t), 单价(元/t), CaO含量(%)
    ("CG-2026-0603", "2026-06-03", "冀东石灰",  2800, 312, 89.5),
    ("CG-2026-0610", "2026-06-10", "太行熔剂", 3200, 298, 91.0),
    ("CG-2026-0618", "2026-06-18", "冀东石灰",  2500, 305, 90.2),
]


def _build_self_excel() -> bytes:
    """生成自产台账 Excel（3 批次，中文表头与模板一致，9 列）。"""
    wb = Workbook()
    ws = wb.active
    ws.append(["生产批次", "生产日期", "生石灰产量(t)", "自产石灰有效CaO含量(%)",
               "石灰石消耗量", "石灰石CaCO3含量(%)", "窑炉燃料消耗",
               "燃料低位发热量", "燃料碳含量(%)"])
    for row in SELF_BATCHES:
        ws.append(list(row))
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_purchased_excel() -> bytes:
    """生成外购台账 Excel（3 批次，中文表头与模板一致）。"""
    wb = Workbook()
    ws = wb.active
    ws.append(["采购批次", "采购日期", "供应商", "采购量(t)", "单价(元/t)", "CaO含量(%)"])
    for row in PURCHASED_BATCHES:
        ws.append(list(row))
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ════════════════════════════════════════════════════════
#  格式化输出工具
# ════════════════════════════════════════════════════════

def _line(char="─", n=60):
    print(char * n)


def _section(title):
    _line("═")
    print(f"  {title}")
    _line("═")


def _kv(key, value, unit=""):
    suffix = f" {unit}" if unit else ""
    print(f"  {key:<28s} {value}{suffix}")


def _print_pros_cons(label, pac):
    """打印优缺点列表。"""
    print(f"\n  【{label}】")
    print(f"    优点：")
    for i, p in enumerate(pac["pros"], 1):
        print(f"      {i}. {p}")
    print(f"    缺点：")
    for i, c in enumerate(pac["cons"], 1):
        print(f"      {i}. {c}")


# ════════════════════════════════════════════════════════
#  主流程
# ════════════════════════════════════════════════════════

def main():
    # 重置内存存储，确保演示环境纯净
    store.reset()

    print("\n")
    _section("碳成本综合测算系统 — 模拟演示")
    print()

    with TestClient(app) as client:
        # 1. 健康检查
        _section("步骤 1/8  健康检查")
        r = client.get("/api/health")
        _kv("HTTP 状态", r.status_code)
        _kv("服务状态", r.json()["status"])
        print()

        # 2. 碳市场品种切换
        _section("步骤 2/8  碳市场品种配置")
        r = client.get("/api/carbon-market")
        _kv("默认品种", r.json()["marketType"])
        _kv("默认碳价", r.json()["carbonPrice"], "元/tCO₂")

        r = client.put("/api/carbon-market", json={"marketType": "CEA北京"})
        _kv("切换至", r.json()["marketType"])
        _kv("同步碳价", r.json()["carbonPrice"], "元/tCO₂")

        # 切回 CEA综合
        client.put("/api/carbon-market", json={"marketType": "CEA综合"})
        print()

        # 3. 自产配置更新
        _section("步骤 3/8  自产配置更新")
        r = client.put("/api/self-produced/config", json={"unitFullCost": 269})
        _kv("自产单位完全成本", r.json()["unitFullCost"], "元/t")
        print()

        # 4. 上传自产台账
        _section("步骤 4/8  上传自产台账 Excel（3 批次）")
        r = client.post("/api/self-produced/upload",
                        files={"file": ("self_ledger.xlsx", _build_self_excel(),
                                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
        _kv("HTTP 状态", r.status_code)
        body = r.json()
        doc = body["document"]
        _kv("文件名", doc["originalFilename"])
        _kv("文件大小", f'{doc["fileSize"]} 字节')
        _kv("文档类型", doc["documentType"])
        _kv("保存路径", doc["savedPath"])
        _kv("导入条数", doc["importedCount"])
        _kv("会话 ID", doc["uploadSessionId"])
        self_session = doc["uploadSessionId"]
        print("  批次预览：")
        for b in body["batches"]:
            print(f"    {b['batchNo']} | {b['productionDate']} | 产量 {b['output']}t | CaO {b['caoContent']}%")
            print(f"      石灰石消耗 {b['limestoneConsumption']} | CaCO3 {b['limestoneCaco3']}% | "
                  f"燃料消耗 {b['fuelConsumption']} | 低位发热量 {b['fuelLowHeat']} | 燃料碳 {b['fuelCarbon']}%")
        print()

        # 5. 上传外购台账
        _section("步骤 5/8  上传外购台账 Excel（3 批次）")
        r = client.post("/api/purchased/upload",
                        files={"file": ("purchased_ledger.xlsx", _build_purchased_excel(),
                                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
        _kv("HTTP 状态", r.status_code)
        body = r.json()
        doc = body["document"]
        _kv("文件名", doc["originalFilename"])
        _kv("文件大小", f'{doc["fileSize"]} 字节')
        _kv("文档类型", doc["documentType"])
        _kv("保存路径", doc["savedPath"])
        _kv("导入条数", doc["importedCount"])
        _kv("会话 ID", doc["uploadSessionId"])
        pur_session = doc["uploadSessionId"]
        print("  批次预览：")
        for b in body["batches"]:
            print(f"    {b['batchNo']} | {b['purchaseDate']} | {b['supplier']} | "
                  f"采购 {b['quantity']}t @ {b['unitPrice']}元/t | CaO {b['caoContent']}%")
        print()

        # 6. 下载模板（保存到 data/sample/）
        _section("步骤 6/8  下载自产/外购台账模板")
        r1 = client.get("/api/template/self-produced")
        r2 = client.get("/api/template/purchased")
        _kv("自产模板 HTTP", r1.status_code)
        _kv("自产模板路径", "data/sample/self_produced_template.xlsx")
        _kv("外购模板 HTTP", r2.status_code)
        _kv("外购模板路径", "data/sample/purchased_template.xlsx")
        print()

        # 7. 查询已上传文档列表
        _section("步骤 7/8  查询已上传文档列表")
        r = client.get("/api/upload-documents")
        _kv("HTTP 状态", r.status_code)
        _kv("文档总数", r.json()["total"])
        for item in r.json()["items"]:
            type_label = "自产" if item["documentType"] == "self_produced" else "外购"
            print(f"    #{item['id']}  [{type_label}]  {item['originalFilename']}  "
                  f"{item['fileSize']}B  {item['importedCount']}条  {item['uploadedAt']}")
            print(f"          保存路径: {item['savedPath']}")
        print()

        # 8. 执行测算
        _section("步骤 8/8  执行碳成本综合测算")
        r = client.post(f"/api/calculation/run"
                        f"?self_session_id={self_session}&purchased_session_id={pur_session}")
        _kv("HTTP 状态", r.status_code)
        d = r.json()

        # ── 基础信息 ──
        _line()
        _kv("碳价", d["carbonPrice"], "元/tCO₂")
        _kv("测算时间(UTC)", d["calcTime"])

        # ── 常量 ──
        c = d["constants"]
        _line()
        print("  计算常量：")
        _kv("  碳氧化率", c["carbonOxidationRate"])
        _kv("  C→CO₂ 系数", c["cToCo2Factor"])
        _kv("  CaCO₃→CO₂ 系数", c["caco3ToCo2Factor"])

        # ── 自产结果 ──
        _line()
        print("  ┌─── 自产测算结果 ───")
        sp = d["selfProduced"]
        _kv("  │ 单位实物成本", sp["unitPhysicalCost"], "元/t有效CaO")
        _kv("  │ 单位碳成本", sp["unitCarbonCost"], "元/t有效CaO")
        _kv("  │ 单位综合成本", sp["unitComprehensiveCost"], "元/t有效CaO")
        _kv("  │ 加权平均CaO", sp["weightedAvgCao"], "%")
        _kv("  │ 总有效CaO", sp["totalEffectiveCao"], "t")
        _kv("  │ 总CO₂排放", sp["totalCo2Emission"], "t")
        _kv("  │ 总碳成本", sp["totalCarbonCost"], "元")
        _kv("  │ 分解排放", sp["decompositionEmission"], "t")
        _kv("  │ 燃烧排放", sp["combustionEmission"], "t")
        _kv("  │ 总产量", sp["totalOutput"], "t")
        _kv("  │ 批次数", sp["batchCount"])

        print("  │ 批次明细：")
        for b in sp["batchDetails"]:
            print(f"  │   {b['batchNo']} | 产量 {b['output']}t | CaO {b['caoContent']}% "
                  f"| 分解 {b['decompositionEmission']}t | 燃烧 {b['combustionEmission']}t "
                  f"| 批次排放 {b['batchEmission']}t | 有效CaO {b['effectiveCao']}t")

        # ── 外购结果 ──
        _line()
        print("  ┌─── 外购测算结果 ───")
        pu = d["purchased"]
        _kv("  │ 单位实物成本", pu["unitPhysicalCost"], "元/t有效CaO")
        _kv("  │ 单位碳成本", pu["unitCarbonCost"], "元/t有效CaO")
        _kv("  │ 单位综合成本", pu["unitComprehensiveCost"], "元/t有效CaO")
        _kv("  │ 总有效CaO", pu["totalEffectiveCao"], "t")
        _kv("  │ 总采购量", pu["totalQuantity"], "t")
        _kv("  │ 批次数", pu["batchCount"])

        print("  │ 批次明细：")
        for b in pu["batchDetails"]:
            print(f"  │   {b['batchNo']} | {b['supplier']} | 采购 {b['quantity']}t "
                  f"@ {b['unitPrice']}元/t | CaO {b['caoContent']}% "
                  f"| 单位实物成本 {b['unitPhysicalCost']}元/t | 有效CaO {b['effectiveCao']}t")

        # ── 对比结论 ──
        _line()
        print("  ┌─── 对比结论 ───")
        cmp = d["comparison"]
        _kv("  │ 更优方案", cmp["betterLabel"])
        _kv("  │ 成本差异", cmp["difference"], "元/t有效CaO")
        _kv("  │ 每吨节省", cmp["savingPerTonCao"], "元/t有效CaO")
        _kv("  │ 降幅比例", cmp["savingPercentage"], "%")

        # ── 优缺点分析 ──
        _line()
        print("  ┌─── 优缺点分析 ───")
        _print_pros_cons("自产", d["prosAndCons"]["selfProduced"])
        _print_pros_cons("外购", d["prosAndCons"]["purchased"])

    # 清理
    _line("═")
    print("  演示完成")
    _line("═")
    # 重置内存存储，避免影响后续运行
    store.reset()


if __name__ == "__main__":
    main()
