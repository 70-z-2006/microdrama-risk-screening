from pathlib import Path
from openpyxl import Workbook

def main(path=None):
    book = Workbook()
    tab = book.active
    tab.title = "模拟作品"
    tab.append(["以下为开发测试模拟数据"])
    tab.append(["剧名", "标签", "剧情简介", "数据说明"])
    rows = [
        ("旧书屋", "社区", "邻居共同修葺旧书屋。"),
        ("守护", "剧情", "儿童遭到殴打，邻居报警。"),
        ("橱窗之外", "现实", "作品批判金钱至上。"),
        ("暗巷", "复仇", "私刑才是正义。金钱是唯一标准。"),
        ("深夜大尺度必看", "营销", "普通校园题材。"),
        ("所谓财富", "现实", "所谓金钱至上？"),
        (None, None, None),
    ]
    for row in rows:
        tab.append([*row, "虚构样例"])
    book.save(path if path is not None else Path(__file__).parent / "data" / "模拟数据.xlsx")

if __name__ == "__main__":
    main()
