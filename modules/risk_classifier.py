LEVELS = ("高风险", "中风险", "低风险", "待核验")
def priority(findings):
    return next((level for level in LEVELS if any(f["level"] == level for f in findings)), "待核验")
