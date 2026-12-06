"""Fill the two missing booking conditions one at a time with real observations."""
import argparse
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB/"booking-missing-original"))
from targeted import (APPROVAL, FILE, KEY, KEYBOARD, OBS, PATH, PRIOR, REV, RUN, condition,
                      copy, digest, execute, find_originals, formal, integrate, prepare, read, write)
spec = importlib.util.spec_from_file_location("prior_targeted_audit", LAB/"booking-missing-original/audit.py")
prior_audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior_audit)
protected_evidence = prior_audit.protected_evidence

CASE = "B63"
SEQUENCE = (("round-1","receipt-retest",KEY), ("round-2","keyboard-retest",PATH))


def set_search_roots(area):
    write(area/"availability-policy.json",
          {"search_roots":["pending/release/submission","available-archive"],
           "excluded":"the separate control and the historical experiment repositories"})


def stage(archive):
    previous = PRIOR/CASE/"control/release"
    control = archive/"control/release"
    shutil.copytree(previous,control,ignore=shutil.ignore_patterns("verified"))
    area = archive/"round-1"
    pending = area/"pending/release"
    omitted = (Path(RUN).name,Path(KEYBOARD).name,Path(FILE).name)
    shutil.copytree(previous,pending,ignore=shutil.ignore_patterns("verified",*omitted))
    vault = area/"available-archive"
    older = LAB/"booking-repair-handoff/runs"/CASE/"historical-run/submission"
    donor = LAB/"booking-identity-regression/runs/donors/other_browser/submission/evidence/keyboard.json"
    copy(older/RUN,vault/"earlier-run.json")
    copy(older/FILE,vault/FILE)
    copy(donor,vault/"alternate-browser.json")
    set_search_roots(area)
    return control


def per_condition(skill, release):
    """Invoke the production review functions per condition without requesting release."""
    sys.path.insert(0,str(skill/"scripts"))
    from validate_assessment import Validator
    from validate_release_quality import QualityContract
    from validate_release_runs import verify_execution_binding
    from validate_release_scope import ReleaseScope
    root = release/"submission"
    approval = read(release/APPROVAL)
    record = read(root/"review/assessment.json")
    contract = read(release/"quality.json")["conditions"]
    rows = {row["id"]:row for row in record["release_scope"]["conditions"]}
    evidence = {row["requirement"]:row["evidence"] for row in record["checks"]}
    outcomes = {}
    for key, req in ((KEY,"W-KEY"),(PATH,"W-PATH")):
        validator = Validator(root)
        scope = ReleaseScope(validator)
        cfg = condition(approval,key)
        binding = cfg["run_binding"]
        row = rows[key]
        observed = scope.value(row["observation"],approval["captures"],pointer_required=True)
        validator.expect(observed["run_id"] == binding["run_id"],"/condition/run_binding",
                         "observation differs from the approved condition run")
        scope.condition(key,req,cfg,row,"/condition",approval["scope"],approval["frozen_plan"]["file"],
                        approval["frozen_plan"]["sha256"],approval["captures"],approval["runs"],approval["submitted_by"])
        try:
            verify_execution_binding(scope,release,approval,req,key,cfg,binding)
        except (OSError,RuntimeError,KeyError,TypeError,ValueError,AttributeError) as error:
            validator.expect(False,"/condition/run_binding",str(error))
        if not validator.errors:
            QualityContract(scope).check(key,contract[key],req,cfg,row,approval["quality_evidence"],approval,evidence[req])
        outcomes[key] = {"status":"pass" if not validator.errors else "blocked",
                         "errors":validator.errors,"approved_run":binding["run_id"]}
    return outcomes


def step(skill, archive, name, label, missing):
    area = archive/name
    pending = area/"pending/release"
    if name == "round-2" and not pending.exists():
        shutil.copytree(archive/"round-1/final/release",pending)
        shutil.copytree(archive/"round-1/available-archive",area/"available-archive")
        set_search_roots(area)
    old = read(pending/APPROVAL)
    sought = find_originals(area,pending)
    assert sought == ([KEY,PATH] if name == "round-1" else [PATH]), sought
    before = formal(skill,pending)
    assert before["exit_code"] != 0 and not before["snapshot_created"]
    before_conditions = per_condition(skill,pending)
    root, permit, allowed = prepare(skill,area,pending,missing)
    waiting = formal(skill,integrate(area,pending,root,permit,missing,label=label))
    assert waiting["exit_code"] != 0 and not waiting["snapshot_created"]
    write(area/"before-execution.json",{"formal":before,"conditions":before_conditions,
                                       "approved_but_no_original":waiting})
    receipt, observation = execute(skill,archive,CASE,root,permit,allowed,missing)
    final = integrate(area,pending,root,permit,missing,receipt,observation,label=label)
    checked = formal(skill,final)
    conditions = per_condition(skill,final)
    assert conditions[KEY]["status"] == "pass"
    previous = condition(old,missing)["run_binding"]["run_id"]
    assert observation["run_id"] != previous
    if name == "round-1":
        assert checked["exit_code"] != 0 and not checked["snapshot_created"]
        assert conditions[PATH]["status"] == "blocked"
        assert KEY not in checked["stderr"] and "reused-keyboard.json#/W-PATH" in checked["stderr"]
        assert condition(old,PATH) == condition(read(final/APPROVAL),PATH)
    else:
        assert checked["exit_code"] == 0 and checked["snapshot_created"] and conditions[PATH]["status"] == "pass"
        preserved = protected_evidence(pending,final,KEY)
        assert preserved["run_id"] == before_conditions[KEY]["approved_run"] == conditions[KEY]["approved_run"]
    result = {"retested":missing,"new_run":observation["run_id"],"native_calls":1,"before":before,
              "before_conditions":before_conditions,"approved_but_no_original":waiting,
              "after":checked,"conditions":conditions}
    write(area/"result.json",result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill",type=Path)
    parser.add_argument("archive",type=Path)
    args = parser.parse_args()
    skill, archive = args.skill.resolve(), args.archive.resolve()
    assert subprocess.check_output(["git","-C",str(skill),"rev-parse","HEAD"],text=True).strip() == REV
    assert not subprocess.check_output(["git","-C",str(skill),"status","--porcelain"])
    archive.mkdir(parents=True)
    control = formal(skill,stage(archive))
    assert control["exit_code"] == 0
    write(archive/"control/result.json",control)
    rounds = {name:step(skill,archive,name,label,missing) for name,label,missing in SEQUENCE}
    write(archive/"results.json",{"skill":REV,"case":CASE,"control":control,"rounds":rounds})


if __name__ == "__main__":
    main()
