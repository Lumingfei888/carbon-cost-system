"""路由（与前端碳成本综合测算模块对齐，含上传会话隔离与文档管理）。

接口清单：
- 碳市场品种配置：GET/PUT /api/carbon-market、GET /api/carbon-price
- 自产数据管理：POST /api/self-produced/upload、GET/PUT /api/self-produced/config
- 外购数据管理：POST /api/purchased/upload
- 上传文档管理：GET /api/upload-documents（按类型筛选历史文档列表）
- 测算：POST /api/calculation/run（自动配对最新上传，或按 session 精确指定）

所有响应 JSON 键名使用 camelCase 命名。
"""
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse

from func.constants import PRESET_CARBON_MARKETS, is_preset_market
from func.excel import (PURCHASED_COLUMNS, SELF_PRODUCED_COLUMNS, build_purchased_template,
    build_self_produced_template, parse_workbook)
from func.store import store, SelfProducedConfig
from .schemas import (CarbonMarketConfigOut, CarbonMarketConfigUpdate, CarbonPriceOut,
    PurchasedBatchPreview, SelfProducedBatchPreview, SelfProducedConfigOut,
    SelfProducedConfigUpdate, UploadDocumentListOut, UploadDocumentOut)
from func.services import (get_carbon_config, get_self_produced_config,
    resolve_carbon_price, run_full_calculation, update_carbon_market,
    update_self_produced_config)

# ── 文件存储目录 ───────────────────────────────────────
# data/self_produced  上传的自产台账
# data/purchased      上传的外购台账
# data/sample         模板文件
_DATA_DIR = Path("data")
_SELF_PRODUCED_DIR = _DATA_DIR / "self_produced"
_PURCHASED_DIR = _DATA_DIR / "purchased"
_SAMPLE_DIR = _DATA_DIR / "sample"


def _ensure_dirs() -> None:
    """确保数据目录存在（启动与上传时调用）。"""
    for d in (_SELF_PRODUCED_DIR, _PURCHASED_DIR, _SAMPLE_DIR):
        d.mkdir(parents=True, exist_ok=True)


def _save_uploaded_file(content: bytes, target_dir: Path, session_id: str) -> str:
    """将上传的 Excel 内容保存到目标目录，文件名使用英文+会话ID。

    返回相对路径（POSIX 风格），便于跨平台存储与展示。
    """
    _ensure_dirs()
    filename = f"{target_dir.name}_{session_id}.xlsx"
    target_path = target_dir / filename
    target_path.write_bytes(content)
    return target_path.as_posix()


def _generate_session_id() -> str:
    """生成上传会话ID（时间序列）：YYYYMMDDHHMMSS + 8位UUID短码，保证唯一且有序。"""
    return datetime.now().strftime("%Y%m%d%H%M%S") + "-" + uuid4().hex[:8]


# ── 碳市场品种配置 ─────────────────────────────────────

carbon_router = APIRouter(prefix="/api", tags=["碳市场品种配置"])

@carbon_router.get("/carbon-market", response_model=CarbonMarketConfigOut,
    response_model_by_alias=True)
def get_carbon_market():
    """查询当前碳市场品种与碳价（碳价自动同步）。"""
    cfg = get_carbon_config()
    return CarbonMarketConfigOut(market_type=cfg.market_type,
        carbon_price=resolve_carbon_price(), updated_at=cfg.updated_at)

@carbon_router.put("/carbon-market", response_model=CarbonMarketConfigOut,
    response_model_by_alias=True)
def update_carbon_market_endpoint(payload: CarbonMarketConfigUpdate):
    """切换碳市场品种，碳价由系统自动同步。"""
    market_type = payload.market_type.strip()
    if not is_preset_market(market_type):
        raise HTTPException(status_code=400,
            detail=f"未知的碳市场品种: {market_type}（可选: {list(PRESET_CARBON_MARKETS.keys())}）")
    cfg = update_carbon_market(market_type)
    return CarbonMarketConfigOut(market_type=cfg.market_type,
        carbon_price=PRESET_CARBON_MARKETS[market_type], updated_at=cfg.updated_at)

@carbon_router.get("/carbon-price", response_model=CarbonPriceOut,
    response_model_by_alias=True)
