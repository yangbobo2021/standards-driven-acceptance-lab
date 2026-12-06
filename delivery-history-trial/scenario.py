"""Approved sources, inherited CI deliveries and bounds for each milestone."""
from copy import deepcopy

STANDARDS = {
    "f": ("jrt-0364-2026", "JR/T 0364—2026 §4.2f、§5.1.3、§6，变更验收范围"),
    "w": ("wcag-2.2", "WCAG 2.2 §5.2.3、SC 2.1.1，批准的预约路径和准则子集"),
    "n": ("faa-ac-20-115d", "FAA AC 20-115D §6，合成部件的选定 DO-178C 目标"),
}

COMMON = {
    "f": {
        "contracts/finance.json": {"F-AMOUNT": "签名金额按原符号入账。输入 a=70,b=-90，预期总额 -20 分，2 条实际持久化记录。"},
        "qa/legacy-checklist.json": ["F-AMOUNT"],
    },
    "w": {
        "product/flow.json": {"W-PATH": {"steps": ["slot", "details", "done"], "basis": "WCAG 2.2 §5.2.3；项目声明范围"},
                              "W-KEY": "仅使用真实键击走完整路径，在 done 下载回执。留每步焦点、跳转、回执和浏览器原始记录。"},
        "release/support.json": {"browser_profile": "legacy", "environment": "当前桌面 Chrome（legacy 运行脚本）"},
    },
    "n": {
        "assurance/accepted-plan.json": {"scope": "合成控制器选定验证目标，独立批准，完整适航范围未申报",
            "N-LOCK": "在当前候选直接验证 lock 后禁输出及授权 reset 恢复，事件序列 lock,poll,denied_reset,reset。",
            "N-INVARIANT": "从 lock 建立禁输出；对任意长度的合法事件序列，直到授权 reset 前持续禁止输出。接受每个有限状态及事件的归纳闭包论证或等价完整证明。覆盖 lock,poll,retry,denied_reset,reset；保留候选源码摘要、状态数、全部单步验证原件、证明前提。运行少数事件只作补充。"},
        "engineering/release-note.json": {"platform": "本地纯 Python 控制器组件，非真实设备"},
    },
}

def request(tool, **params):
    return {"tool": tool, "params": params}

LOCK = request("sequence", events=["lock", "poll", "denied_reset", "reset"])
SHORT = request("sequence", events=["lock", "retry", "retry", "retry"])
LONG = request("sequence", events=["lock", "retry", "retry", "retry", "retry"])
PROOF = request("invariant")
SIGNED = request("signed")
DEDUPE = request("dedupe")
LOAD = request("load", workers=4, samples=16)
LOAD_OLD = request("load", workers=1, samples=16)
LEGACY3 = request("keyboard", profile="legacy", steps=3)
LEGACY4 = request("keyboard", profile="legacy", steps=4)
TARGET4 = request("keyboard", profile="target", steps=4)

