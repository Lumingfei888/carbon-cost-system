"""业务逻辑（全部模块的 service 层，基于内存存储）。"""
from datetime import datetime, timezone
from decimal import Decimal

from .constants import (CACO3_TO_CO2_FACTOR, CARBON_OXIDATION_RATE,
    C_TO_CO2_FACTOR, DEFAULT_CARBON_PRICE, DEFAULT_SELF_PRODUCED_UNIT_COST,
    FINAL_DECIMALS, INTERMEDIATE_DECIMALS, PRESET_CARBON_MARKETS, is_preset_market)
from .store import store, CarbonMarketConfig, SelfProducedConfig
from app.schemas import (ComparisonResult, PurchasedBatchDetail, PurchasedResult,
    SelfProducedBatchDetail, SelfProducedResult)


# ── 碳市场 ──────────────────────────────────────────────

def get_carbon_config() -> CarbonMarketConfig:
    """获取碳市场配置（内存单例）。"""
    return store.carbon_market_config

def resolve_carbon_price() -> float:
    """根据所选品种从预设列表自动同步碳价。"""
    cfg = store.carbon_market_config
    if is_preset_market(cfg.market_type):
        return PRESET_CARBON_MARKETS[cfg.market_type]
    return DEFAULT_CARBON_PRICE

def update_carbon_market(market_type: str) -> CarbonMarketConfig:
    """切换碳市场品种。"""
    cfg = store.carbon_market_config
    cfg.market_type = market_type
    cfg.updated_at = datetime.now(timezone.utc)
    return cfg


# ── 自产配置 ────────────────────────────────────────────

def get_self_produced_config() -> SelfProducedConfig:
    """获取自产配置（内存单例）。"""
    return store.self_produced_config

def update_self_produced_config(unit_full_cost: Decimal) -> SelfProducedConfig:
    """更新自产单位完全成本。"""
    cfg = store.self_produced_config
    cfg.unit_full_cost = unit_full_cost
    cfg.updated_at = datetime.now(timezone.utc)
    return cfg


# ── 测算 ────────────────────────────────────────────────

def _q4(value):
    return Decimal(str(value)).quantize(Decimal(10) ** -INTERMEDIATE_DECIMALS)

def _q2(value):
    return float(Decimal(str(value)).quantize(Decimal(10) ** -FINAL_DECIMALS))

def calculate_self_produced(records, config, carbon_price):
    if not records:
        raise ValueError("请先上传自产台账数据后再进行测算。")
    if carbon_price < 0:
        raise ValueError("碳价不能为负。")
    unit_full_cost = float(config.unit_full_cost)
    if unit_full_cost < 0:
        raise ValueError("自产单位完全成本不能为负。")
    batch_details = []
    total_output = 0.0
    weighted_cao_numerator = 0.0
    total_effective_cao = 0.0
    total_decomposition = 0.0
    total_combustion = 0.0
    for r in records:
        output = float(r.output)
        cao_content = float(r.cao_content)
        limestone = float(r.limestone_consumption)
        caco3 = float(r.limestone_caco3)
        fuel = float(r.fuel_consumption)
        fuel_carbon = float(r.fuel_carbon)
        decomposition = float(_q4(limestone * (caco3 / 100.0) * CACO3_TO_CO2_FACTOR))
        combustion = float(_q4(fuel * (fuel_carbon / 100.0) * CARBON_OXIDATION_RATE * C_TO_CO2_FACTOR))
        batch_emission = float(_q4(decomposition + combustion))
        effective_cao = float(_q4(output * (cao_content / 100.0)))
        total_output += output
        weighted_cao_numerator += output * cao_content
        total_effective_cao += effective_cao
        total_decomposition += decomposition
        total_combustion += combustion
        batch_details.append(SelfProducedBatchDetail(batch_no=r.batch_no, production_date=r.production_date,
            output=_q2(output), cao_content=_q2(cao_content), decomposition_emission=_q2(decomposition),
            combustion_emission=_q2(combustion), batch_emission=_q2(batch_emission), effective_cao=_q2(effective_cao)))
    if total_output <= 0:
        raise ValueError("自产台账总产量为 0，无法计算加权平均 CaO 含量。")
    weighted_avg_cao = float(_q4(weighted_cao_numerator / total_output))
    if weighted_avg_cao <= 0:
        raise ValueError("加权平均有效 CaO 含量为 0，无法计算单位实物成本。")
    unit_physical_cost = float(_q4(unit_full_cost / (weighted_avg_cao / 100.0)))
    total_co2 = float(_q4(total_decomposition + total_combustion))
    total_carbon_cost = float(_q4(total_co2 * carbon_price))
    if total_effective_cao <= 0:
        raise ValueError("自产总有效 CaO 产量为 0，无法计算单位碳成本。")
    unit_carbon_cost = float(_q4(total_carbon_cost / total_effective_cao))
    unit_comprehensive_cost = float(_q4(unit_physical_cost + unit_carbon_cost))
    return SelfProducedResult(unit_physical_cost=_q2(unit_physical_cost), unit_carbon_cost=_q2(unit_carbon_cost),
        unit_comprehensive_cost=_q2(unit_comprehensive_cost), weighted_avg_cao=_q2(weighted_avg_cao),
        total_effective_cao=_q2(total_effective_cao), total_co2_emission=_q2(total_co2),
        total_carbon_cost=_q2(total_carbon_cost), decomposition_emission=_q2(total_decomposition),
        combustion_emission=_q2(total_combustion), unit_full_cost=_q2(unit_full_cost),
        total_output=_q2(total_output), batch_count=len(records), batch_details=batch_details)

