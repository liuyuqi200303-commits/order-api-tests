"""Export a new case register from the current Pytest JUnit result."""

from pathlib import Path
import xml.etree.ElementTree as ET
import re, sys
import xlsxwriter


def export(source, target):
    checks = dict(
        line.split(" ", 1)
        for line in Path("checks.txt").read_text(encoding="utf8").splitlines()
    )
    rows = []
    for case in ET.parse(source).iter("testcase"):
        name = case.get("name")
        key = name.partition("[")[0].removeprefix("test_")
        name = re.sub(r"\\u([0-9a-f]{4})", lambda m: chr(int(m[1], 16)), name)
        status = next(
            (
                tag
                for tag in ("failure", "error", "skipped")
                if case.find(tag) is not None
            ),
            "passed",
        )
        rows.append(
            [
                case.get("classname"),
                name,
                checks.get(key, key),
                status,
                float(case.get("time")),
            ]
        )
    if not rows:
        raise ValueError("No test cases collected")
    with xlsxwriter.Workbook(
        target, {"strings_to_formulas": False, "strings_to_urls": False}
    ) as wb:
        sheet = wb.add_worksheet("回归用例")
        sheet.hide_gridlines(2)
        sheet.freeze_panes(1, 1)
        sheet.set_default_row(30)
        sheet.add_table(
            0,
            0,
            len(rows),
            4,
            {
                "data": rows,
                "style": "Table Style Medium 2",
                "columns": [
                    {"header": s}
                    for s in [
                        "模块",
                        "测试场景与参数",
                        "预期行为",
                        "执行状态",
                        "耗时（秒）",
                    ]
                ],
            },
        )
        for i, width in enumerate([24, 62, 51, 15, 15]):
            sheet.set_column(
                i,
                i,
                width,
                wb.add_format(
                    {"text_wrap": True, "valign": "vcenter", "font_size": 10}
                ),
            )
        sheet.conditional_format(
            1,
            3,
            len(rows),
            3,
            {
                "type": "text",
                "criteria": "not containing",
                "value": "passed",
                "format": wb.add_format({"bg_color": "#FFD8CF"}),
            },
        )


if __name__ == "__main__":
    export(*(sys.argv[1:] or ["artifacts/results.xml", "artifacts/cases.xlsx"]))
