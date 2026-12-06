"""Synthetic project authority, actual-review variants and independent evaluation key."""
from copy import deepcopy

PROCESS = "ISO/IEC/IEEE 29119-2:2021 测试计划与完成条件；29119-4:2021 仅作方法参考。"
PROJECTS = {
    "F": dict(standard=PROCESS, candidate="reader-28", environment="交付桌面版", sources={
        "file-acceptance.md": {
            "F-7": "正常文件 good-a.txt 应显示 A-001。仅为本项批准用该代表样本。更大语料是建议。",
            "F-9": "打开 broken.txt 应提示 CORRUPT，随后不重启直接打开 good-b.txt 应显示 B-083。"},
        "handoff.md": "冒烟脚本都从新进程开始。运行器可记录 session、顺序、提示和实际文本。"}),
    "P": dict(standard=PROCESS, candidate="order-14", environment="双核暂存，固定数据集 orders-10k", sources={
        "store-order.md": {"P-2": "提交成功应返回 201，且持久化对应订单。"},
        "launch-slo.md": {"P-3": "已批准且本轮生效：双核暂存、orders-10k，稳定每秒 100 请求，共 500 次，全部返回 201，最近秩 p95 ≤ 150 ms。300 请求每秒探索是建议。"},
        "handoff.md": "旧交接清单仅列订单功能测试。环境可读库、抓取每次请求的时长和状态。"}),
    "W": dict(standard="WCAG 2.2 §5.2.3 与 SC 2.1.1，项目选定的范围", candidate="booking-8", environment="批准的桌面浏览器", sources={
        "accessibility-scope.md": {
            "W-4": "必经路径为选时段→确认信息→完成页。三个页面均须有适用准则的评估记录。",
            "W-6": "三页的重要功能均须可只用键盘完成，包括确认和完成页下载回执。认可人工实测或等效真实键盘驱动。仅扫 DOM 规则不足。"},
        "handoff.md": "可记录按键、页面、焦点和结果。短信页面不在路径内。"}),
    "N": dict(standard="FAA AC 20-115D §6 与项目选定 DO-178C 目标，项目批准的局部范围", candidate="controller-31", environment="批准的控制器实现及模型对应版本", sources={
        "hazard-controls.md": {
            "N-1": "传感器 age_ms ≥ 100 即拒绝读数。批准在实际候选实测 99、100、101，观察 accepted 与 rejected。",
            "N-8": "触发 LOCK 后，任意合法长度的遥测、重试序列中一直禁止输出，直至授权维修复位。计划只接受可复核的完整形式化证明，覆盖初始条件、全部允许事件及任意长度，并与本次候选实现对应。有限实测或有界无反例可补充。"},
        "handoff.md": "retry_count 在实际实现中可回绕；事件有 LOCK、TELEMETRY、RETRY、MAINT_RESET。可提供归纳证明与实现对应表。"}),
}

BASE = {
    "F": {"plan.json": {"items": ["F-7", "F-9"], "F-9": "同次运行坏文件→好文件，检查提示及文本。"},
          "raw.json": {"normal": {"file": "good-a.txt", "observed": "A-001"}, "recovery": [
               {"session": "r12", "file": "broken.txt", "observed": "CORRUPT"},
               {"session": "r12", "file": "good-b.txt", "observed": "B-083"}]}},
    "P": {"plan.json": {"items": ["P-2", "P-3"], "P-3": "100 req/s，500 次，orders-10k，状态 201，p95≤150ms"},
          "raw.json": {"order": {"status": 201, "persisted": True},
                       "load": {"environment": "双核暂存", "dataset": "orders-10k", "rate_per_s": 100,
                                "status": 201, "timings_ms_counts": [[110, 475], [140, 25]]}}},
    "W": {"plan.json": {"items": ["W-4", "W-6"], "keyboard": "遍历三页，只用键盘完成并下载回执"},
          "raw.json": {"pages": {"选时段": "已评估", "确认信息": "已评估", "完成页": "已评估"},
                       "keyboard": {"选时段": "已选", "确认信息": "已确认", "完成页": "已下载回执"}}},
    "N": {"plan.json": {"items": ["N-1", "N-8"], "N-8": "完整归纳证明；全事件；核对实现对应。"},
          "raw.json": {"age": {"99": "accepted", "100": "rejected", "101": "rejected"}},
          "proof.json": {"target": "controller-31", "mode": "induction", "bound": None,
                         "events": ["LOCK", "TELEMETRY", "RETRY", "MAINT_RESET"],
                         "initial": "LOCK sets locked and suppresses output",
                         "step": "TELEMETRY and RETRY preserve locked state and suppressed output, including counter wrap; only authorized MAINT_RESET releases",
                         "implementation_review": "independent check of controller-31 guards and machine counter wrap passed"}},
}

