"""Pydantic 数据契约（全部接口入参/出参）。

所有响应字段使用 camelCase 别名输出，同时兼容 snake_case 入参。
"""
import warnings

from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

# Pydantic 2.13 在 alias_generator + Field() 组合下会误报告警，功能不受影响
try:
    from pydantic.warnings import UnsupportedFieldAttributeWarning
    warnings.filterwarnings("ignore", category=UnsupportedFieldAttributeWarning)
except ImportError:
    warnings.filterwarnings("ignore", message="The '.*' attribute with value .* was provided to the")


# 通用配置：序列化时使用 camelCase 别名，同时兼容 snake_case 入参
_CAMEL_CONFIG = ConfigDict(
    from_attributes=True,
    alias_generator=to_camel,
    populate_by_name=True,
)


# ── 碳市场 ──────────────────────────────────────────────

class CarbonMarketConfigOut(BaseModel):
    model_config = _CAMEL_CONFIG

    market_type: str
    carbon_price: Decimal  # 由品种自动同步，不入库存储
    updated_at: Optional[datetime] = None

class CarbonMarketConfigUpdate(BaseModel):
    model_config = _CAMEL_CONFIG

    market_type: str = Field(..., description="碳市场品种（从预设列表中选择）")

class CarbonPriceOut(BaseModel):
    model_config = _CAMEL_CONFIG

    market_type: str
    carbon_price: Decimal
    preset_prices: Dict[str, float] = Field(default_factory=dict)


# ── 通用分页 ────────────────────────────────────────────

class PaginatedMeta(BaseModel):
    model_config = _CAMEL_CONFIG

    page: int
    page_size: int
    total: int
    total_pages: int


# ── 自产 ────────────────────────────────────────────────

class SelfProducedConfigOut(BaseModel):
    model_config = _CAMEL_CONFIG

    unit_full_cost: Decimal
    updated_at: Optional[datetime] = None

class SelfProducedConfigUpdate(BaseModel):
    model_config = _CAMEL_CONFIG

    unit_full_cost: Decimal = Field(..., ge=0, description="自产生石灰单位完全成本（元/t）")

class SelfProducedRecordBase(BaseModel):
    model_config = _CAMEL_CONFIG

    batch_no: str
    production_date: date
    output: Decimal = Field(..., ge=0, description="生石灰产量（t）")
    cao_content: Decimal = Field(..., ge=0, le=100, description="有效CaO含量（%）")
    limestone_consumption: Decimal = Field(..., ge=0, description="石灰石消耗量（t）")
    limestone_caco3: Decimal = Field(..., ge=0, le=100, description="石灰石CaCO₃含量（%）")
    fuel_consumption: Decimal = Field(..., ge=0, description="窑炉燃料消耗量（t）")
    fuel_low_heat: Decimal = Field(..., ge=0, description="燃料低位发热量")
    fuel_carbon: Decimal = Field(..., ge=0, le=100, description="燃料碳含量（%）")

class SelfProducedRecordCreate(SelfProducedRecordBase):
    pass

class SelfProducedRecordUpdate(SelfProducedRecordBase):
    pass

class SelfProducedRecordOut(SelfProducedRecordBase):
    id: int
    upload_session_id: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

class SelfProducedRecordsPage(BaseModel):
    model_config = _CAMEL_CONFIG

    items: List[SelfProducedRecordOut]
    meta: PaginatedMeta

class SelfProducedSummary(BaseModel):
    model_config = _CAMEL_CONFIG

    total_output: Decimal = Field(Decimal("0"), description="生石灰总产量（t）")
    batch_count: int = Field(0, description="台账批次数")


# ── 外购 ────────────────────────────────────────────────

class PurchasedRecordBase(BaseModel):
    model_config = _CAMEL_CONFIG

    batch_no: str
    purchase_date: date
    supplier: str
    quantity: Decimal = Field(..., ge=0, description="采购数量（t）")
    unit_price: Decimal = Field(..., ge=0, description="生石灰综合进厂单价（元/t）")
    cao_content: Decimal = Field(..., ge=0, le=100, description="有效CaO含量（%）")

class PurchasedRecordCreate(PurchasedRecordBase):
    pass