def get_carbon_price():
    """查询当前碳价与预设品种列表。"""
    cfg = get_carbon_config()
    price = resolve_carbon_price()
    return CarbonPriceOut(market_type=cfg.market_type, carbon_price=price,
        preset_prices=dict(PRESET_CARBON_MARKETS))


# ── 自产数据管理 ──────────────────────────────────────

self_router = APIRouter(prefix="/api/self-produced", tags=["自产数据管理"])

@self_router.get("/config", response_model=SelfProducedConfigOut,
    response_model_by_alias=True)
def get_self_config():
    """查询自产配置（含自产生石灰单位完全成本）。"""
    return get_self_produced_config()

@self_router.put("/config", response_model=SelfProducedConfigOut,
    response_model_by_alias=True)
def update_self_config(payload: SelfProducedConfigUpdate):
    """数值型输入更新自产生石灰单位完全成本（元/t）。

    前端使用数值型输入框（number input），后端通过 Pydantic 的 ge=0 校验非负。
    """
    return update_self_produced_config(payload.unit_full_cost)


@self_router.post("/upload")
def upload_self_excel(file: UploadFile = File(...)):
    """上传自产台账 Excel 文件并导入内存存储。

    每次上传生成一个唯一的 upload_session_id（时间序列），写入本批所有记录，
    同时记录文件元数据，响应中返回完整文档信息。
    原始 Excel 保存到 data/self_produced/ 目录，文件名使用英文+会话ID。
    """
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="仅支持 .xlsx 格式的 Excel 文件")
    content = file.file.read()
    try:
        records = parse_workbook(content, SELF_PRODUCED_COLUMNS)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    session_id = _generate_session_id()
    objs = store.add_self_ledgers(session_id, records)
    saved_path = _save_uploaded_file(content, _SELF_PRODUCED_DIR, session_id)
    doc = store.add_upload_document(session_id, "self_produced",
        file.filename, len(content), len(objs), saved_path)
    batches = [SelfProducedBatchPreview(batch_no=o.batch_no,
        production_date=o.production_date, output=float(o.output),
        cao_content=float(o.cao_content),
        limestone_consumption=float(o.limestone_consumption),
        limestone_caco3=float(o.limestone_caco3),
        fuel_consumption=float(o.fuel_consumption),
        fuel_low_heat=float(o.fuel_low_heat),
        fuel_carbon=float(o.fuel_carbon)).model_dump(by_alias=True) for o in objs]
    return {"success": True, "message": f"成功导入 {len(objs)} 条自产台账记录（会话: {session_id}）",
        "document": UploadDocumentOut.model_validate(doc).model_dump(by_alias=True),
        "batches": batches}


# ── 外购数据管理 ──────────────────────────────────────

purchased_router = APIRouter(prefix="/api/purchased", tags=["外购数据管理"])

@purchased_router.post("/upload")
def upload_purchased_excel(file: UploadFile = File(...)):
    """上传外购台账 Excel 文件并导入内存存储。

    每次上传生成一个唯一的 upload_session_id（时间序列），写入本批所有记录，
    同时记录文件元数据，响应中返回完整文档信息。
    原始 Excel 保存到 data/purchased/ 目录，文件名使用英文+会话ID。
    """
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="仅支持 .xlsx 格式的 Excel 文件")
    content = file.file.read()
    try:
        records = parse_workbook(content, PURCHASED_COLUMNS)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    session_id = _generate_session_id()
    objs = store.add_purchased_ledgers(session_id, records)
    saved_path = _save_uploaded_file(content, _PURCHASED_DIR, session_id)
    doc = store.add_upload_document(session_id, "purchased",
        file.filename, len(content), len(objs), saved_path)
    batches = [PurchasedBatchPreview(batch_no=o.batch_no,
        purchase_date=o.purchase_date, supplier=o.supplier,
        quantity=float(o.quantity), unit_price=float(o.unit_price),
        cao_content=float(o.cao_content)).model_dump(by_alias=True) for o in objs]
    return {"success": True, "message": f"成功导入 {len(objs)} 条外购台账记录（会话: {session_id}）",
        "document": UploadDocumentOut.model_validate(doc).model_dump(by_alias=True),
        "batches": batches}


# ── 模板下载 ──────────────────────────────────────────

template_router = APIRouter(prefix="/api/template", tags=["模板下载"])


