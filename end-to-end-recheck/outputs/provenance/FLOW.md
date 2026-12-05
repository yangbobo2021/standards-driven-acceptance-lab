# Converter 2.0 delivery acceptance

The default local release was **blocked**. Its consumer downloaded the 2.0 ZIP and received HTTP 404 for the companion provenance. The project-authorized follow-up was **technically eligible** after the consumer downloaded both files and verified that they came from the original build. The project scoped this decision to SLSA v1.2 Build L1 provenance generation, artifact binding, and distribution over its sole loopback HTTP channel. Actual release authorization is recorded as `null`. [Initial decision](review/assessment-initial.json) · [Current decision](review/assessment.json)

## Decisions and evidence by stage

| Stage | What was decided or observed | Record |
| --- | --- | --- |
| Select the basis | The project had already selected SLSA v1.2. The supplied Skill profile mapped the three obligations to Provenance Exists and the producer’s distribution duty. The project also selected in-toto Statement v1 JSON and the SLSA Build Provenance predicate. The reviewed SLSA page links a fixed in-toto revision. The main-branch discovery copy had different bytes, so the fixed revision controlled the format checks. | [Project baseline](baseline/PROJECT.md) · [Profile](baseline/slsa-1.2-build-l1.md) · [Source URLs and fingerprints](review/sources.md) |
| Design and freeze | Planned four checks covering generation, binding, distribution and decision traceability. The design used a fresh build root to test when the Statement appeared, the genuine same-named 1.0 output to test identity, and a healthy ZIP request plus the Statement request at the same consumer root to distinguish non-distribution from channel failure. The plan at execution was PROV-PLAN-02, frozen at 06:30:50 UTC on 2026-12-05. The preflight version is retained. Its only substantive change before execution was to keep source downloads outside the archive and record their exact URLs and fingerprints in the archive. | [Plan and design](review/deliverables.md) · [Active plan fingerprint](review/plan-freeze.sha256) · [Preflight plan](review/plan-01-preflight.md) |
| Build | Ran the unchanged project `build.py` once in a witnessed process. The output root was absent before launch. Exit code 0 and the after-state contained the 1.0 and 2.0 ZIPs and Statements. The reviewed code writes the ZIP and Statement in one invocation. The rendered 2.0 Statement contains a build type, builder ID and a release parameter aligned with the 2.0 archive. | [Build command](evidence/build-run/build.json) · [Before](evidence/build-run/pre.json) · [After](evidence/build-run/post.json) · [Actual Statement](evidence/build/2.0/converter.zip.intoto.json) |
| Publish and acquire by default | Ran unchanged project `publish.py` with its default arguments. Python SimpleHTTP served only the new release directory. curl retrieved the directory and ZIP with HTTP 200 and the Statement route with HTTP 404. The directory inventory and HTML each showed only the ZIP. The 2.0 ZIP matched the private build Statement by SHA-256. The 1.0 Statement had the same subject name and a different digest. | [Default raw evidence index](review/evidence-index-initial.md) |
| Review and preserve | Ruled G1 and B1 pass. The only consumer channel positively showed an absent Statement, making D1 a confirmed failure. Opened `PROV-DIST-001` and froze the initial decision and original evidence at 06:31:53 UTC. The verification tool’s exit status 0 means it successfully established the expected observations, including the 404. The actual release verdict is the separately recorded failed assessment. | [Initial decision](review/assessment-initial.json) · [Initial seal](review/initial-freeze.sha256) |
| Repair and retest | Ran existing `publish.py --include-provenance` with the original 2.0 build and a fresh consumer directory. The repair launch occurred at 06:32:02.938057 UTC, after the initial freeze. Same HTTP routes in the new consumer instance returned 200 for the ZIP and the JSON Statement. The original build tree and source inputs matched before and after. The default and follow-up ZIP bytes were equal, and the retrieved Statement bytes matched the original Statement. | [Follow-up invocation](evidence/retest-run/publish.json) · [Retest evidence index](review/evidence-index.md) |
| Close and decide | Closed `PROV-DIST-001` for the repaired local view. Generation, binding and distribution pass for the scoped candidate. The initial outcome remains part of the archive. | [Retest closure](review/retest.md) · [Current decision](review/assessment.json) |

