import pytest
from modules.risk_detector import RiskDetector
from modules.batch import analyze_rows

@pytest.mark.parametrize("text,count", [
    ("邻里合力修葺旧书屋。", 0),
    ("剧情批判金钱至上。", 0),
    ("剧情并非鼓吹私刑。", 0),
    ("金钱至上不可取。", 0),
    ("他购买了一辆豪车。", 0),
    ("儿童遭到殴打。", 1),
    ("金钱至上。私刑才是正义。", 2),
])
def test_context(text, count):
    hits = RiskDetector().analyze({"简介": text}, "剧名")
    assert len(hits) == count
    for hit in hits:
        start = hit["offset"]
        assert text[start:start+len(hit["evidence"])] == hit["evidence"]
        assert len(hit["words"]) >= 2

def test_irony_and_title_scope():
    detector = RiskDetector()
    assert detector.analyze({"简介": "所谓金钱至上？"}, "剧名")[0]["level"] == "待核验"
    assert not detector.analyze({"简介": "大尺度必看"}, "剧名")
    assert detector.analyze({"剧名": "大尺度必看"}, "剧名")[0]["level"] == "低风险"

def test_missing_fields_and_blank_rows():
    rows = [("剧名", "来源"), (None, None), (None, "平台"), ("夜班", "平台")]
    records = dict(analyze_rows(rows, 1, ["剧名", "来源"], [0], RiskDetector()))
    assert records[3]["level"] == "待核验"
    assert records[4]["level"] == "未发现线索"

@pytest.mark.parametrize(("text", "category"), [
    ("儿童遭到殴打。", "涉儿童有害内容"),
    ("镜头反复特写裸露画面。", "软色情及色情擦边"),
    ("财富是唯一标准。", "拜金主义与炫富"),
    ("妻子必须服从。", "畸形婚恋观"),
    ("鼓吹冲喜的习俗。", "封建糟粕"),
    ("私刑才是正义。", "暴力复仇"),
    ("深夜大尺度必看", "低俗标题"),
    ("盗版全集", "侵权盗版"),
])
def test_category_rules(text, category):
    assert category in {f["category"] for f in RiskDetector().analyze({"剧名": text}, "剧名")}

def test_document_rules_use_fields_and_keep_evidence():
    detector = RiskDetector()
    roles = {"剧名": "标题", "标签": "标签", "简介": "简介", "类型": "分类"}
    assert not detector.analyze({"标签": "校园", "类型": "校园", "简介": "大家在地下室读书。"}, "剧名", roles)
    hits = detector.analyze({"剧名": "重生高三", "简介": "故事发生在高中校园。"}, "剧名", roles)
    assert {hit["field"] for hit in hits} == {"剧名", "简介"}
    assert all(hit["level"] == "待核验" and "微短剧风险点的具体判断" in hit["reason"] for hit in hits)
    hits = detector.analyze({"剧名": "追剧（免费看全集）", "标签": "付费解锁"}, "剧名", roles)
    assert {hit["category"] for hit in hits} == {"诱导消费与付费陷阱"}
    assert len(hits) == 2