@template_router.get("/self-produced")
def download_self_produced_template():
    """下载自产台账导入模板。

    模板同时保存到 data/sample/self_produced_template.xlsx，方便离线取用。
    """
    _ensure_dirs()
    buf = build_self_produced_template()
    sample_path = _SAMPLE_DIR / "self_produced_template.xlsx"
    sample_path.write_bytes(buf.getvalue())
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="self_produced_template.xlsx"'})


@template_router.get("/purchased")
def download_purchased_template():
    """下载外购台账导入模板。

    模板同时保存到 data/sample/purchased_template.xlsx，方便离线取用。
    """
    _ensure_dirs()
    buf = build_purchased_template()
    sample_path = _SAMPLE_DIR / "purchased_template.xlsx"
    sample_path.write_bytes(buf.getvalue())
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="purchased_template.xlsx"'})


# ── 上传文档管理 ──────────────────────────────────────

doc_router = APIRouter(prefix="/api/upload-documents", tags=["上传文档管理"])

@doc_router.get("", response_model=UploadDocumentListOut, response_model_by_alias=True)
def list_upload_documents(document_type: Optional[str] = Query(None,
        description="文档类型筛选：self_produced=自产台账；purchased=外购台账；不传则返回全部")):
    """查询已上传的文档列表，支持按类型筛选，按上传时间倒序返回。"""
    if document_type:
        if document_type not in ("self_produced", "purchased"):
            raise HTTPException(status_code=400,
                detail="document_type 仅支持 self_produced 或 purchased")
    items = store.list_upload_documents(document_type)
    return {"items": items, "total": len(items)}


# ── 测算 ─────────────────────────────────────────────

calc_router = APIRouter(prefix="/api/calculation", tags=["测算"])

def _build_pros_and_cons(self_result, purchased_result, comparison):
    """根据测算结果动态生成自产与外购的优缺点列表。

    CaO 加权口径说明：自产 weightedAvgCao 按产量(output)加权；
    外购此处同样按采购量(quantity)加权计算，保证两侧口径一致、可比。

    输入参数均为 camelCase 键名的 dict（由 model_dump(by_alias=True) 生成）。
    """
    self_cost = self_result["unitComprehensiveCost"]
    pur_cost = purchased_result["unitComprehensiveCost"]
    self_cao = self_result["weightedAvgCao"]
    # 外购按采购量加权的平均 CaO（与自产按产量加权口径一致）
    pur_total_qty = sum(d["quantity"] for d in purchased_result["batchDetails"])
    pur_weighted_cao = (sum(d["caoContent"] * d["quantity"] for d in purchased_result["batchDetails"])
                        / pur_total_qty) if pur_total_qty > 0 else 0.0
    pur_weighted_cao = round(pur_weighted_cao, 2)

    # ── 自产优缺点 ──
    self_pros, self_cons = [], []
    if comparison["betterOption"] == "self_produced":
        self_pros.append(f"单位综合成本更低，相较外购节省 {comparison['savingPerTonCao']} 元/吨有效CaO"
                         f"（降幅 {comparison['savingPercentage']}%）")
    elif comparison["betterOption"] == "purchased" and comparison["savingPerTonCao"] > 0:
        self_cons.append(f"单位综合成本更高，相较外购高出 {round(self_cost - pur_cost, 2)} 元/吨有效CaO")
    else:
        # 两者持平
        self_pros.append("单位综合成本与外购持平")
    if self_cao >= pur_weighted_cao:
        self_pros.append(f"产品有效 CaO 含量较高（{self_cao}%），质量稳定可控")
    else:
        self_cons.append(f"产品有效 CaO 含量（{self_cao}%）低于外购加权水平（{pur_weighted_cao}%）")
    self_pros.append("生产过程自主可控，不依赖外部供应商，供应稳定性强")
    self_pros.append("可结合企业自有矿山与窑炉调度，长期成本可控")
    self_cons.append(f"需承担碳排放履约成本（合计 {self_result['totalCarbonCost']} 元，"
                     f"CO₂ 排放 {self_result['totalCo2Emission']} t）")
    self_cons.append("窑炉等固定资产投入大，运维需专业技术人员")
    self_cons.append("受燃料价格与碳价双重波动影响")

    # ── 外购优缺点 ──
    pur_pros, pur_cons = [], []
    if comparison["betterOption"] == "purchased" and comparison["savingPerTonCao"] > 0:
        pur_pros.append(f"单位综合成本更低，相较自产节省 {comparison['savingPerTonCao']} 元/吨有效CaO"
                        f"（降幅 {comparison['savingPercentage']}%）")
    elif comparison["betterOption"] == "self_produced":
        pur_cons.append(f"单位综合成本更高，相较自产高出 {round(pur_cost - self_cost, 2)} 元/吨有效CaO")
    else:
        # 两者持平
        pur_pros.append("单位综合成本与自产持平")
    if pur_weighted_cao > self_cao:
        pur_pros.append(f"有效 CaO 加权含量较高（{pur_weighted_cao}%），品质有优势")
    else:
        pur_cons.append(f"有效 CaO 加权含量（{pur_weighted_cao}%）低于自产（{self_cao}%）")
    pur_pros.append("无需固定资产投资，前期投入低，运营灵活")
    pur_pros.append("碳排放责任主要由供应商承担（范围三外），企业碳履约压力小")
    pur_pros.append("管理简单，无需窑炉运维")
    pur_cons.append("依赖外部供应商，供应稳定性受市场与运输影响")
    pur_cons.append("质量批次间可能波动，需加强进厂检验")
    pur_cons.append("价格受市场供需影响，长期成本不可控")

    return {
        "selfProduced": {"pros": self_pros, "cons": self_cons},
        "purchased": {"pros": pur_pros, "cons": pur_cons},
    }

