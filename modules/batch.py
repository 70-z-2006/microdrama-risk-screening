from .risk_classifier import priority
from .risk_detector import CLASSIFICATION

def analyze_rows(rows, header, headers, mapping, detector):
    selected = dict.fromkeys(i for i in mapping if i is not None)
    title_col = mapping[0]
    title_field = headers[title_col] if title_col is not None else None
    roles = {}
    for index, col in enumerate(mapping):
        if col is not None:
            field = headers[col]
            name = field.split("〔列 ", 1)[0].strip().lower()
            role = "分类" if name in CLASSIFICATION else ("标题", "标签", "简介")[min(index, 2)]
            roles.setdefault(field, role)
    for row, values in enumerate(rows, 1):
        if row <= header or not any(v is not None and v != "" for v in values):
            continue
        fields = {headers[i]: str(values[i]) for i in selected
                  if i < len(values) and values[i] is not None and str(values[i]).strip()}
        findings = detector.analyze(fields, title_field, roles)
        reason = "发现同句组合线索" if findings else "未发现组合线索" if fields else "所选字段缺少文本"
        yield row, dict(title=fields.get(title_field, f"第 {row} 行"), findings=findings,
                        categories=list(dict.fromkeys(item["category"] for item in findings)),
                        level=priority(findings) if findings or not fields else "未发现线索", reason=reason)
