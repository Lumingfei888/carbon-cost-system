"""Excel 模板生成与上传解析工具。"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from typing import Callable, Dict, List
import unicodedata

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill


@dataclass(frozen=True)
class ColumnSpec:
    header: str
    field: str
    parser: Callable[[object], object]


_SUBSCRIPT_MAP = {
    "₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4",
    "₅": "5", "₆": "6", "₇": "7", "₈": "8", "₉": "9",
}


def normalize_header(text: object) -> str:
    """规范化表头文本，增强容错性。

    处理：全角字符 → 半角（NFKC 归一化）、下标数字 → 普通数字、
    去除所有空格、统一小写，使表头匹配更宽松。
    """
    if text is None:
        return ""
    # NFKC 归一化：全角括号/数字/字母/百分号 → 半角
    s = unicodedata.normalize("NFKC", str(text))
    # 下标数字转普通数字（NFKC 不处理下标）
    for sub, normal in _SUBSCRIPT_MAP.items():
        s = s.replace(sub, normal)
    # 去除所有空格并统一小写，提高匹配容错
    s = s.replace(" ", "").strip().lower()
    return s


def _parse_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if value is None or str(value).strip() == "":
        raise ValueError("日期不能为空")
    s = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"日期格式无法识别: {s}（应为 YYYY-MM-DD）")


def _parse_decimal(value: object) -> Decimal:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        raise ValueError("数值不能为空")
    if isinstance(value, bool):
        raise ValueError(f"非法数值: {value}")
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"数值无法识别: {value}") from exc


def _parse_str(value: object) -> str:
    if value is None:
        raise ValueError("文本不能为空")
    s = str(value).strip()
    if s == "":
        raise ValueError("文本不能为空")
    return s


SELF_PRODUCED_COLUMNS: List[ColumnSpec] = [
    ColumnSpec("生产批次", "batch_no", _parse_str),
    ColumnSpec("生产日期", "production_date", _parse_date),
    ColumnSpec("生石灰产量(t)", "output", _parse_decimal),
    ColumnSpec("自产石灰有效CaO含量(%)", "cao_content", _parse_decimal),
    ColumnSpec("石灰石消耗量", "limestone_consumption", _parse_decimal),
    ColumnSpec("石灰石CaCO3含量(%)", "limestone_caco3", _parse_decimal),
    ColumnSpec("窑炉燃料消耗", "fuel_consumption", _parse_decimal),
    ColumnSpec("燃料低位发热量", "fuel_low_heat", _parse_decimal),
    ColumnSpec("燃料碳含量(%)", "fuel_carbon", _parse_decimal),
]

PURCHASED_COLUMNS: List[ColumnSpec] = [
    ColumnSpec("采购批次", "batch_no", _parse_str),
    ColumnSpec("采购日期", "purchase_date", _parse_date),
    ColumnSpec("供应商", "supplier", _parse_str),
    ColumnSpec("采购量(t)", "quantity", _parse_decimal),
    ColumnSpec("单价(元/t)", "unit_price", _parse_decimal),
    ColumnSpec("CaO含量(%)", "cao_content", _parse_decimal),
]


_HEADER_FONT = Font(bold=True, color="FFFFFF")
_HEADER_FILL = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
_HEADER_ALIGN = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _build_template(columns: List[ColumnSpec], sheet_title: str) -> BytesIO:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title
    for idx, spec in enumerate(columns, start=1):
        cell = ws.cell(row=1, column=idx, value=spec.header)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = _HEADER_ALIGN
        ws.column_dimensions[cell.column_letter].width = max(14, len(spec.header) + 4)
    ws.row_dimensions[1].height = 28
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def build_self_produced_template() -> BytesIO:
    return _build_template(SELF_PRODUCED_COLUMNS, "自产台账导入模板")


def build_purchased_template() -> BytesIO:
    return _build_template(PURCHASED_COLUMNS, "外购台账导入模板")


def parse_workbook(file_bytes: bytes, columns: List[ColumnSpec]) -> List[dict]:
    """解析 Excel 字节流，返回记录字典列表。"""
    try:
        wb = load_workbook(BytesIO(file_bytes), data_only=True, read_only=True)
    except Exception as exc:
        raise ValueError(f"无法读取 Excel 文件: {exc}") from exc

    ws = wb.active
    if ws is None:
        raise ValueError("Excel 文件不包含任何工作表")

    rows = ws.iter_rows(values_only=True)
    try:
        header_row = next(rows)
    except StopIteration as exc:
        raise ValueError("Excel 文件为空，缺少表头行") from exc

    norm_headers = [normalize_header(h) for h in header_row]
    expected_norm = {normalize_header(c.header): c for c in columns}

    actual_set = {h for h in norm_headers if h != ""}
    expected_set = set(expected_norm.keys())
    missing = expected_set - actual_set
    extra = actual_set - expected_set
    if missing:
        raise ValueError(f"表头与模板不匹配，缺少列: {sorted(missing)}；请使用系统提供的导入模板。")
    if extra:
        raise ValueError(f"表头与模板不匹配，存在多余列: {sorted(extra)}；请使用系统提供的导入模板。")

    col_map: Dict[int, ColumnSpec] = {}
    for idx, h in enumerate(norm_headers):
        spec = expected_norm.get(h)
        if spec:
            col_map[idx] = spec

    records: List[dict] = []
    errors: List[str] = []
    for row_offset, row in enumerate(rows, start=2):
        if row is None:
            continue
        if all(v is None or (isinstance(v, str) and v.strip() == "") for v in row):
            continue

        record: dict = {}
        row_has_error = False
        for idx, spec in col_map.items():
            raw = row[idx] if idx < len(row) else None
            try:
                record[spec.field] = spec.parser(raw)
            except ValueError as exc:
                errors.append(f"第 {row_offset} 行 [{spec.header}]: {exc}")
                row_has_error = True
        if not row_has_error:
            records.append(record)

    if errors:
        raise ValueError("Excel 数据校验失败，共 {} 项错误：\n{}".format(len(errors), "\n".join(errors)))
    if not records:
        raise ValueError("Excel 中没有有效数据行，请检查文件内容。")

    return records
