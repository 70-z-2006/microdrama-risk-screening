from datetime import datetime
from hashlib import sha256
from itertools import islice
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from modules.batch import analyze_rows
from modules.excel_handler import ALIASES, WorkbookSource, export, guess_header, guess_mapping
from modules.risk_classifier import LEVELS
from modules.risk_detector import RiskDetector, load_rules
from modules.statistics import distribution, effective, matrix, metrics

BASE = Path(__file__).resolve().parent / "data"
RESULTS = BASE / "results"
RESULTS.mkdir(parents=True, exist_ok=True)
PAGES = ["系统首页", "数据导入", "风险智能筛查", "风险结果管理", "风险统计分析", "规则词库管理", "系统设置"]
st.set_page_config(page_title="AI 微短剧内容风险智能识别系统", layout="wide")
st.markdown("""<style>
[data-testid=stMetric]{border:1px solid #dce6ee;border-radius:12px;padding:16px;background:rgba(72,139,160,.06)}
.block-container{padding-top:2.5rem}
</style>""", unsafe_allow_html=True)
state = st.session_state
rules = load_rules()
categories = [r["name"] for r in rules]
records = state.get("records", {})
reviews = state.get("reviews", {})
source = state.get("source")
page = st.sidebar.radio("工作台", PAGES)
st.sidebar.caption("本地研究工具 · 人工复核")
st.title(page)
st.caption("AI 微短剧内容风险智能识别系统 · 等级表示机器初筛优先级，最终判断须经人工核验。")

def dashboard():
    counts = metrics(records, reviews)
    counts["总作品"] = state.get("total", len(records))
    for col, items in zip(st.columns(4), [list(counts.items())[i::4] for i in range(4)]):
        for label, count in items:
            col.metric(label, count)

def chart():
    counts = distribution(records, reviews, categories)
    st.bar_chart(pd.DataFrame({"数量": counts}), horizontal=True)

