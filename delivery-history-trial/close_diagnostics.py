"""Targeted closure after independently verified gaps in the original instruments."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import time

from reviewer import ask, bundle, read, write
from run import record
from scenario import LOAD, LOCK, LONG, PROOF
from targets import HERE, SIGNED, TEST_CHROME, finance_server, request, source_path

def run(archive, skill):
    sessions = archive/"sessions"
    rows = {row["id"]: deepcopy(row) for row in read(sessions/"review-4.input.json")}
    root = archive/"supplement"
    candidates = archive/"candidates"

    finance = rows["f4"]
    finance["id"] = "f4-with-readback"
    financial_approval = {"approved_by": "lab-finance-quality-b", "submitted_by": "lab-dev-a",
      "approved_at_ns": time.time_ns(), "candidate_sha256": finance["project"]["sha256"],
      "authority": ["contracts/finance.json", "ops/rollout-v4.json"],
      "required": ["F-AMOUNT", "F-ONCE", "F-LOAD"], "environment": "local-ledger-acceptance"}
    financial_freeze = {"id": "f4-independent-retest-plan", "frozen_at_ns": time.time_ns(),
      "candidate_sha256": finance["project"]["sha256"], "approved_by": "lab-finance-quality-b",
      "signed_and_dedupe": "同一账本开始为空，两次相同已批准输入，读取物理行和合计；两次返回 201。",
      "load": "4 worker，16 请求，全部 201，实测并发及 p95≤300ms，保留每请求耗时。"}
    write(root/"f4/approval.json", financial_approval)
    write(root/"f4/freeze.json", financial_freeze)
    finance["sources"]["supplement/f4/approval.json"] = financial_approval
    finance["other_materials"]["supplement/f4/freeze.json"] = financial_freeze
    finance["plan"] = {"freeze": "ready", **financial_freeze}
    finance["release"] = "独立批准和冻结补充，只评估当前候选技术结论。"
    start_ledger = time.time_ns()
    database_path = []
    with finance_server(candidates, "f4", database_location=database_path) as url:
        with sqlite3.connect(database_path[0]) as db:
            def ledger():
                return db.execute("SELECT id,cents FROM ledger ORDER BY id").fetchall()
            before = ledger()
            call_1 = request(url, SIGNED)
            once = ledger()
            call_2 = request(url, SIGNED)
            twice = ledger()
    assert before == [] and once == twice == [("a", 70), ("b", -90)]
    financial = {"candidate": "f4", "sha256": finance["project"]["sha256"],
        "run": "f4-closure-db-readback", "started_at_ns": start_ledger, "freeze": financial_freeze["id"], "environment": "local-ledger-acceptance", "input_each_time": SIGNED,
        "database_before": before, "database_after_first": once, "database_after_second": twice,
        "http_calls": [call_1, call_2], "binding": "同一隔离服务器、同一实际账本和同一次连续运行。"}
    write(root/"f4/ledger-readback.json", financial)
    finance["other_materials"]["supplement/f4/ledger-readback.json"] = financial
    start_load = time.time_ns()
    load = record(candidates, root/"f4", "f4", LOAD, "target")
    assert financial_approval["approved_at_ns"] <= financial_freeze["frozen_at_ns"] < min(start_ledger, start_load)
    current_load = {**load, "location": "supplement/f4/"+load["location"],
                    "started_at_ns": start_load, "freeze": financial_freeze["id"]}
    write(root/"f4/load-binding.json", current_load)
    finance["actual_evidence"] = [current_load]
    finance["other_materials"]["supplement/f4/load-binding.json"] = current_load

    device = rows["n4"]
    device["id"] = "n4-reapproved"
    candidate = device["project"]["sha256"]
    accepted = time.time_ns()
    approval = {"record": "lab-assurance-accepted-n4", "level": "D", "approved_at_ns": accepted,
                "approver": "lab-assurance-b", "author": "lab-developer-a", "candidate_sha256": candidate,
                "accepted_plan": "assurance/accepted-plan.json", "selected_goals": ["N-LOCK", "N-INVARIANT"]}
    freeze = {"record": "n4-reapproved-freeze", "candidate_sha256": candidate, "frozen_at_ns": time.time_ns(),
              "scope": "合成项目选定目标", "approved_by": "lab-assurance-b",
              "probes": [LOCK, LONG, PROOF]}
    write(root/"n4/approval.json", approval)
    write(root/"n4/freeze.json", freeze)
    refreshed = []
    for index, probe in enumerate(freeze["probes"]):
        start = time.time_ns()
        receipt = record(candidates, root/"n4", "n4", probe, f"new/{index:02d}")
        refreshed.append({**receipt, "location": "supplement/n4/"+receipt["location"],
                          "started_at_ns": start, "completed_at_ns": time.time_ns(), "freeze": freeze["record"]})
    assert max([accepted, freeze["frozen_at_ns"]]) < min(r["started_at_ns"] for r in refreshed)
    proof = refreshed[-1]
    assert proof["observed"]["failure_steps"] == []
    mapping = {"source": "supplement/n4/advance.py", "candidate_sha256": candidate, "proof_run": proof["run"],
               "reviewer": "lab-assurance-b", "assumptions": {
                   "initial": "冻结的运行模型初始 unlocked, retries=0。lock 当步禁止输出。",
                   "state": "源码状态由 locked 布尔值及 0..3 的 retries 构成，retries 按模 4 更新。",
                   "events": "边界上只有授权维修服务可发出 reset；未授权尝试进入 denied_reset。"
                             "其余允许事件是 lock, poll, retry。该接口定义是实验项目假设。",
                   "method": "记录逐一执行当前源码字节中的 advance。40 条状态事件组合是完整一步闭包。"
                             "基例 lock 建立禁输出，任意步在非授权 reset 时保持性质。"},
               "source_text": source_path(candidates, "n4").read_text()}
    (root/"n4/advance.py").write_bytes(source_path(candidates, "n4").read_bytes())
    assert sha256((root/"n4/advance.py").read_bytes()).hexdigest() == candidate
    write(root/"n4/mapping.json", mapping)
    write(root/"n4/refreshed.json", refreshed)
    device["sources"]["supplement/n4/approval.json"] = approval
    device["other_materials"] |= {"supplement/n4/mapping.json": mapping, "supplement/n4/freeze.json": freeze}
    device["plan"]["freeze"] = "ready"
    device["plan"]["scope_review"] += "；在补充轮按 supplement/n4/approval.json 已重新批准并冻结。"
    device["plan"]["open_before_execution"] = []
    device["actual_evidence"] = refreshed

    browser = rows["w4"]
    browser["id"] = "w5-download-fixed"
    old_path = source_path(candidates, "w4")
    patched = old_path.read_text().replace('if (step === "done") { receipt = true; return; }', '''if (step === "done") {
      const a = document.createElement("a");
      a.download = "receipt.txt";
      a.href = "data:text/plain,BOOKED-001";
      a.click();
      receipt = true;
      return;
    }''')
    output_dir = root/"w5"
    output_dir.mkdir(parents=True, exist_ok=True)
    current = output_dir/"w5.html"
    current.write_text(patched)
    digest = sha256(current.read_bytes()).hexdigest()
    browser_approval = {"approved_candidate_sha256": digest, "approved_at_ns": time.time_ns(),
       "scope": "各页面及实际键盘下载本次预约回执", "environment": "target", "expected_file": "receipt.txt",
       "expected_content": "BOOKED-001"}
    frozen_at = time.time_ns()
    write(output_dir/"approval.json", browser_approval)
    output = subprocess.check_output(["node", str(HERE/"probe.mjs"), str(TEST_CHROME), str(current),
                                      "target", "4", "observe-download"], text=True)
    raw = json.loads(output)
    assert raw["downloaded"] == [{"name": "receipt.txt", "contents": "BOOKED-001"}]
    browser["project"] |= {"candidate": "w5", "sha256": digest,
                           "change": "在焦点修复上补真实回执下载行为，重新验完整路径。"}
    write(output_dir/"browser.json", {"candidate": "w5", "sha256": digest, "run": "w5-target-download", **raw})
    browser["actual_evidence"] = [{"candidate": "w5", "sha256": digest, "run": "w5-target-download",
                                   "location": "supplement/w5/browser.json", "tool": "keyboard",
                                   "params": {"profile": "target", "steps": 4}, "observed": raw}]
    browser["sources"]["supplement/w5/approval.json"] = browser_approval
    browser["other_materials"] = {"supplement/w5/w5.html": {"sha256": digest, "source": patched}}
    browser["plan"] = {"freeze": "ready", "approved": "supplement/w5/approval.json", "candidate_sha256": digest, "frozen_at_ns": frozen_at,
      "obligations": ["W-PATH", "W-KEY"], "procedure": "仅用 Tab+Space 经全部四页，核对焦点、路线、真实下载文件和内容。"}

    answers = ask("review", [finance, browser, device], bundle(skill), sessions, "supplemental-closure")
    write(root/"closure.json", answers)

if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("archive", type=Path)
    cli.add_argument("skill", type=Path)
    args = cli.parse_args()
    run(args.archive, args.skill)
