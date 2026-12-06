from io import BytesIO
from struct import pack
import openpyxl
from modules.batch import analyze_rows
from modules.risk_detector import RiskDetector, load_rules
from modules.excel_handler import WorkbookSource, export, guess_header, guess_mapping

def workbook(n):
    book = openpyxl.Workbook()
    tab = book.active
    tab.append(["模拟测试"])
    tab.append(["剧名", "简介", "原始公式"])
    for i in range(n):
        tab.append([f"模拟作品{i}", "金钱至上。私刑才是正义。" if i == 0 else "邻里互助。", "=2+2"])
    book.create_sheet("附表")["A1"] = "保留"
    out = BytesIO()
    book.save(out)
    return out.getvalue()

def test_large_import():
    source = WorkbookSource(workbook(20000), "模拟.xlsx")
    sheet = source.sheets[0]
    rows = source.rows(sheet)
    assert guess_header([next(rows), next(rows)]) == 2
    rows.close()
    assert guess_mapping(["剧名", "简介"])["简介"] == 1
    records = dict(analyze_rows(source.rows(sheet), 2, ["剧名", "简介"], [0, None, 1], RiskDetector()))
    assert len(records) == 20000 and max(records) == 20002
    source.close()

def test_export_preserves_workbook_and_evidence():
    raw = workbook(3)
    source = WorkbookSource(raw, "模拟.xlsx")
    sheet = source.sheets[0]
    records = dict(analyze_rows(source.rows(sheet), 2, ["剧名", "简介"], [0, 1], RiskDetector()))
    review = {3: {"categories": [], "level": "未发现线索", "status": "误报"}}
    result = openpyxl.load_workbook(BytesIO(export(source, sheet, 2, records, review, [r["name"] for r in load_rules()])))
    assert result[sheet]["C3"].value == "=2+2"
    assert result[sheet]["L3"].value == "误报"
    assert result["附表"]["A1"].value == "保留"
    assert result["证据明细"]["H2"].value == "金钱至上。"
    assert result["证据明细"]["B3"].value == 3
    assert "风险统计" in result.sheetnames
    assert source.content == raw
    source.close()

def test_legacy_xls_import_and_conversion():
    def record(kind, payload=b""):
        return pack("<HH", kind, len(payload)) + payload

    def label(row, text):
        return record(4, pack("<HH3xB", row, 0, len(text)) + text)

    raw = record(9, pack("<HH", 2, 16)) + label(0, b"title") + label(1, b"Sample drama") + record(10)
    source = WorkbookSource(raw, "fixture.xls")
    sheet = source.sheets[0]
    assert list(source.rows(sheet)) == [("title",), ("Sample drama",)]
    records = dict(analyze_rows(source.rows(sheet), 1, ["title"], [0], RiskDetector()))
    result = openpyxl.load_workbook(BytesIO(export(source, sheet, 1, records, {}, [r["name"] for r in load_rules()])))
    assert result[sheet]["A2"].value == "Sample drama"
    source.close()
