def explain(rule, uncertain):
    note = "表达可能涉及反讽、引用或立场不明。" if uncertain else "文本呈现与作品立场仍需结合剧情核实。"
    return f'{rule["reason"]}。{note}'