class PurchasedRecordUpdate(PurchasedRecordBase):
    pass

class PurchasedRecordOut(PurchasedRecordBase):
    id: int
    upload_session_id: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

class PurchasedRecordsPage(BaseModel):
    model_config = _CAMEL_CONFIG

    items: List[PurchasedRecordOut]
    meta: PaginatedMeta

class PurchasedSummary(BaseModel):
    model_config = _CAMEL_CONFIG

    total_quantity: Decimal = Field(Decimal("0"), description="采购总数量（t）")
    batch_count: int = Field(0, description="台账批次数")


# ── 测算结果 ────────────────────────────────────────────

class SelfProducedBatchDetail(BaseModel):
    model_config = _CAMEL_CONFIG

    batch_no: str
    production_date: date
    output: float
    cao_content: float
    decomposition_emission: float
    combustion_emission: float
    batch_emission: float
    effective_cao: float

class PurchasedBatchDetail(BaseModel):
    model_config = _CAMEL_CONFIG

    batch_no: str
    purchase_date: date
    supplier: str
    quantity: float
    unit_price: float
    cao_content: float
    unit_physical_cost: float
    effective_cao: float

class SelfProducedResult(BaseModel):
    model_config = _CAMEL_CONFIG

    unit_physical_cost: float
    unit_carbon_cost: float
    unit_comprehensive_cost: float
    weighted_avg_cao: float
    total_effective_cao: float
    total_co2_emission: float
    total_carbon_cost: float
    decomposition_emission: float
    combustion_emission: float
    unit_full_cost: float
    total_output: float
    batch_count: int
    batch_details: List[SelfProducedBatchDetail]

class PurchasedResult(BaseModel):
    model_config = _CAMEL_CONFIG

    unit_physical_cost: float
    unit_carbon_cost: float
    unit_comprehensive_cost: float
    total_effective_cao: float
    total_quantity: float
    batch_count: int
    batch_details: List[PurchasedBatchDetail]

class ComparisonResult(BaseModel):
    model_config = _CAMEL_CONFIG

    difference: float
    better_option: str
    better_label: str
    saving_per_ton_cao: float
    saving_percentage: float


# ── 上传文档 ────────────────────────────────────────────

class UploadDocumentOut(BaseModel):
    """单条上传文档信息。"""
    model_config = _CAMEL_CONFIG

    id: int
    upload_session_id: str
    document_type: str = Field(..., description="文档类型：self_produced=自产台账；purchased=外购台账")
    original_filename: str
    saved_path: Optional[str] = Field(None, description="服务器保存路径（英文文件名）")
    file_size: int = Field(..., description="文件大小（字节）")
    imported_count: int = Field(..., description="导入记录数")
    uploaded_at: datetime

class UploadDocumentListOut(BaseModel):
    """上传文档列表。"""
    model_config = _CAMEL_CONFIG

    items: List[UploadDocumentOut]
    total: int


# ── 上传批次预览 ────────────────────────────────────────

class SelfProducedBatchPreview(BaseModel):
    """自产台账单条批次预览（上传响应中返回，字段与导入模板一致）。"""
    model_config = _CAMEL_CONFIG

    batch_no: str = Field(..., description="生产批次")
    production_date: date = Field(..., description="生产日期")
    output: float = Field(..., description="生石灰产量（t）")
    cao_content: float = Field(..., description="自产石灰有效CaO含量（%）")
    limestone_consumption: float = Field(..., description="石灰石消耗量")
    limestone_caco3: float = Field(..., description="石灰石CaCO3含量（%）")
    fuel_consumption: float = Field(..., description="窑炉燃料消耗")
    fuel_low_heat: float = Field(..., description="燃料低位发热量")
    fuel_carbon: float = Field(..., description="燃料碳含量（%）")


class PurchasedBatchPreview(BaseModel):
    """外购台账单条批次预览（上传响应中返回）。"""
    model_config = _CAMEL_CONFIG

    batch_no: str
    purchase_date: date
    supplier: str
    quantity: float = Field(..., description="采购量（t）")
    unit_price: float = Field(..., description="单价（元/t）")
    cao_content: float = Field(..., description="CaO 含量（%）")
