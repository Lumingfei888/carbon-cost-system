"""计算常量与预设碳市场品种。"""
from __future__ import annotations

# 计算常量（需求 3.2）
CARBON_OXIDATION_RATE = 0.98      # 碳氧化率 98%
C_TO_CO2_FACTOR = 3.667           # C → CO₂ 分子量转换系数 (44/12)
CACO3_TO_CO2_FACTOR = 0.44        # CaCO₃ → CO₂ 分解排放因子 (44/100)

# 精度规则
INTERMEDIATE_DECIMALS = 4         # 中间计算保留 4 位小数
FINAL_DECIMALS = 2                # 最终展示保留 2 位小数

# 预设碳市场品种及初始碳价（元/tCO₂）
PRESET_CARBON_MARKETS = {
    "CEA综合": 86.5,
    "CEA北京": 92.0,
    "CEA上海": 85.0,
    "CEA广东": 82.5,
    "CEA湖北": 78.0,
    "CEA深圳": 88.0,
    "CEA天津": 80.0,
    "CEA福建": 76.0,
}

DEFAULT_CARBON_PRICE = PRESET_CARBON_MARKETS["CEA综合"]  # 默认取综合品种
DEFAULT_SELF_PRODUCED_UNIT_COST = 269.0


def is_preset_market(market_type: str) -> bool:
    """判断是否为预设品种。"""
    return market_type in PRESET_CARBON_MARKETS
