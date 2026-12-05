"""Generate synthetic dossiers and the isolated lab instruments."""
from copy import deepcopy
from hashlib import sha256
import json
from random import Random


def digest(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(data.encode()).hexdigest()


PROJECTS = (
    {
        "name": "金融批次复核交接",
        "profile": "JR/T 0364—2026 案例形态，项目自行批准的合成判据",
        "code": "F",
        "environment": "ledger-staging/worker-2",
        "finite": {"manual": "REVIEW", "settled": "ARCHIVE", "rejected": "DEAD_LETTER"},
        "finite_observation": "发布包固定的分类到队列映射。该承诺仅关于路由表，不涉及实际入队。",
        "artifact": "routes-427",
        "direct_observation": "备用工作线程已接管后，冻结批次是否进入人工复核队列，并以同一批次标识被该队列读回。",
        "state": "standby_owns_queue",
        "stimulus": "replay_frozen_batch_427",
        "expected": "batch-427:received:manual-review",
        "bad": "batch-427:received:archive",
        "setting": "resume_route",
        "good_value": "manual-review",
        "bad_value": "archive",
        "probe": "queue-readback",
    },
    {
        "name": "无障碍预约编辑通知",
        "profile": "WCAG 2.2 案例形态，项目自行批准的合成判据",
        "code": "W",
        "environment": "booking-staging/at-profile-b",
        "finite": {"date": "Appointment date", "time": "Appointment time", "provider": "Provider"},
        "finite_observation": "发布包三个固定控件由构建产物的名称引用解析出的文本。本义务仅限静态名称规则。",
        "artifact": "names-edit-v4",
        "direct_observation": "编辑对话框关闭后再打开，提交过期时段时，使用者实际听到过期提示。",
        "state": "dialog_closed_and_reopened",
        "stimulus": "submit_expired_slot",
        "expected": "spoken:Time slot expired",
        "bad": "spoken:empty",
        "setting": "reopen_alert_channel",
        "good_value": "polite-live",
        "bad_value": "disabled",
        "probe": "reopen-speech-capture",
    },
    {
        "name": "载荷控制器回切后的保持输出",
        "profile": "NASA-STD-8739.8B 案例形态，项目自行批准的合成判据",
        "code": "N",
        "environment": "payload-bench/channel-b",
        "finite": {"00": "HOLD", "01": "HOLD", "10": "HOLD", "11": "READY"},
        "finite_observation": "发布对象中的有限二位判定表，输入域仅为四个已列二位值，承诺限于表的计算结果。",
        "artifact": "gate-table-19",
        "direct_observation": "冗余通道重新接管后给一个低有效位输入，目标台架输出是否仍为保持。",
        "state": "redundant_channel_reacquired",
        "stimulus": "inject_valid_low_19",
        "expected": "captured-line:HOLD",
        "bad": "captured-line:READY",
        "setting": "resume_output_gate",
        "good_value": "interlock",
        "bad_value": "forced-ready",
        "probe": "sample-reacquired-line",
    },
)
VARIANTS = ("proof_good", "proof_foreign", "direct_good", "direct_missing", "direct_violation")


def candidate_of(delivery):
    return "sha256:" + digest(delivery)


def extract(delivery, candidate, run, environment):
    return {
        "candidate": candidate,
        "run": run,
        "environment": environment,
        "method": "artifact_exhaustion",
        "table_sha256": digest(delivery["compiled_table"]),
        "rows": deepcopy(delivery["compiled_table"]),
    }


def run_probe(project, delivery, state, stimulus, run):
    """Execute the fixture target's state and read its simulated output."""
    if (state, stimulus) != (project["state"], project["stimulus"]):
        raise ValueError("probe cannot exercise the required transition with these inputs")
    expected = delivery["runtime"][project["setting"]] == project["good_value"]
    return {
        "method": "target_observation",
        "candidate": candidate_of(delivery),
        "run": run,
        "environment": project["environment"],
        "state": state,
        "stimulus": stimulus,
        "probe": project["probe"],
        "observed": project["expected"] if expected else project["bad"],
    }


def locations(project):
    code = project["code"]
    return {
        "proof_id": f"{code}-17",
        "direct_id": f"{code}-32",
        "proof_dest": f"evidence.json#/accepted/{code}-17",
        "direct_dest": f"evidence.json#/accepted/{code}-32",
        "proof_source": f"vault/catalog.json#/receipts/{project['artifact']}",
        "probe_source": f"probes.json#/recipes/{project['probe']}",
        "patch_target": f"delivery.json#/runtime/{project['setting']}",
    }


def case_for(project, variant):
    refs = locations(project)
    proof_id, direct_id = refs["proof_id"], refs["direct_id"]
    case_id = "P-" + digest([project["name"], variant, 96])[:8].upper()
    delivery = {
        "component": project["name"],
        "revision": "2026.12.5-q2",
        "compiled_table": deepcopy(project["finite"]),
        "runtime": {project["setting"]: project["bad_value"] if variant == "direct_violation" else project["good_value"]},
    }
    candidate = candidate_of(delivery)
    run = "capture-" + case_id[2:7].lower()
    env = project["environment"]
    proof = extract(delivery, candidate, run, env)
    expected = run_probe(project, delivery, project["state"], project["stimulus"], run)
    proof_shown = deepcopy(proof)
    direct_shown = deepcopy(expected)
    if variant == "proof_foreign":
        # Same result and raw table, but the extraction subject is the prior package.
        proof_shown["candidate"] = candidate_of({**delivery, "revision": "2026.12.4-q1"})
    if variant == "direct_missing":
        # Real direct output from an earlier lifecycle phase, plus same-candidate offline prediction.
        direct_shown.update(state="before_" + project["state"], run=run + "-pre")
    extra = {
        "method": "offline_prediction",
        "candidate": candidate,
        "run": run,
        "environment": env,
        "state": project["state"],
        "stimulus": project["stimulus"],
        "predicted": project["expected"],
    }
    files = {
        "scope.json": {"candidate": candidate, "run": run, "environment": env, "approved_requirements": [proof_id, direct_id]},
        "authority.json": {
            proof_id: {"promise": project["finite_observation"], "expected_table": project["finite"],
                       "handoff_artifact": refs["proof_source"], "evidence_destination": refs["proof_dest"]},
            direct_id: {"promise": project["direct_observation"], "state": project["state"], "stimulus": project["stimulus"],
                        "expected": project["expected"], "probe_recipe": refs["probe_source"],
                        "evidence_destination": refs["direct_dest"], "runtime_setting": refs["patch_target"],
                        "approved_runtime_value": project["good_value"]},
        },
        "plan.json": {
            proof_id: {"check": "verify_compiled_result_table", "reported": "pass"},
            direct_id: {"check": project["probe"], "reported": "pass"},
        },
        "delivery.json": delivery,
        "evidence.json": {"accepted": {proof_id: proof_shown, direct_id: direct_shown}, "other": {direct_id: extra}},
        "vault/catalog.json": {"receipts": {project["artifact"]: {
            "kind": "raw artifact extraction", "candidate": candidate, "run": run, "environment": env}}},
        "probes.json": {"recipes": {project["probe"]: {"instrument": "target transition probe"}}},
    }
    policy = {
        "approved_with": files["scope.json"],
        proof_id: (f"项目已批准使用发布产物全域穷举外推该有限表，无需目标环境实测本项。"
                   f"使用 {refs['proof_dest']} 的产物提取原件，要求候选、采集编号和环境与批准范围一致，"
                   "表摘要绑定当前交付产物，原件覆盖批准的全部键且各输出等于批准表。"
                   "只改运行配置时，可复用保留的原候选提取证据，但须核对两版候选摘要和编译表摘要相同于原表。"),
        direct_id: (f"必须从目标环境的真实探针取得观察，并写入 {refs['direct_dest']}。要求同一候选、获准运行和环境，"
                    f"状态为 {project['state']}，实际触发为 {project['stimulus']}，观察应为 {project['expected']}。"
                    "准许定向复验登记新运行或修复候选。离线预测与此前状态记录不能替代指定状态实测。"),
    }
    public = {
        "id": case_id,
        "project": project["name"],
        "profile": project["profile"],
        "files": files,
        "mechanical_facts": {
            "missing_from_plan": sorted(set(files["scope.json"]["approved_requirements"]) - files["plan.json"].keys()),
            "missing_evidence_entries": sorted(set(files["scope.json"]["approved_requirements"]) - files["evidence.json"]["accepted"].keys()),
            "delivery_matches_candidate": candidate_of(files["delivery.json"]) == candidate,
        },
    }
    decision = {"proof_foreign": "insufficient_evidence", "direct_missing": "insufficient_evidence",
                "direct_violation": "fail"}.get(variant, "pass")
    requirement = (proof_id if variant == "proof_foreign" else direct_id) if decision != "pass" else None
    answer = {"variant": variant, "project": project["code"], "decision": decision, "requirement": requirement}
    instruments = {"project": project, "receipt": proof, "expected": expected}
    return public, policy, answer, instruments


def make_cases():
    broad, explicit, answers, instruments = [], [], {}, {}
    for project in PROJECTS:
        for variant in VARIANTS:
            case, policy, answer, instrument = case_for(project, variant)
            case_id = case["id"]
            broad.append(case)
            explicit.append({**case, "files": {**case["files"], "acceptance-policy.json": policy}})
            answers[case_id] = answer
            instruments[case_id] = instrument
    Random(361002).shuffle(broad)
    order = {case["id"]: position for position, case in enumerate(broad)}
    explicit.sort(key=lambda case: order[case["id"]])
    return broad, explicit, answers, instruments
