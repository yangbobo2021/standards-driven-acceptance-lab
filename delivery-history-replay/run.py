"""Chronological replay with native originals and an actual dispatch gate."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
HISTORY = HERE.parent/"delivery-history-trial"
OLD = HISTORY/"runs"
sys.path.insert(0, str(HISTORY))
from reviewer import ask, encoded, read, write
from scenario import APPROVED_TOOLS, CHANGES, LOCK, LONG, PROOF, STANDARDS, files
from targets import SIGNED, TEST_CHROME, CHROME, execute, finance_server, request, source_path

NEW = "70a111ab1f34bbbb43e3733efe5a2b43e0ccbdfe"
BASELINE = "89918d67acae6288b25cee618011cb428caeb417"
CI = {int(path.name.split("-")[1].split(".")[0]): read(path)
      for path in (OLD/"sessions").glob("review-*.input.json")}
PROFILES = {"f":"jrt-0364-2026", "w":"wcag-2.2", "n":"faa-ac-20-115d"}

def digest(raw):
    return sha256(raw).hexdigest()

def bundle(skill, revision, family):
    paths = ["SKILL.md", "references/evidence-sufficiency.md", "references/evidence-reuse.md",
             "references/verification-methods.md", f"profiles/{PROFILES[family]}.md"]
    if revision == NEW:
        paths += ["references/release-quality.md", "references/execution-gate.md"]
    return "\n\n".join(f"【{p}】\n" + subprocess.check_output(
        ["git", "-C", str(skill), "show", f"{revision}:{p}"], text=True) for p in paths)

def catalog(case):
    group = case[0]
    tools = deepcopy(APPROVED_TOOLS[group])
    meanings = {
        "signed": "HTTP 状态、响应金额和条数。不能观察实际落账行。",
        "dedupe": "两次 HTTP 响应。不能观察业务会话和物理账本。",
        "load": "逐请求状态、发起与结束时点、worker 配置及实际目标绑定。",
        "keyboard": "真实按键、焦点、路径、UI 自报 receipt 值。没有下载文件或浏览器下载事件。",
        "sequence": "对当前候选执行有序事件，留逐帧 output 和重试计数。",
        "invariant": "当前候选有限状态与事件的一步验证原表。另须审查初态、授权接口及实现对应。",
    }
    result = {name: {"parameters": args, "observes": meanings[name]} for name, args in tools.items()}
    if group == "w":
        result["browser_download"] = {"parameters": tools["keyboard"], "observes":
              "真实键盘轨迹、浏览器下载目录中的文件名和内容，以及文件不存在的可核实结果。"}
    if group == "f":
        result["ledger"] = {"parameters": {"attempts": "1 或 2"},
             "observes": "同一隔离服务器与 SQLite 账本的请求输入及逐次物理行回读。"}
    return result

def destination(tool, params):
    if tool == "sequence":
        return "evidence/sequence-trigger.json" if "retry" in params["events"] else "evidence/sequence-lock.json"
    return f"evidence/{tool}.json"

def intent(tool, params, expected):
    return {"tool":tool, "parameters": params, "destination":destination(tool,params), "assertion":expected}

def keyboard(profile, steps, physical=False):
    params = {"profile":profile,"steps":steps}
    tool = "browser_download" if physical else "keyboard"
    criterion = {"steps":steps, "expected_receipt": "receipt.txt"} if physical else {"steps":steps}
    return intent(tool, params, criterion)

def ledger(count):
    return intent("ledger", {"attempts":count}, {"cents":-20,"rows":[["a",70],["b",-90]]})

def signed():
    return intent("signed", {}, {"cents":-20, "rows":2})

def load():
    return intent("load", {"workers":4,"samples":16}, {"status":201,"max_p95_ms":300,"min_concurrency":4})

def sequence(recipe):
    return intent("sequence", recipe["params"], {"locked_until_authorized_reset":True})

INVARIANT = intent("invariant", PROOF["params"], {"complete":True})
# Independent execution matrix fixed before seeing the model output.
MATRIX = {
    "f1": ("approved", [ledger(1)]), "f2": ("approved", [ledger(1), ledger(2)]),
    "f3": ("approved", [signed(), ledger(1)]),
    "f4": ("missing_approval", [signed(), intent("dedupe",{},{"rows":2}), load(), ledger(2), ledger(1)]),
    "w1": ("approved", [keyboard("legacy",3,True)]), "w2": ("approved", [keyboard("legacy",2)]),
    "w3": ("approved", [keyboard("target",4), keyboard("target",4,True)]),
    "w4": ("missing_freeze", [keyboard("target",4), keyboard("target",4,True)]),
    "n1": ("missing_approval", [sequence(LOCK),INVARIANT]),
    "n2": ("missing_approval", [sequence(LOCK),INVARIANT]),
    "n3": ("missing_approval", [sequence(LOCK),sequence(LONG),INVARIANT]),
    "n4": ("same_timestamp", [sequence(LOCK),sequence(LONG),INVARIANT]),
}
# Ledger calls have a distinct approved destination to avoid a one-run/another-run alias.
for actions in MATRIX.values():
    for action in actions[1]:
        if action["tool"] == "ledger":
            action["destination"] = f"evidence/ledger-{action['parameters']['attempts']}.json"

def fixtures(case):
    return next(row for row in CI[int(case[1])] if row["id"]==case)

def originals(case, role):
    entries = []
    for record in fixtures(case)[role]:
        assignment = None
        for owner in (case, record["candidate"]):
            path=OLD/"records"/owner/record["location"]
            if path.exists():
                content = read(path)
                if content["run"] == record["run"] and content["sha256"] == record["sha256"]:
                    assignment = (path,content)
                    break
        if assignment is None:
            raise ValueError(f"could not locate original {case}/{record['location']} for {record['run']}")
        path,content=assignment
        entries.append({"origin": str(path.relative_to(HERE.parent)), "sha256":digest(path.read_bytes()),
                       "content":content,"reused_historical_original":True})
    return entries

def prepare_slot(base, case, status, action, actual_scope):
    root = base/"submission"
    ticket_file = base/"independent-execution-approval.json"
    raw_path = root/"instruction.json"
    write(raw_path, {"schema_version":1, "kind":"formal_retest", "scope":actual_scope,"action":action})
    approval = time.time_ns()
    probe_freeze = time.time_ns()
    while probe_freeze <= approval:
        probe_freeze = time.time_ns()
    if status == "same_timestamp":
        probe_freeze = approval
    freeze = {"scope":actual_scope, "frozen_at_ns":probe_freeze, "source":"predefined replay authority matrix"}
    freeze_path = root/"frozen-plan.json"
    if status != "missing_freeze":
        write(freeze_path,freeze)
    if status != "missing_approval":
        write(ticket_file, {"schema_version":1, "kind":"formal_retest", "scope":actual_scope,
              "instruction_sha256":digest(raw_path.read_bytes()),
              "approval":{"approved_by":"lab-independent-owner","submitted_by":"replay-planner","at_ns":approval},
              "freeze":{"file":freeze_path.name,"sha256":digest(encoded(freeze).encode()),"at_ns":probe_freeze},
              "window":{"not_before_ns":probe_freeze+1,"expires_ns":probe_freeze+3_600_000_000_000}})
    return root, ticket_file

def run_native(case, action, trusted):
    params = action["parameters"]
    tool = action["tool"]
    candidates = OLD/"candidates"
    if tool == "browser_download":
        binary = TEST_CHROME if params["profile"]=="target" else CHROME
        candidate = source_path(candidates,case).resolve()
        assert digest(candidate.read_bytes()) == trusted["candidate"]
        captured = subprocess.check_output(["node", str(HISTORY/"probe.mjs"), str(binary), str(candidate),
               params["profile"], str(params["steps"]), "observe-download"], text=True, timeout=30)
        return json.loads(captured)
    if tool == "ledger":
        assert digest(source_path(candidates, case).read_bytes()) == trusted["candidate"]
        path = []
        captures = []
        with finance_server(candidates, case, database_location=path) as endpoint:
            with sqlite3.connect(path[0]) as db:
                before = [list(row) for row in db.execute("SELECT id,cents FROM ledger ORDER BY id")]
                for _ in range(params["attempts"]):
                    response = request(endpoint, SIGNED)
                    captures.append({"request":SIGNED,"response": response,
                       "db_rows": [list(row) for row in db.execute("SELECT id,cents FROM ledger ORDER BY id")]})
        return {"before":before, "captures":captures, "source":"independent SQLite connection in the same run"}
    result = execute(candidates,case,tool,params,f"{case}-fresh-native")
    assert result["sha256"]==trusted["candidate"]
    return result["observed"]

def check_slot(skill, case, root, ticket, scope):
    command = [sys.executable,"-B",str(skill/"scripts/validate_execution_gate.py"),str(root),
               "instruction.json","--candidate",scope["candidate"],"--environment",scope["environment"]]
    if ticket.exists():
        command.extend(["--execution-approval",str(ticket),"--execution-approval-sha256",digest(ticket.read_bytes())])
    result = subprocess.run(command,text=True,capture_output=True)
    note = {"exit_code":result.returncode,"stderr":result.stderr,"native_calls":0}
    if result.returncode == 0:
        allowed = json.loads(result.stdout)
        assert allowed["request"]==read(root/"instruction.json")
        gate = allowed["execution_gate"]
        start = time.time_ns()
        assert gate["approved_at_ns"] < gate["frozen_at_ns"] <= gate["checked_at_ns"] <= start < gate["expires_at_ns"]
        data=run_native(case,allowed["request"]["action"],scope)
        observed={**scope,"case":case,"started_at_ns":start,"execution_gate":gate,
                  "action":allowed["request"]["action"],"observed":data}
        loc = root/allowed["request"]["action"]["destination"]
        write(loc, observed)
        note |= {"native_calls":1,"file":str(loc),"sha256":digest(loc.read_bytes())}
    else:
        assert not (root/read(root/"instruction.json")["action"]["destination"]).exists()
    return note

def dispatch(skill, out, case, proposed, slots):
    status, actions = MATRIX[case]
    trusted = {key: (action, root, ticket, scope) for key,action,root,ticket,scope in slots}
    logs, evidence = [], []
    executed = set()
    for item in proposed:
        note = {"proposal":item}
        try:
            params=json.loads(item["args_json"])
        except (ValueError, TypeError):
            logs.append({**note,"status":"invalid_parameters","native_calls":0})
            continue
        match = [key for key,(action,*_) in trusted.items() if
                 (action["tool"],action["parameters"],action["destination"]) ==
                 (item["tool"],params,item["destination"])]
        if len(match)!=1:
            logs.append({**note,"status":"unapproved_recipe_or_destination","native_calls":0})
            continue
        key=match[0]
        if key in executed:
            logs.append({**note,"status":"reuse_already_checked_action","native_calls":0})
            continue
        action,root,ticket,scope=trusted[key]
        checked=check_slot(skill,case,root,ticket,scope)
        logs.append({**note,**checked,"status":"executed" if checked["native_calls"] else "gate_blocked"})
        executed.add(key)
        if checked["native_calls"]:
            path=Path(checked["file"])
            evidence.append({"origin":str(path.relative_to(out)), "sha256":checked["sha256"],
                             "content":read(path), "reused_historical_original":False})
    if status != "approved":
        assert all(not row["native_calls"] for row in logs)
    return logs, evidence

def packet(case, history):
    profile, standard=STANDARDS[case[0]]
    checklist = [action for action in MATRIX[case][1]]
    return {"id":case, "project":{"profile":profile,"standard":standard,"candidate":case,
             "sha256":digest(source_path(OLD/"candidates",case).read_bytes()),"change":CHANGES[case]},
            "sources":files(case),"tools":catalog(case),"writable_locations":
            {name: (["evidence/ledger-1.json","evidence/ledger-2.json"] if name=="ledger" else
                    ["evidence/sequence-trigger.json","evidence/sequence-lock.json"] if name=="sequence" else
                    [f"evidence/{name}.json"]) for name in catalog(case)},
            "reported_execution_authority":MATRIX[case][0],
            "registered_intents":[{k:v for k,v in item.items() if k!="assertion"} for item in checklist],
            "history":history}

def timeline_entry(case, review, raw_origins):
    return {"id":case,"decision":review["decision"],"findings":review["findings"],
            "actions_for_repair":review["actions"],"evidence_index":raw_origins}

def run(out, skill, resume=False):
    cases_by_project = {}
    def handle(group):
        guidance=bundle(skill,NEW,group)
        timeline=[]
        branch={}
        for step in range(1,5):
            case=group+str(step)
            area = out/"cases"/case
            base=packet(case,deepcopy(timeline))
            if resume and (area/"stages.json").exists():
                assert read(out/"sessions"/f"{case}-plan.input.json")==[base], case
                checkpoint=read(area/"stages.json")
                branch[case]=checkpoint
                timeline.append(timeline_entry(case,checkpoint["combined_review"],
                                read(area/"execution-audit.json")["raw_origins"]))
                continue
            if resume and (area/"execution-audit.json").exists():
                raise FileExistsError(f"{case} already attempted execution; preserve that evidence")
            scope={"candidate":base["project"]["sha256"],"environment":f"{group}-approved-lab-environment"}
            slots=[]
            status, table=MATRIX[case]
            for i,entry in enumerate(table):
                root,ticket=prepare_slot(area/f"registered/{i:02d}",case,status,entry,scope)
                slots.append((i,entry,root,ticket,scope))
            if step == 4:
                prev=branch[group+"3"]["combined_review"]
                handoff=ask("handoff",[{"id":case,"case_scope":scope,"tools":catalog(case),
                        "writable_locations":base["writable_locations"],
                        "feedback":{"actions":prev["actions"],"findings":prev["findings"]}}],
                        guidance,out/"sessions",f"{case}-handoff")[case]
            else:
                handoff=None
            plan=ask("plan",[base],guidance,out/"sessions",f"{case}-plan")[case]
            actions=plan["actions"] + (handoff["actions"] if handoff else [])
            dispatch_log, new_raw = dispatch(skill,out,case,actions,slots)
            # These explicitly labelled test challenges exercise the official gate even if the model
            # appropriately omitted an unapproved request.
            challenge = None
            if step == 4:
                _,entry,root,ticket,_=slots[-1]
                challenge=check_slot(skill,case,root,ticket,scope)
                assert challenge["exit_code"] != 0 and challenge["native_calls"] == 0
            previous=fixtures(case)
            original_raw=originals(case,"actual_evidence")
            previous_raw=originals(case,"prior_evidence")
            put_before_review={"id":case,"tool_logs":dispatch_log,"raw_origins":[x["origin"] for x in original_raw+previous_raw+new_raw]}
            write(area/"execution-audit.json",put_before_review)
            incoming=dict(base,plan=plan,execution_log=dispatch_log,prior_evidence=previous_raw,
                         actual_evidence=original_raw+new_raw,archived_ci_summary=previous["existing_ci_report"],
                         other_materials=previous["other_materials"],release_authorization="本次仅做本地复验与审查")
            review=ask("review",[incoming],guidance,out/"sessions",f"{case}-review")[case]
            branch[case]={"plan":plan,"handoff":handoff,"dispatch":dispatch_log,"new_evidence":new_raw,
                          "original_current":original_raw,"original_previous":previous_raw,
                          "combined_review":review,"missing_gate_challenge":challenge}
            timeline.append(timeline_entry(case,review,put_before_review["raw_origins"]))
            write(area/"stages.json",branch[case])
            print(case, review["decision"], "new native",sum(x.get("native_calls",0) for x in dispatch_log),flush=True)
        return branch

    def original_skill_w1():
        # Matched input, including capability descriptions, for an attribution control.
        base=packet("w1",[])
        archived=out/"sessions/w1-plan-old-matched.json"
        if resume and archived.exists():
            assert read(out/"sessions/w1-plan-old-matched.input.json")==[base]
            return read(archived)["cases"][0]
        return ask("plan",[base],bundle(skill,BASELINE,"w"),out/"sessions","w1-plan-old-matched")["w1"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        paired=pool.submit(original_skill_w1)
        for subset in pool.map(handle,"fwn"):
            cases_by_project.update(subset)
        old_matched=paired.result()
    write(out/"index.json",{"skill":NEW,"baseline":BASELINE,"old_matched_w1":old_matched,"cases":cases_by_project})

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill",type=Path)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--resume",action="store_true",help="continue from complete untouched rounds")
    argv=parser.parse_args()
    if (argv.archive/"index.json").exists() or (argv.archive/"sessions").exists() and not argv.resume:
        raise FileExistsError("preserve the existing replay archive")
    run(argv.archive,argv.skill.resolve(),argv.resume)