def calculate_purchased(records):
    if not records:
        raise ValueError("请先上传外购台账数据后再进行测算。")
    batch_details = []
    total_quantity = 0.0
    total_effective_cao = 0.0
    cost_weighted_numerator = 0.0
    for r in records:
        quantity = float(r.quantity)
        unit_price = float(r.unit_price)
        cao_content = float(r.cao_content)
        if cao_content <= 0:
            raise ValueError(f"采购批次 {r.batch_no} 的有效 CaO 含量为 0，无法计算单位实物成本。")
        effective_cao = float(_q4(quantity * (cao_content / 100.0)))
        unit_cost = float(_q4(unit_price / (cao_content / 100.0)))
        total_quantity += quantity
        total_effective_cao += effective_cao
        cost_weighted_numerator += unit_cost * effective_cao
        batch_details.append(PurchasedBatchDetail(batch_no=r.batch_no, purchase_date=r.purchase_date,
            supplier=r.supplier, quantity=_q2(quantity), unit_price=_q2(unit_price),
            cao_content=_q2(cao_content), unit_physical_cost=_q2(unit_cost), effective_cao=_q2(effective_cao)))
    if total_effective_cao <= 0:
        raise ValueError("外购总有效 CaO 产量为 0，无法计算单位实物成本。")
    unit_physical_cost = float(_q4(cost_weighted_numerator / total_effective_cao))
    return PurchasedResult(unit_physical_cost=_q2(unit_physical_cost), unit_carbon_cost=0.0,
        unit_comprehensive_cost=_q2(unit_physical_cost), total_effective_cao=_q2(total_effective_cao),
        total_quantity=_q2(total_quantity), batch_count=len(records), batch_details=batch_details)

def build_comparison(self_result, purchased_result):
    diff = self_result.unit_comprehensive_cost - purchased_result.unit_comprehensive_cost
    if diff > 0:
        better_option, better_label, saving = "purchased", "外购更优", diff
    elif diff < 0:
        better_option, better_label, saving = "self_produced", "自产更优", -diff
    else:
        better_option, better_label, saving = "purchased", "两者持平", 0.0
    base = max(self_result.unit_comprehensive_cost, purchased_result.unit_comprehensive_cost)
    saving_percentage = (saving / base * 100.0) if base > 0 else 0.0
    return ComparisonResult(difference=round(diff, 2), better_option=better_option,
        better_label=better_label, saving_per_ton_cao=round(saving, 2), saving_percentage=round(saving_percentage, 2))

def run_full_calculation(self_records, purchased_records, self_config, carbon_price):
    self_result = calculate_self_produced(self_records, self_config, carbon_price)
    purchased_result = calculate_purchased(purchased_records)
    comparison = build_comparison(self_result, purchased_result)
    return {
        "selfProduced": self_result.model_dump(mode="json", by_alias=True),
        "purchased": purchased_result.model_dump(mode="json", by_alias=True),
        "comparison": comparison.model_dump(mode="json", by_alias=True),
        "carbonPrice": round(carbon_price, 2),
        "calcTime": datetime.now(timezone.utc).isoformat(),
        "constants": {"carbonOxidationRate": CARBON_OXIDATION_RATE,
            "cToCo2Factor": C_TO_CO2_FACTOR, "caco3ToCo2Factor": CACO3_TO_CO2_FACTOR},
    }
