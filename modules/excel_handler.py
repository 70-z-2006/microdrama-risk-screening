from io import BytesIO
from pathlib import Path
import re

import openpyxl as ox
import xlrd

ALIASES = {
    "剧名": ("剧名", "短剧名称", "作品名", "作品名称", "片名", "标题", "名称", "title", "name"),
    "标签": ("标签", "题材", "分类", "类型", "关键词", "tags", "genre"),
    "简介": ("简介", "剧情简介", "剧情梗概", "故事简介", "描述", "剧情介绍", "概要", "剧情", "synopsis", "description"),
}
EXPORT_FIELDS = (
    "是否发现风险线索", "风险类别", "风险等级", "触发关键词", "风险原文证据",
    "风险判断理由", "人工核验建议", "模型判断置信度", "人工复核状态",
)
MAX_CELL = 32767

def normalize(value):
    return re.sub(r"\s+", "", str(value or "")).lower()

def guess_mapping(headers):
    names = [normalize(v) for v in headers]
    return {role: next((i for i, name in enumerate(names) if name in choices), None)
            for role, choices in ALIASES.items()}

def guess_header(rows):
    return max(range(1, len(rows)+1), key=lambda i: sum(
        index is not None for index in guess_mapping(rows[i-1]).values()), default=1)

class WorkbookSource:
    def __init__(self, content, filename):
        self.content = content
        self.legacy = Path(filename).suffix.lower() == ".xls"
        self.book = xlrd.open_workbook(file_contents=content, on_demand=True) if self.legacy else ox.load_workbook(
            BytesIO(content), read_only=True, data_only=True)
        self.sheets = self.book.sheet_names() if self.legacy else self.book.sheetnames

    def rows(self, sheet):
        if self.legacy:
            tab = self.book.sheet_by_name(sheet)
            for row in tab.get_rows():
                yield tuple(self.legacy_value(cell) for cell in row)
        else:
            yield from self.book[sheet].values

    def legacy_value(self, cell):
        if cell.ctype == xlrd.XL_CELL_DATE:
            return xlrd.xldate_as_datetime(cell.value, self.book.datemode)
        if cell.ctype == xlrd.XL_CELL_BOOLEAN:
            return bool(cell.value)
        if cell.ctype == xlrd.XL_CELL_ERROR:
            return xlrd.error_text_from_code[cell.value]
        return cell.value

    def close(self):
        if self.legacy:
            self.book.release_resources()
        else:
            self.book.close()

def write_value(sheet, row, col, value):
    cell = sheet.cell(row, col, value)
    if isinstance(value, str):
        cell.data_type = "s"

def sheet_name(book, prefix):
    name = prefix
    serial = 2
    while name in book.sheetnames:
        name = f"{prefix}_{serial}"
        serial += 1
    return name

def export(source, sheet, header, records, reviews, categories):
    from .statistics import metrics, distribution, matrix, effective
    if source.legacy:
        book = ox.Workbook()
        book.remove(book.active)
        for name in source.sheets:
            tab = book.create_sheet(name)
            for row, values in enumerate(source.rows(name), 1):
                for col, value in enumerate(values, 1):
                    if value is not None and value != "":
                        write_value(tab, row, col, value)
    else:
        book = ox.load_workbook(BytesIO(source.content))
    tab = book[sheet]
    start = tab.max_column + 1
    if start + len(EXPORT_FIELDS) - 1 > 16384:
        raise ValueError("原工作表剩余列数不足，无法追加结果。")
    for col, name in enumerate(EXPORT_FIELDS, start):
        write_value(tab, header, col, name)
    details = book.create_sheet(sheet_name(book, "证据明细"))
    details.append(["来源工作表", "Excel行号", "字段", "字符起点（从0计）", "类别", "机器等级", "触发词", "原文", "理由", "建议", "置信度"])
    details.freeze_panes = "C2"
    detail_row = 1
    for row, record in records.items():
        findings = record["findings"]
        review = reviews.get(row, {})
        names, level, status = effective(record, review)
        def combine(key):
            values = ["、".join(item[key]) if isinstance(item[key], list) else item[key] for item in findings]
            joined = "\n".join(dict.fromkeys(values))
            return joined if len(joined) <= MAX_CELL else joined[:MAX_CELL-18] + " … 其余内容见证据明细"
        values = ["是" if names else "否", "、".join(names), level, combine("words"), combine("evidence"),
                  combine("reason") or record["reason"], combine("advice") or "补充剧情材料或抽样复核",
                  combine("confidence") or "无组合证据", status]
        for col, value in enumerate(values, start):
            write_value(tab, row, col, value)
        for item in findings:
            detail_row += 1
            detail = [sheet, row, item["field"], item["offset"], item["category"], item["level"],
                      "、".join(item["words"]), item["evidence"], item["reason"], item["advice"], item["confidence"]]
            for col, value in enumerate(detail, 1):
                write_value(details, detail_row, col, value)
    stats = book.create_sheet(sheet_name(book, "风险统计"))
    stats.append(["指标", "数量"])
    for name, value in metrics(records, reviews).items():
        stats.append([name, value])
    stats.append(["类别", "作品数", "占已分析作品"])
    for name, count in distribution(records, reviews, categories).items():
        stats.append([name, count, count / len(records) if records else 0])
        stats.cell(stats.max_row, 3).number_format = "0.0%"
    stats.append(["交叉分布", *categories])
    for name, counts in matrix(records, reviews, categories).items():
        stats.append([name, *counts.values()])
    out = BytesIO()
    book.save(out)
    return out.getvalue()