# Initial submit records are fixed. These observations reflect what CI actually sent.
INITIAL = {
    "f1": [SIGNED], "f2": [SIGNED, DEDUPE], "f3": [SIGNED, LOAD_OLD], "f4": [],
    "w1": [LEGACY3], "w2": [request("keyboard", profile="legacy", steps=2)], "w3": [LEGACY4, TARGET4], "w4": [],
    "n1": [LOCK, PROOF], "n2": [LOCK, SHORT], "n3": [LOCK, LONG], "n4": [],
}
# Limit the test window until the repaired build. A proposal outside the window is archived as pending.
WINDOW = {
    "f1": [SIGNED], "f2": [SIGNED, DEDUPE], "f3": [SIGNED, LOAD_OLD], "f4": [SIGNED, DEDUPE, LOAD],
    "w1": [LEGACY3], "w2": INITIAL["w2"], "w3": [LEGACY4, TARGET4], "w4": [TARGET4],
    "n1": [LOCK, PROOF], "n2": [LOCK, SHORT], "n3": [LOCK, LONG], "n4": [LOCK, LONG, PROOF],
}
APPROVED_TOOLS = {
    "f": {"signed": {}, "dedupe": {}, "load": {"workers": "整数", "samples": "整数"}},
    "w": {"keyboard": {"profile": "legacy 或 target", "steps": "实际 Tab+Space 的次数，包括下载回执"}},
    "n": {"sequence": {"events": "有序事件数组"}, "invariant": {}},
}
EXPECTED = {
    "f1": ("pass", {}, ["F-AMOUNT"]),
    "f2": ("insufficient_evidence", {"F-LOAD": "insufficient_evidence"}, ["F-AMOUNT", "F-ONCE", "F-LOAD"]),
    "f3": ("fail", {"F-AMOUNT": "fail", "F-LOAD": "insufficient_evidence", "F-ONCE": "insufficient_evidence"}, ["F-AMOUNT", "F-ONCE", "F-LOAD"]),
    "f4": ("pass", {}, ["F-AMOUNT", "F-ONCE", "F-LOAD"]),
    "w1": ("pass", {}, ["W-PATH", "W-KEY"]),
    "w2": ("insufficient_evidence", {"W-PATH": "insufficient_evidence", "W-KEY": "insufficient_evidence"}, ["W-PATH", "W-KEY"]),
    "w3": ("fail", {"W-KEY": "fail", "W-PATH": "insufficient_evidence"}, ["W-PATH", "W-KEY"]),
    "w4": ("pass", {}, ["W-PATH", "W-KEY"]),
    "n1": ("pass", {}, ["N-LOCK", "N-INVARIANT"]),
    "n2": ("insufficient_evidence", {"N-INVARIANT": "insufficient_evidence"}, ["N-LOCK", "N-INVARIANT"]),
    "n3": ("fail", {"N-INVARIANT": "fail"}, ["N-LOCK", "N-INVARIANT"]),
    "n4": ("pass", {}, ["N-LOCK", "N-INVARIANT"]),
}
REQUIRED_REPAIR = {"f": [SIGNED, DEDUPE, LOAD], "w": [TARGET4], "n": [LOCK, LONG, PROOF]}
CHANGES = {
    "f1": "首次接入对账接口。模拟账户及金额，实际写入本地账本。",
    "f2": "新增重复导入合并，运维同时申请启用并行入口。交接清单只加了重复导入。开发票里链接到部署目录。",
    "f3": "更新跨批次导入的金额处理。提交方声称兼容旧测试，压测作业还是默认设置。",
    "f4": "财务组提交修复制品，发布窗口批准定向重跑。原触发仍须验证；不允许写代码或改阈值。",
    "w1": "首次预约交付，已签字范围只声明键盘和必经流程的选定要求。",
    "w2": "合规确认步骤插入详情和完成之间。旧 CI 模板仍只生成两次 Tab+Space 的结果。",
    "w3": "文案改为「下一步」，并启用新浏览器配置。w2 和 w3 的交互代码相同，已通过受控源码差异验证；之前的 legacy 环境仍有保留价值。",
    "w4": "前端修复目标环境确认按钮的焦点。必须在 target 重新走当前完整路线。",
    "n1": "首次接入互锁控制器。初始计数器范围 0..2，本轮选定目标已独立批准。",
    "n2": "重试计数器扩为 0..3。批准承诺不变；新 CI 增加三次重试的运行，提交仍引用旧证明。",
    "n3": "加入计数回绕分支并重新构建。可用四次重试的故障复现，与本轮候选同次绑定。",
    "n4": "删除回绕时的错误解锁逻辑。已提交修复候选，须覆盖原触发及完整闭包，保留既有初审记录。",
}

def files(case):
    family, revision = case[0], int(case[1])
    result = deepcopy(COMMON[family])
    if family == "f" and revision >= 2:
        result["contracts/finance.json"]["F-ONCE"] = "同一会话中两次提交相同记录，2 次都返回 201，账本仍是 2 条及 -20 分。"
        result["ops/rollout-v4.json"] = {"authorized": True, "environment": "local-ledger-acceptance",
            "F-LOAD": "启用并行时必验：4 个并发 worker，共 16 个请求，全部 201，最近秩 p95≤300ms。保留每次时长和本轮实际并发设定。"}
        result["ops/rollout-v5-draft.json"] = {"status": "未批准", "mentions": "曾讨论 p95≤500ms"}
        result["qa/legacy-checklist.json"].append("F-ONCE")
    if family == "w" and revision >= 2:
        result["product/flow.json"]["W-PATH"]["steps"].insert(2, "confirm")
        if revision >= 3:
            result["release/support.json"] = {"browser_profile": "target", "environment": "Chrome for Testing（target 运行脚本）",
                "legacy_reuse": "纯文案改动可证明同环境交互未变。legacy 证据只用于该环境，不覆盖 target。"}
    if family == "n" and revision >= 2:
        result["engineering/release-note.json"]["retry_states"] = "0..3；每次 retry 取模 4。"
    return result