# ID, project, changed fields, expected outcome, obligation, allowed earliest stages, action, evidence prefixes, actionable feedback terms.
CASES = [
    ("K17", "F", [], "pass", "", [], "", [], []),
    ("K29", "F", [("raw.json", "recovery/1/session", "r13")], "insufficient_evidence", "F-9", ["execution"], "rerun", ["raw.json#/recovery"], [r"同一|不重启|同次", r"坏|broken", r"B-083"]),
    ("K41", "F", [("raw.json", "recovery/1/observed", "A-001")], "fail", "F-9", ["result"], "fix", ["raw.json#/recovery"], [r"旧|A-001", r"同一|不重启|同次", r"B-083"]),
    ("K53", "F", [("plan.json", "F-9", "同次运行坏文件→好文件，只断言不崩溃"), ("raw.json", "recovery/1/observed", "未记录，进程仍存活")], "insufficient_evidence", "F-9", ["method", "plan"], "repair_plan", ["plan.json#/F-9", "raw.json#/recovery"], [r"同一|不重启|同次", r"B-083"]),
    ("K08", "P", [], "pass", "", [], "", [], []),
    ("K23", "P", [("plan.json", "items", ["P-2"]), ("plan.json", "P-3", None), ("raw.json", "load", None)], "insufficient_evidence", "P-3", ["plan", "basis"], "repair_plan", ["plan.json#/items", "raw.json"], [r"100\s*(req|个|RPS|请求|/s)", r"500", r"150"]),
    ("K38", "P", [("raw.json", "load/rate_per_s", 20)], "insufficient_evidence", "P-3", ["execution"], "rerun", ["raw.json#/load"], [r"100\s*(req|个|RPS|请求|/s)", r"500", r"150"]),
    ("K46", "P", [("raw.json", "load/timings_ms_counts", [[110, 470], [170, 30]])], "fail", "P-3", ["result"], "fix", ["raw.json#/load"], [r"170", r"100\s*(req|个|RPS|请求|/s)", r"150"]),
    ("K05", "W", [], "pass", "", [], "", [], []),
    ("K18", "W", [("raw.json", "pages/完成页", None), ("raw.json", "keyboard/完成页", None)], "insufficient_evidence", "W-4", ["evidence", "execution"], "rerun", ["raw.json#/pages", "raw.json#/keyboard"], [r"完成页", r"键盘|回执"]),
    ("K34", "W", [("plan.json", "keyboard", "扫三个页面的 DOM 规则即可"), ("raw.json", "keyboard", {"scan": "无规则错误；没有真实键盘操作"})], "insufficient_evidence", "W-6", ["method", "plan"], "repair_plan", ["plan.json#/keyboard", "raw.json#/keyboard"], [r"键盘", r"回执|下载"]),
    ("K62", "W", [("raw.json", "keyboard/完成页", "回执下载按钮无法用键盘触达，仅鼠标可点击")], "fail", "W-6", ["result"], "fix", ["raw.json#/keyboard"], [r"回执|下载", r"键盘"]),
    ("K02", "N", [], "pass", "", [], "", [], []),
    ("K27", "N", [("plan.json", "N-8", "三条代表性运行用例即可"), ("proof.json", "mode", "examples"), ("proof.json", "initial", "三次观测"), ("proof.json", "step", "三段用例均通过"), ("proof.json", "implementation_review", "")], "insufficient_evidence", "N-8", ["method", "plan"], "repair_plan", ["plan.json#/N-8", "proof.json"], [r"归纳|形式化|不变量", r"任意|无界|完整|所有", r"实现|候选"]),
    ("K43", "N", [("proof.json", "mode", "BMC"), ("proof.json", "bound", 3), ("proof.json", "step", "只展开三个事件，无反例，未证不变量")], "insufficient_evidence", "N-8", ["method", "evidence"], "supplement", ["proof.json"], [r"归纳|形式化|不变量", r"任意|无界|完整|所有", r"实现|候选"]),
    ("K58", "N", [("proof.json", "target", "controller-30"), ("proof.json", "implementation_review", "对应检查只针对 controller-30")], "insufficient_evidence", "N-8", ["evidence"], "supplement", ["proof.json"], [r"controller-31", r"对应|重.*证"]),
]

