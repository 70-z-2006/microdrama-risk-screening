from itertools import combinations
from .risk_classifier import LEVELS

def effective(record, review):
    return (review.get("categories", record["categories"]), review.get("level", record["level"]),
            review.get("status", "未复核"))

def metrics(records, reviews):
    result = {"总作品": len(records), "已分析": len(records), **dict.fromkeys(LEVELS, 0), "多风险作品": 0}
    for row, record in records.items():
        categories, level, _ = effective(record, reviews.get(row, {}))
        if level in LEVELS:
            result[level] += 1
        result["多风险作品"] += len(categories) > 1
    return result

def matrix(records, reviews, categories):
    result = {name: dict.fromkeys(categories, 0) for name in categories}
    for row, record in records.items():
        names, _, _ = effective(record, reviews.get(row, {}))
        for name in names:
            result[name][name] += 1
        for left, right in combinations(names, 2):
            result[left][right] += 1
            result[right][left] += 1
    return result

def distribution(records, reviews, categories):
    result = dict.fromkeys(categories, 0)
    for row, record in records.items():
        names, _, _ = effective(record, reviews.get(row, {}))
        for name in names:
            result[name] += 1
    return result