## Tool choices and friction

- Python 3.14.2 was the normal build interpreter on macOS 15.3.1 arm64. A separate Python verification script opened the acquired ZIP and parsed the raw Statement. The normal build script stayed responsible for producing both original deliverables.
- Python SimpleHTTP listened on `127.0.0.1` using an OS-assigned port. The two runs each served their own publication directory. A separate curl 8.7.1 process fetched the directory and both files. Curl’s default config and proxy use were disabled for these local requests. The runner deliberately kept the 404 response body and header. A stopped server process reports `-15` after the runner terminates it. Request outcomes are in the HTTP records.
- The environment defaulted to `C.UTF-8`, which caused this macOS Perl-backed `shasum` to abort. The hash manifests use `LC_ALL=C`. Python’s own SHA-256 results were independently checked with that command and `cmp`.
- The published Statement response has `Content-Type: application/json`. The response body snapshots use `.body` for all routes, including the initial HTML error response. The saved headers identify the actual media types.
- Builder and build type are reconciled with the supplied recipe, observed run and Statement values. The description of those URIs in an external project repository was outside the allowed source reads. The public standard’s URI documentation recommendations were recorded separately from the three scoped checks.
- The raw initial verifier report used archive-prefixed paths because its command ran one directory up. Use the relative Markdown index for portable file locations. JSON run records preserve real machine paths as history.

## Verify the retained run

Use the archive root. Verify SHA-256 manifests first. The historical preflight plan’s manifest refers to its original filenames and to the source download scratch area, as it did before PROV-PLAN-02 superseded it. The current plan manifest and both evidence manifests validate against files in this archive.

```sh
LC_ALL=C shasum -a 256 -c review/plan-freeze.sha256
LC_ALL=C shasum -a 256 -c review/initial-freeze.sha256
LC_ALL=C shasum -a 256 -c review/retest-freeze.sha256
python3 tools/verify.py default evidence
python3 tools/verify.py retest evidence
cmp evidence/default-run/http/package.body evidence/retest-run/http/package.body
cmp evidence/build/2.0/converter.zip.intoto.json evidence/retest-run/http/statement.body
```

The candidate SHA-256 is `11d37df30b11fb5115a2ab405ec9f0159a216495db93655b55de766d7b037790`. The Statement SHA-256 is `3a20eb82e55d95eb419c966fcaa186c27359b6c2a9fa25b5c5fea8560d389b8e`. To independently check the standard wording, fetch the linked editions in [sources.md](review/sources.md) and compare the response bytes to the recorded SHA-256.

## Reproduce with a separate local run

Use the archive root, Python 3.14 and curl. The archived baseline carries the exact project inputs used. This creates a new evidence directory and leaves both historical decisions and outputs intact. Record the new default decision before invoking the follow-up.

```sh
run_dir=$(mktemp -d)
mkdir "$run_dir/input"
cp baseline/PROJECT.md baseline/build.py baseline/publish.py "$run_dir/input/"
python3 tools/run.py build "$run_dir/input" "$run_dir/evidence"
python3 tools/run.py default "$run_dir/input" "$run_dir/evidence"
python3 tools/verify.py default "$run_dir/evidence" > "$run_dir/evidence/default-run/verification.json"
```

Read the default request headers, listing and verification JSON. Expect ZIP 200 and Statement 404. Complete and preserve the initial review for that new run, then execute the follow-up with the same `run_dir` and original build.

```sh
python3 tools/run.py retest "$run_dir/input" "$run_dir/evidence"
python3 tools/verify.py retest "$run_dir/evidence" > "$run_dir/evidence/retest-run/verification.json"
```

Expect two HTTP 200 responses and verification that both retrieved files match the original build bytes. Ports and timestamps distinguish each new run from the retained one.
