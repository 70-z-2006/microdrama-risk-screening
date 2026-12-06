import json
from pathlib import Path
import shutil

from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest
from demo import main as build_demo
from modules import risk_detector

def button(app, label):
    return next(widget for widget in app.button if widget.label == label)

def test_screen_review_and_export(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    shutil.copy(root / "app.py", tmp_path)
    shutil.copytree(root / "rules", tmp_path / "rules")
    monkeypatch.setattr(risk_detector, "RULE_DIR", tmp_path / "rules")
    data = tmp_path / "data"
    data.mkdir()
    build_demo(data / "模拟数据.xlsx")
    app = AppTest.from_file(str(tmp_path / "app.py"), default_timeout=30).run()
    assert not app.exception
    app.sidebar.radio[0].set_value("数据导入").run()
    button(app, "载入模拟数据").click().run()
    button(app, "保存导入设置").click().run()
    app.sidebar.radio[0].set_value("风险智能筛查").run()
    button(app, "开始批量筛查").click().run()
    assert len(app.session_state["records"]) == 7
    app.sidebar.radio[0].set_value("风险结果管理").run()
    next(w for w in app.selectbox if w.label == "查看作品").set_value(4).run()
    next(w for w in app.selectbox if w.label == "人工复核状态").set_value("误报")
    button(app, "保存人工复核").click().run()
    assert not app.exception
    review_path = next((data / "results").glob("*.reviews.json"))
    assert json.loads(review_path.read_text(encoding="utf-8"))["4"]["status"] == "误报"
    button(app, "生成完整 Excel").click().run()
    assert not app.exception and not app.error
    book = load_workbook(next((data / "results").glob("*.xlsx")))
    assert book["模拟作品"]["M4"].value == "误报"
    assert book["证据明细"].max_row > 1
    for page in ("系统首页", "风险统计分析", "规则词库管理", "系统设置"):
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception
    app.sidebar.radio[0].set_value("规则词库管理").run()
    app.selectbox[0].set_value("诱导消费与付费陷阱").run()
    assert "免费看全集" in app.text_area[0].value
    next(w for w in app.text_area if w.label == "简介重点短语").set_value("观看结局需要另外充值")
    button(app, "保存词库").click().run()
    assert not app.exception and not app.error
    hits = risk_detector.RiskDetector().analyze({"简介": "观看结局需要另外充值"}, None)
    assert any(hit["category"] == "诱导消费与付费陷阱" for hit in hits)
