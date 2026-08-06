"""内存数据存储（替代数据库）。

使用 dataclass + 全局列表保存所有数据，进程启动时写入示例数据。
进程结束后数据丢失，适合演示与测试。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import List, Optional


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ── 数据模型（dataclass） ────────────────────────────────

@dataclass
class CarbonMarketConfig:
    """碳市场品种配置（单行）。"""
    id: int = 1
    market_type: str = "CEA综合"
    updated_at: Optional[datetime] = None


@dataclass
class SelfProducedConfig:
    """自产基础配置（单行）。"""
    id: int = 1
    unit_full_cost: Decimal = field(default_factory=lambda: Decimal("269"))
    updated_at: Optional[datetime] = None


@dataclass
class SelfProducedLedger:
    """自产生石灰台账记录。"""
    id: int
    upload_session_id: str
    batch_no: str
    production_date: date
    output: Decimal
    cao_content: Decimal
    limestone_consumption: Decimal
    limestone_caco3: Decimal
    fuel_consumption: Decimal
    fuel_low_heat: Decimal
    fuel_carbon: Decimal
    created_at: Optional[datetime] = None


@dataclass
class PurchasedLedger:
    """外购石灰台账记录。"""
    id: int
    upload_session_id: str
    batch_no: str
    purchase_date: date
    supplier: str
    quantity: Decimal
    unit_price: Decimal
    cao_content: Decimal
    created_at: Optional[datetime] = None


@dataclass
class CalculationResult:
    """测算结果存档。"""
    id: int
    result_json: str
    carbon_price: float
    created_at: Optional[datetime] = None


@dataclass
class UploadDocument:
    """上传文档元数据。"""
    id: int
    upload_session_id: str
    document_type: str  # self_produced / purchased
    original_filename: str
    saved_path: Optional[str]
    file_size: int
    imported_count: int
    uploaded_at: datetime


# ── 全局内存存储 ─────────────────────────────────────────

class _Store:
    """全局内存存储，所有数据保存在内存列表中。"""

    def __init__(self):
        self.carbon_market_config: CarbonMarketConfig = CarbonMarketConfig(
            id=1, market_type="CEA综合", updated_at=_utcnow())
        self.self_produced_config: SelfProducedConfig = SelfProducedConfig(
            id=1, unit_full_cost=Decimal("269"), updated_at=_utcnow())
        self.self_ledgers: List[SelfProducedLedger] = []
        self.purchased_ledgers: List[PurchasedLedger] = []
        self.upload_documents: List[UploadDocument] = []
        self.calculation_results: List[CalculationResult] = []
        self._next_self_id = 1
        self._next_pur_id = 1
        self._next_doc_id = 1
        self._next_calc_id = 1

    def reset(self) -> None:
        """清空并重新初始化（主要用于测试隔离）。"""
        self.__init__()

    def seed_sample(self) -> None:
        """写入示例数据（启动时调用一次）。"""
        if self.self_ledgers:
            return
        now = _utcnow()
        self.self_ledgers = [
            SelfProducedLedger(
                id=1, upload_session_id="SAMPLE-SELF-20260601",
                batch_no="SC-2026-0601", production_date=date(2026, 6, 1),
                output=Decimal("4200"), cao_content=Decimal("91.2"),
                limestone_consumption=Decimal("7560"), limestone_caco3=Decimal("96.5"),
                fuel_consumption=Decimal("520"), fuel_low_heat=Decimal("25.0"),
                fuel_carbon=Decimal("52"), created_at=now),
            SelfProducedLedger(
                id=2, upload_session_id="SAMPLE-SELF-20260601",
                batch_no="SC-2026-0608", production_date=date(2026, 6, 8),
                output=Decimal("3850"), cao_content=Decimal("90.5"),
                limestone_consumption=Decimal("7010"), limestone_caco3=Decimal("95.8"),
                fuel_consumption=Decimal("485"), fuel_low_heat=Decimal("24.5"),
                fuel_carbon=Decimal("50"), created_at=now),
            SelfProducedLedger(
                id=3, upload_session_id="SAMPLE-SELF-20260601",
                batch_no="SC-2026-0615", production_date=date(2026, 6, 15),
                output=Decimal("4100"), cao_content=Decimal("92.0"),
                limestone_consumption=Decimal("7380"), limestone_caco3=Decimal("97.0"),
                fuel_consumption=Decimal("505"), fuel_low_heat=Decimal("25.5"),
                fuel_carbon=Decimal("51"), created_at=now),
        ]
        self._next_self_id = 4

        self.purchased_ledgers = [
            PurchasedLedger(
                id=1, upload_session_id="SAMPLE-PUR-20260601",
                batch_no="CG-2026-0603", purchase_date=date(2026, 6, 3),
                supplier="冀东石灰", quantity=Decimal("2800"),
                unit_price=Decimal("312"), cao_content=Decimal("89.5"),
                created_at=now),
            PurchasedLedger(
                id=2, upload_session_id="SAMPLE-PUR-20260601",
                batch_no="CG-2026-0610", purchase_date=date(2026, 6, 10),
                supplier="太行熔剂", quantity=Decimal("3200"),
                unit_price=Decimal("298"), cao_content=Decimal("91.0"),
                created_at=now),
            PurchasedLedger(
                id=3, upload_session_id="SAMPLE-PUR-20260601",
                batch_no="CG-2026-0618", purchase_date=date(2026, 6, 18),
                supplier="冀东石灰", quantity=Decimal("2500"),
                unit_price=Decimal("305"), cao_content=Decimal("90.2"),
                created_at=now),
        ]
        self._next_pur_id = 4

    # ── 自产台账 ──

    def add_self_ledgers(self, session_id: str, records: List[dict]) -> List[SelfProducedLedger]:
        now = _utcnow()
        objs = []
        for r in records:
            obj = SelfProducedLedger(
                id=self._next_self_id, upload_session_id=session_id,
                created_at=now, **r)
            self.self_ledgers.append(obj)
            self._next_self_id += 1
            objs.append(obj)
        return objs

    def get_self_ledgers_by_session(self, session_id: str) -> List[SelfProducedLedger]:
        return [r for r in self.self_ledgers if r.upload_session_id == session_id]

    def latest_self_session_id(self) -> Optional[str]:
        if not self.self_ledgers:
            return None
        return self.self_ledgers[-1].upload_session_id

    # ── 外购台账 ──

    def add_purchased_ledgers(self, session_id: str, records: List[dict]) -> List[PurchasedLedger]:
        now = _utcnow()
        objs = []
        for r in records:
            obj = PurchasedLedger(
                id=self._next_pur_id, upload_session_id=session_id,
                created_at=now, **r)
            self.purchased_ledgers.append(obj)
            self._next_pur_id += 1
            objs.append(obj)
        return objs

    def get_purchased_ledgers_by_session(self, session_id: str) -> List[PurchasedLedger]:
        return [r for r in self.purchased_ledgers if r.upload_session_id == session_id]

    def latest_purchased_session_id(self) -> Optional[str]:
        if not self.purchased_ledgers:
            return None
        return self.purchased_ledgers[-1].upload_session_id

    # ── 上传文档 ──

    def add_upload_document(self, session_id: str, document_type: str,
            filename: str, file_size: int, imported_count: int,
            saved_path: Optional[str] = None) -> UploadDocument:
        doc = UploadDocument(
            id=self._next_doc_id, upload_session_id=session_id,
            document_type=document_type, original_filename=filename,
            saved_path=saved_path, file_size=file_size,
            imported_count=imported_count, uploaded_at=_utcnow())
        self.upload_documents.append(doc)
        self._next_doc_id += 1
        return doc

    def list_upload_documents(self, document_type: Optional[str] = None) -> List[UploadDocument]:
        items = self.upload_documents
        if document_type:
            items = [d for d in items if d.document_type == document_type]
        # 按id倒序返回
        return sorted(items, key=lambda d: d.id, reverse=True)

    # ── 测算结果 ──

    def add_calculation_result(self, result_json: str, carbon_price: float) -> CalculationResult:
        r = CalculationResult(
            id=self._next_calc_id, result_json=result_json,
            carbon_price=carbon_price, created_at=_utcnow())
        self.calculation_results.append(r)
        self._next_calc_id += 1
        return r


# 全局单例
store = _Store()
