import json
import re
from pathlib import Path
from .risk_explainer import explain

RULE_DIR = Path(__file__).resolve().parents[1] / "rules"
NEGATIVE = re.compile(r"反对|批判|讽刺|抵制|揭露|谴责|并非|不应|不该|拒绝|禁止|打击|反思")
AMBIGUOUS = re.compile(r"所谓|难道|据称|有人说|反讽|号称|却|是否|[？?「」“”]")
REJECTION = re.compile(r"不可取|不值得效仿|应当抵制|受到谴责|是错误的")
BOUNDARY = re.compile(r"[，,]|但是|然而|而是")
CLASSIFICATION = {"分类", "题材", "类型", "category", "genre"}
WEAK_SYNOPSIS = {
    "地下室", "高中校园", "发生亲密关系", "二人关系逐渐失控", "跪下求饶",
    "原班人马再现", "同人大大创作", "AI换脸", "AI仿声",
    "所有人都向他低头", "让曾经看不起自己的人跪下",
}
STRONG = {
    "violence": re.compile(r"值得效仿|才是正义"),
    "child_safety": re.compile(r"(儿童|幼童|小学生|未成年人).{0,10}(虐待|性化表演|殴打)|虐待.{0,10}儿童"),
    "copyright": re.compile(r"未经授权.{0,12}(上传|全集)"),
}
CLAUSE = re.compile(r"[^。！？；\n!?;]+[。！？；!?;]?")

def load_rules():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(RULE_DIR.glob("*.json"))]

class RiskDetector:
    """semantic(rule, field, evidence) 可返回 suppress、uncertain 或 None。"""
    def __init__(self, rules=None, semantic=None):
        self.semantic = semantic
        self.rules = []
        for rule in load_rules() if rules is None else rules:
            def pattern(items):
                return re.compile("|".join(re.escape(s) for s in sorted(set(items), key=len, reverse=True)) or r"(?!)")
            self.rules.append((rule, pattern(rule["keywords"]), pattern(rule["context"])))

    def analyze(self, fields, title_field, field_roles=None):
        findings = {}
        for field, value in fields.items():
            for segment in CLAUSE.finditer(value):
                evidence = segment.group()
                ambiguous = bool(AMBIGUOUS.search(evidence))
                for rule, keyword, context in self.rules:
                    if rule["id"] == "vulgar_title" and field != title_field:
                        continue
                    if not keyword.search(evidence):
                        continue
                    supporting = [(m.start(), m.group()) for m in context.finditer(evidence)]
                    for hit in keyword.finditer(evidence):
                        words = [word for pos, word in supporting if abs(pos - hit.start()) <= 45 and pos != hit.start()]
                        if not words:
                            continue
                        preceding = BOUNDARY.split(evidence[:hit.start()])[-1][-18:]
                        following = BOUNDARY.split(evidence[hit.end():], maxsplit=1)[0][:18]
                        if not ambiguous and (NEGATIVE.search(preceding) or REJECTION.search(following)):
                            continue
                        verdict = self.semantic(rule["id"], field, evidence) if self.semantic else None
                        if verdict == "suppress":
                            continue
                        uncertain = ambiguous or verdict == "uncertain"
                        level = "中风险"
                        strong = STRONG.get(rule["id"])
                        if uncertain:
                            level = "待核验"
                        elif strong and strong.search(evidence):
                            level = "高风险"
                        elif rule["id"] == "vulgar_title":
                            level = "低风险"
                        key = rule["id"], field, segment.start()
                        if key not in findings:
                            findings[key] = dict(category=rule["name"], field=field, evidence=evidence,
                                                 offset=segment.start(), words=[], level=level,
                                                 reason=explain(rule, uncertain), advice=rule["advice"],
                                                 confidence={"待核验":"弱","低风险":"弱","中风险":"中","高风险":"较强"}[level])
                        item = findings[key]
                        item["words"] = list(dict.fromkeys([*item["words"], hit.group(), *words]))
        roles = field_roles or {field: "标题" if field == title_field else "简介" for field in fields}
        for rule, _, _ in self.rules:
            profile = rule.get("document_screening")
            if not profile:
                continue
            candidates = []
            for field, value in fields.items():
                role = roles.get(field, "简介")
                terms = profile.get("标签" if role == "分类" else role, [])
                if not terms:
                    continue
                for segment in CLAUSE.finditer(value):
                    evidence = segment.group()
                    if NEGATIVE.search(evidence) or REJECTION.search(evidence):
                        continue
                    words = [word for word in terms if word in evidence]
                    if words:
                        candidates.append((field, role, segment.start(), evidence, words))
            primary = {field for field, role, *_ in candidates if role != "分类"}
            two_fields = len(primary) >= 2
            for field, role, offset, evidence, words in candidates:
                if rule["id"] == "vulgar_title":
                    supporting = [word for word in profile["搭配"] if word in evidence]
                    if not supporting:
                        continue
                    words.extend(supporting)
                    cue = "标题同时出现风险词与炒作表达"
                elif role == "简介" and any(word not in WEAK_SYNOPSIS for word in words):
                    cue = "简介出现文档列举的重点表达"
                elif two_fields:
                    cue = "标题、标签或简介中至少两个字段出现相关线索"
                else:
                    continue
                key = rule["id"], field, offset
                reason = f'{profile["来源"]}：{cue}，需结合具体情节或相关材料核验。'
                if key in findings:
                    findings[key]["reason"] += reason
                    findings[key]["words"] = list(dict.fromkeys([*findings[key]["words"], *words]))
                    continue
                findings[key] = dict(category=rule["name"], field=field, evidence=evidence,
                                     offset=offset, words=list(dict.fromkeys(words)), level="待核验",
                                     reason=reason, advice=rule.get("document_advice", rule["advice"]),
                                     confidence="弱")
        return list(findings.values())