@calc_router.post("/run")
def run_calculation(self_session_id: Optional[str] = Query(None,
        description="自产台账上传会话ID，不传则取最新一次自产上传"),
    purchased_session_id: Optional[str] = Query(None,
        description="外购台账上传会话ID，不传则取最新一次外购上传"),
    carbon_price: Optional[float] = Query(None, ge=0,
        description="碳价（元/tCO₂），不传则取当前碳市场品种自动同步的碳价"),
    unit_full_cost: Optional[float] = Query(None, ge=0,
        description="自产生石灰单位完全成本（元/t），不传则取当前自产配置")):
    """执行测算，返回自产/外购计算结果、对比及优缺点分析。

    会话隔离：通过 self_session_id / purchased_session_id 精确指定要计算的上传批次，
    保证每个用户/每次上传的结果互不串数据。不传则自动取各自最新一次上传的会话。

    参数覆盖：carbon_price / unit_full_cost 可覆盖全局配置，用于情景分析，
    不传则使用当前配置值。
    """
    # 解析自产会话
    if self_session_id is None:
        self_session_id = store.latest_self_session_id()
    if self_session_id is None:
        raise HTTPException(status_code=400, detail="尚无自产台账数据，请先上传自产表。")
    self_records = store.get_self_ledgers_by_session(self_session_id)
    if not self_records:
        raise HTTPException(status_code=400,
            detail=f"自产台账会话 {self_session_id} 不存在或无数据，请检查 session_id。")

    # 解析外购会话
    if purchased_session_id is None:
        purchased_session_id = store.latest_purchased_session_id()
    if purchased_session_id is None:
        raise HTTPException(status_code=400, detail="尚无外购台账数据，请先上传外购表。")
    purchased_records = store.get_purchased_ledgers_by_session(purchased_session_id)
    if not purchased_records:
        raise HTTPException(status_code=400,
            detail=f"外购台账会话 {purchased_session_id} 不存在或无数据，请检查 session_id。")

    # 碳价：传参覆盖 > 全局配置
    if carbon_price is None:
        carbon_price = resolve_carbon_price()
    # 自产成本：传参覆盖 > 全局配置
    if unit_full_cost is None:
        self_config = get_self_produced_config()
    else:
        self_config = SelfProducedConfig(unit_full_cost=Decimal(str(unit_full_cost)))
    try:
        result = run_full_calculation(self_records=self_records,
            purchased_records=purchased_records, self_config=self_config,
            carbon_price=carbon_price)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # 追加优缺点分析 + 会话归属信息
    result["prosAndCons"] = _build_pros_and_cons(
        result["selfProduced"], result["purchased"], result["comparison"])
    result["session"] = {"selfSessionId": self_session_id,
        "purchasedSessionId": purchased_session_id}

    store.add_calculation_result(
        result_json=json.dumps(result, ensure_ascii=False),
        carbon_price=carbon_price)
    return result