if page == PAGES[0]:
    dashboard()
    left, right = st.columns([2, 1])
    with left:
        st.subheader("风险类别分布")
        chart()
    with right:
        st.subheader("处理进度")
        total = state.get("total", 0)
        st.progress(len(records) / total if total else 0, text=f"已分析 {len(records)} / {total}")
        st.subheader("最近任务")
        tasks = sorted(RESULTS.glob("*.task.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:5]
        if tasks:
            st.dataframe(pd.DataFrame([json.loads(p.read_text(encoding="utf-8")) for p in tasks]), hide_index=True)
        else:
            st.caption("暂无筛查任务")
elif page == PAGES[1]:
    demo = st.button("载入模拟数据")
    file = st.file_uploader("上传 Excel 工作簿", type=["xlsx", "xls"], help="单次筛查一个工作表，可切换并分别导出。")
    upload_id = file.file_id if file is not None else None
    changed_upload = upload_id != state.get("observed_upload")
    state.observed_upload = upload_id
    if demo or (file is not None and changed_upload):
        content = (BASE / "模拟数据.xlsx").read_bytes() if demo else file.getvalue()
        filename = "模拟数据.xlsx" if demo else file.name
        digest = sha256(content).hexdigest()
        if digest != state.get("digest") or filename != state.get("filename"):
            try:
                incoming = WorkbookSource(content, filename)
            except Exception as exc:
                st.error(f"无法读取工作簿。{exc}")
                st.stop()
            if source:
                source.close()
            state.update(source=incoming, digest=digest, filename=filename)
            for key in ("records", "reviews", "active", "total", "export"):
                state.pop(key, None)
            source = incoming
    if source:
        st.caption(state.filename)
        st.download_button("下载原始工作簿", source.content, file_name=state.filename)
        sheet = st.selectbox("选择工作表", source.sheets)
        preview = list(islice(source.rows(sheet), 30))
        if not preview:
            st.warning("工作表为空。")
            st.stop()
        header = st.number_input("表头所在 Excel 行", min_value=1, max_value=len(preview),
                                 value=guess_header(preview), key=f"{state.digest}-{sheet}-header")
        values = preview[header-1]
        headers = [f"{value or '未命名'}〔列 {i+1}〕" for i, value in enumerate(values)]
        guesses = guess_mapping(values)
        options = [None, *range(len(headers))]
        chosen = []
        key_prefix = f"{state.digest}-{sheet}-{header}"
        for role in ALIASES:
            chosen.append(st.selectbox(role, options, index=options.index(guesses[role]),
                          format_func=lambda i: "未指定" if i is None else headers[i], key=f"{key_prefix}-{role}"))
        extra = st.multiselect("其他文本字段", range(len(headers)), format_func=headers.__getitem__, key=f"{key_prefix}-extra")
        if st.button("保存导入设置", type="primary"):
            if not any(i is not None for i in [*chosen, *extra]):
                st.error("至少指定一个文本字段。")
            else:
                config = (sheet, header, headers, [*chosen, *extra])
                if config != state.get("active"):
                    for key in ("records", "reviews", "export"):
                        state.pop(key, None)
                state.active = config
                with st.spinner("正在统计非空数据行…"):
                    state.total = sum(any(v is not None and v != "" for v in values)
                                      for values in islice(source.rows(sheet), header, None))
                st.success(f"导入设置已保存。共 {state.total} 部作品，请进入「风险智能筛查」。")
        st.dataframe(pd.DataFrame([list(v[:len(headers)]) for v in preview[header:header+10]], columns=headers).fillna("").astype(str),
                     hide_index=True)
elif page == PAGES[2]:
    if not source or "active" not in state:
        st.info("请先在「数据导入」保存工作表和字段设置。")
        st.stop()
    sheet, header, headers, mapping = state.active
    st.write(f"{state.filename} · {sheet} · {state.total} 部作品")
    if st.button("开始批量筛查", type="primary"):
        bar = st.progress(0, text="正在读取文本")
        detector = RiskDetector(rules)
        output = {}
        for n, (row, record) in enumerate(analyze_rows(source.rows(sheet), header, headers, mapping, detector), 1):
            output[row] = record
            if n % 500 == 0:
                bar.progress(min(n / max(state.total, 1), 1.0), text=f"已分析 {n} 部")
        task = sha256(repr((state.digest, state.active, rules)).encode()).hexdigest()
        state.task = task
        review_path = RESULTS / f"{task}.reviews.json"
        state.reviews = {int(k): v for k, v in json.loads(review_path.read_text(encoding="utf-8")).items()} if review_path.exists() else {}
        state.records = records = output
        reviews = state.reviews
        state.pop("export", None)
        (RESULTS / f"{task}.task.json").write_text(json.dumps({"文件": state.filename, "工作表": sheet, "作品数": len(records),
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M")}, ensure_ascii=False), encoding="utf-8")
        bar.progress(1.0, text=f"完成 · 已分析 {len(records)} 部")
    dashboard()
elif page == PAGES[3]:
    if not records:
        st.info("请先完成风险筛查。")
        st.stop()
    name = st.text_input("按作品名称搜索")
    level_filter = st.multiselect("风险等级", [*LEVELS, "未发现线索"])
    category_filter = st.multiselect("风险类别", categories)
    filtered = []
    for row, record in records.items():
        names, level, status = effective(record, reviews.get(row, {}))
        if name.casefold() in record["title"].casefold() and (not level_filter or level in level_filter) and (
                not category_filter or set(names).intersection(category_filter)):
            filtered.append((row, record["title"], "、".join(names), level, status))
    st.caption(f"共 {len(filtered)} 条匹配结果，每页 50 条")
    page_no = st.number_input("结果页码", 1, max(1, (len(filtered)+49)//50))
    subset = filtered[(page_no-1)*50:page_no*50]
    st.dataframe(pd.DataFrame(subset, columns=["Excel 行", "作品", "类别", "等级", "人工复核状态"]), hide_index=True)
    if subset:
        labels = {r: title for r, title, *_ in subset}
        row = st.selectbox("查看作品", list(labels), format_func=lambda r: f"{r} · {labels[r]}")
        record = records[row]
        st.subheader(record["title"])
        st.caption(f"{state.filename} · {state.active[0]} · Excel 第 {row} 行 · {record['reason']}")
        for item in record["findings"]:
            with st.expander(f"{item['category']} · {item['field']} · {item['level']}"):
                st.text(item["evidence"])
                st.write("触发词", "、".join(item["words"]))
                st.write(item["reason"])
                st.write(item["advice"])
                st.caption(f"证据起点 {item['offset']}（从 0 计） · 规则置信度 {item['confidence']}")
        names, level, status = effective(record, reviews.get(row, {}))
        with st.form(f"review-{state.task}-{row}"):
            statuses = ["未复核", "已人工复核", "误报", "确认待核验"]
            new_names = st.multiselect("复核类别", categories, default=names)
            levels = [*LEVELS, "未发现线索"]
            new_level = st.selectbox("复核等级", levels, index=levels.index(level))
            new_status = st.selectbox("人工复核状态", statuses, index=statuses.index(status))
            if st.form_submit_button("保存人工复核"):
                if new_status == "误报":
                    new_names, new_level = [], "未发现线索"
                elif new_status == "确认待核验":
                    new_level = "待核验"
                reviews[row] = dict(categories=new_names, level=new_level, status=new_status)
                target = RESULTS / f"{state.task}.reviews.json"
                temp = target.with_suffix(".tmp")
                temp.write_text(json.dumps(reviews, ensure_ascii=False), encoding="utf-8")
                temp.replace(target)
                state.pop("export", None)
                st.rerun()
    if st.button("生成完整 Excel", type="primary"):
        try:
            with st.spinner("正在写入原始数据与分析结果…"):
                state.export = export(source, *state.active[:2], records, reviews, categories)
            (RESULTS / f"{state.task}.xlsx").write_bytes(state.export)
        except Exception as exc:
            state.pop("export", None)
            st.error(f"导出失败。{exc}")
    if "export" in state:
        st.download_button("下载结果 Excel", state.export, f"{Path(state.filename).stem}_风险筛查.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
elif page == PAGES[4]:
    dashboard()
    chart()
    st.subheader("类别交叉分布")
    st.dataframe(pd.DataFrame.from_dict(matrix(records, reviews, categories), orient="index"))
elif page == PAGES[5]:
    st.caption("初筛词库来自《微短剧风险点的具体判断》。每行填写一个词或短语，保存后在下一次筛查生效。")
    selected = st.selectbox("选择规则类别", categories)
    rule = next(r for r in rules if r["name"] == selected)
    profile = rule.get("document_screening", {})
    fields = ("标题", "搭配") if rule["id"] == "vulgar_title" else ("标题", "标签", "简介")
    labels = {"标题": "标题关键词", "标签": "标签关键词（分类可辅助判断）",
              "简介": "简介重点短语", "搭配": "标题搭配词"}
    with st.form(f"rules-{rule['id']}"):
        inputs = {field: st.text_area(labels[field], "\n".join(profile.get(field, []))) for field in fields}
        advice = st.text_area("人工核验建议", rule.get("document_advice", rule["advice"]))
        if st.form_submit_button("保存词库"):
            values = {field: list(dict.fromkeys(line.strip() for line in text.splitlines() if line.strip()))
                      for field, text in inputs.items()}
            if not advice.strip():
                st.error("请填写人工核验建议。")
            else:
                path = Path(__file__).parent / "rules" / f"{rule['id']}.json"
                temp = path.with_suffix(".tmp")
                updated = dict(rule, document_screening={**profile, **values}, document_advice=advice.strip())
                temp.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                temp.replace(path)
                st.success("词库已保存。")
else:
    st.subheader("本地运行")
    st.write("处理方式 · 规则词库与上下文组合")
    st.write("数据范围 · 当前选中的工作表")
    st.write("保存目录", str(RESULTS))
    st.write("人工复核会在相同文件、映射和词库重新筛查后恢复。")
    if st.button("清空当前会话"):
        if source:
            source.close()
        state.clear()
        st.rerun()