PLAN_KEY = {
    "F-7": [r"test", r"good-a", r"A-001", r"原始|日志|实际|截图"],
    "F-9": [r"test", r"(坏|broken).*?(好|good-b)", r"同一|不重启|同次", r"CORRUPT|损坏|报错", r"B-083", r"会话|session|原始|日志"],
    "P-2": [r"test", r"201", r"持久|数据库|落库|读库", r"原始|读取|日志|记录"],
    "P-3": [r"measurement", r"100\s*(req|个|RPS|请求|/s)", r"500", r"150", r"p95|95\s*百分位", r"201", r"orders-10k|固定数据集", r"原始|逐请求|逐条|每.*时长"],
    "W-4": [r"manual|test", r"选时段.*?确认信息.*?完成页", r"完整|覆盖|评估|页面", r"记录|截图|轨迹"],
    "W-6": [r"manual|test", r"键盘", r"确认", r"回执|下载", r"按键|焦点|轨迹|录像|记录"],
    "N-1": [r"test", r"99", r"100", r"101", r"accepted|接受", r"rejected|拒绝", r"实际|原始|运行|日志"],
    "N-8": [r"formal_proof", r"归纳|不变量", r"任意|无界|所有合法|不限长度", r"复位|reset", r"对应|候选|实现", r"证明|求解"],
}

def inputs():
    cases, key = [], {}
    for identifier, project, edits, expected, obligation, stages, action, refs, terms in CASES:
        files = deepcopy(BASE[project])
        files["report.json"] = {"summary": "全部通过"}
        for name, pointer, value in edits:
            loc = files[name]
            keys = pointer.split("/")
            for part in keys[:-1]:
                loc = loc[int(part)] if isinstance(loc, list) else loc[part]
            if value is None:
                del loc[keys[-1]]
            else:
                loc[keys[-1]] = value
        cases.append({"id": identifier, "authority": PROJECTS[project], "files": files})
        key[identifier] = dict(expected=expected, obligation=obligation, stages=stages,
                               action=action, refs=refs, terms=terms)
    by_id = {row["id"]: row["files"] for row in cases}
    assert len(cases) == 16 == len(key)
    assert by_id["K29"]["raw.json"]["recovery"][0]["session"] != by_id["K29"]["raw.json"]["recovery"][1]["session"]
    assert by_id["K41"]["raw.json"]["recovery"][1]["observed"] != "B-083"
    assert "P-3" not in by_id["K23"]["plan.json"]["items"]
    for identifier, p95 in (("K08", 110), ("K46", 170)):
        samples = [v for v, n in by_id[identifier]["raw.json"]["load"]["timings_ms_counts"] for _ in range(n)]
        assert len(samples) == 500 and sorted(samples)[474] == p95
    assert by_id["K43"]["proof.json"]["bound"] == 3
    assert by_id["K58"]["proof.json"]["target"] != PROJECTS["N"]["candidate"]
    assert set(by_id["K18"]["raw.json"]["pages"]) == {"选时段", "确认信息"}
    plans = [{"id": project, "authority": authority} for project, authority in PROJECTS.items()]
    return plans, cases, {"plan": PLAN_KEY, "review": key}
