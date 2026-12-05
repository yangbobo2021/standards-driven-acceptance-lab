"""Check whether representative wrong behavior would survive the frozen observations."""

import json
from pathlib import Path
from fractions import Fraction
import sys


def main(package):
    plan = json.loads((package / "plan.json").read_text(encoding="utf-8"))
    results = json.loads((package / "results.json").read_text(encoding="utf-8"))
    observed = {record["id"]: record for record in results["checks"]}
    detections = {
        "阈值使用大于等于": [],
        "只评估正差额": [],
        "阈值设置为 0.11": [],
        "阈值设置为 0.09": [],
        "用二进制浮点判断阈值": [],
        "无条件去除差额符号": [],
        "计算时颠倒减数和被减数": [],
        "零保留负号": [],
        "将输入整数部分限制到 11 位": [],
        "忽略右参数非法格式": [],
        "忽略左参数非法格式": [],
        "错误 JSON 也带人工核对决定": [],
    }
    for case in plan["checks"]:
        check_id = case["id"]
        record = observed[check_id]
        assert record["status"] == "passed"
        inputs = case["operation"]["argv"][3:]
        body = record["observation"]["parsed_stdout"]
        if record["observation"]["exit_code"] == 0:
            left, right = (Fraction(value) for value in inputs)
            difference = left - right
            opposite = -difference
            upper = Fraction(1, 10)
            wrong_thresholds = {
                "阈值使用大于等于": abs(difference) >= upper,
                "只评估正差额": difference > upper,
                "阈值设置为 0.11": abs(difference) > Fraction(11, 100),
                "阈值设置为 0.09": abs(difference) > Fraction(9, 100),
                "用二进制浮点判断阈值": abs(float(inputs[0]) - float(inputs[1])) > 0.10,
            }
            for rule, would_report in wrong_thresholds.items():
                if would_report != body["manual_review"]:
                    detections[rule].append(check_id)
            if difference < 0 and body["difference"].startswith("-"):
                detections["无条件去除差额符号"].append(check_id)
            if opposite != difference:
                detections["计算时颠倒减数和被减数"].append(check_id)
            if inputs[0] == "-0.00" and difference == 0 and body["difference"] == "0.00":
                detections["零保留负号"].append(check_id)
            if any(len(value.removeprefix("-").split(".")[0]) == 12 for value in inputs):
                detections["将输入整数部分限制到 11 位"].append(check_id)
        else:
            if check_id.startswith("BAD-") and check_id.endswith("-R"):
                detections["忽略右参数非法格式"].append(check_id)
            if check_id.startswith("BAD-") and check_id.endswith("-L"):
                detections["忽略左参数非法格式"].append(check_id)
            if "manual_review" not in body:
                detections["错误 JSON 也带人工核对决定"].append(check_id)
    return {
        "method": "逐项比较假设错误规则和冻结断言/实际通过观察，列出会让错误判定被识别的检查。候选原件未改变；错误规则为审查假设。",
        "undetected": [rule for rule, cases in detections.items() if not cases],
        "wrong_rules": {
            label: {"detected_by_count": len(cases), "example_checks": cases[:3]} for label, cases in detections.items()
        },
    }


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1])), ensure_ascii=False, indent=2))
