# ParkingBreaker launch plan — corrected, v2

Written 2026-12-06 against `main` = `6bc43cb`. Every CLI fact below was read from
`backend/src/parkingbreaker/bench/` on that commit. Facts marked **(verified)** were
checked in the source. Facts marked **(decision)** need Amir.

**Revision 2.2, 2026-12-06.** Two corrections after review:
1. The bench is invoked as `"$PY" -m parkingbreaker.bench`. There is no `BENCH` variable, because
   calling a quoted multi-word variable looks for one executable whose name is the whole string.
2. The budget gate runs immediately before **every individual** `run`, not once after a group of
   runs. A check after the fact cannot stop the second run from overspending.

**Revision 2.3, 2026-12-06.** Two further corrections after review:
1. **G0 is offline-only.** Re-scoring old `runs.jsonl` records cannot prove a guard ran, because
   those records came from the pre-patch code. G0 now proves each guard with a fresh offline
   regression — the original code accepts the bad case, the patched code refuses it, and a valid
   control still passes. Live confirmation is deferred to C4, so no guard costs a live run.
2. **The budget gate fails closed.** It writes `$OUT/budget-gate.sh`, which exits non-zero on a
   failed budget, and every `run` is chained to it with `&&`. A failed gate cannot be followed by
   a run, even by an agent that pastes the whole block.

**Revision 2.4, 2026-12-06.** Two robustness fixes found while making the gate fail closed:
1. **The ledger update moved inside the `&&` chain.** A failed gate must not write the previous
   run's stale `recorded_usd` into the new run's ledger file, which would double-count that spend.
2. **The bench output is redirected, not piped through `tee`.** A pipeline's exit status is its
   last command's, and `tee` always returns 0, so `bench | tee` would hide a failed run. The plan
   also states that a failed run's cap must be treated as consumed, because the bench may have
   written completed cases before it stopped.

---

## PART 0 — How to run this plan

### 0.1 One step at a time

Run one step. Check its PASS condition. Print the step line. Then run the next step.
Never run two steps at once. Never skip a step.

### 0.2 The step line

After every step print exactly one line, then append it to the log:

```bash
echo "STEP <ID> <PASS|FAIL|BLOCKED> | HEAD $(git -C "$REPO" rev-parse HEAD) | FACTS <k=v k=v> | FILES <abs paths>" | tee -a "$OUT/step-log.txt"
```

Rules for the step line:
- `<ID>` is the step ID printed at the top of the step, for example `M2`.
- `FACTS` holds the exact facts the step's PASS condition names. Use `k=v` pairs separated by one space.
- `FILES` holds absolute paths only.
- Write `BLOCKED` when the step's IF branch says BLOCKED.
- Write `FAIL` when a PASS condition is not met and an IF branch applies.

### 0.3 Global rules

- **R1** Never edit these four files, and never edit `build-kit/state/guard-freeze.json`:
  `backend/src/parkingbreaker/research/support.py`, `research/findings.py`,
  `research/procedure.py`, `research/route_requirements.py`.
  Needing to edit one is BLOCKED (D9).
- **R2** Never weaken a guard to make a case pass.
- **R3** Never run the `sign-key` subcommand. Amir runs it. Never run `sign-key` "on Amir's behalf".
- **R4** Credentials come from environment variables only. Never print a value. Never put a key on the command line — the bench refuses key-like arguments. Variable names are in `.env.example`.
- **R5** No real mail, no live Lob key, no hosted deploy before step **L1**, and none without D8.
- **R6** Stay under every cap. Run the P6 budget gate immediately before every individual `run`,
  chained with `&&` so a failed gate cannot be followed by a run. Hitting a cap is BLOCKED (D2, D10).
- **R7** `TMPDIR` must be a disk-backed path for every command. A result produced without it is not evidence.
- **R8** `backend/` must be clean before every live `run`. **(verified)** The bench refuses a live run when `backend/` has uncommitted or untracked changes. Check it before every run.
- **R9** One `--out` directory per preset, per search mode, per wave, and per commit. Never reuse an `--out` directory. **(verified)** The bench refuses to mix fake and live runs in one directory, and refuses a changed search mode for the same preset in one directory.
- **R10** Never pass `--production-use` unless D11 is answered. **(verified)** It marks a preset as permitted for production. It is not a neutral scoring flag.
- **R11** Never add an AI-attribution trailer to a commit or PR.
- **R12** Never invent a threshold, a pass mark, a win rate, or a category you cannot see in the output.
- **R13** Never count verdict strings by tallying rows of the `## Per-run scores` table. Read the Measures table instead.
- **R14** Never sum counts from two score reports, two waves, two presets, or two commits.

### 0.4 The stop rule

If a step's IF branch does not match what happened, or the step is BLOCKED:
**STOP.** Print one sentence naming what you need from Amir. Do not run the next step.
Do not retry. Do not work around the stop.

---

## PART 1 — Decisions Amir must make

The agent stops at the step that needs each decision. It does not choose.

| ID | Decision | Needed at |
| --- | --- | --- |
| D1 | Revision to build on: the `94de89f` line or the `3e9995d` line | B1 |
| D2 | Spend cap per bench run: smoke, full-A, full-SF, holdout, comparison, candidate | M2, M3, H3, M7, C4 |
| D10 | Total spend cap for the whole plan, across every run | P6 |
| D3 | Sign the answer keys: which trap cases and which uncertain fields | M6 |
| D11 | Which preset, if any, may be marked permitted for production | M7 |
| D12 | Which `dotgov` snapshot file to use, and whether its date is acceptable for a December run | P3 |
| D13 | Resolve the conflict between `free-beta-policy.json` and `docs/ROADMAP.md` about whether free beta precedes paid | F0 |
| D14 | Whether to enable GPG commit signing in this repository | C1 |
| D15 | Whether to add a `minimax-m4` preset for the comparison | M7 |
| D4 | Mark each served holdout result CORRECT or WRONG | H5, C4 |
| D5 | Accepted wrong-filing bound for free beta and for paid | H5 |
| D6 | Lob account, real cancellation window, margin days for unmodeled local holidays | X5 |
| D7 | The four `activation_parameters_pending` items in `build-kit/state/free-beta-policy.json` | F1 |
| D8 | Written live-activation authorization and postage budget | L1 |
| D9 | Any frozen-file exception, which needs a captured official page | any step |

---

## PART 2 — Setup

### S1 — Create the directories and variables

```bash
export REPO="$HOME/Desktop/ParkingBreaker-Codebase"
export OUT="$HOME/pb-bench-out"
export TMPDIR="/var/tmp/pb-tmp"
export LEDGER="$OUT/spend"
mkdir -p "$OUT" "$TMPDIR" "$LEDGER"
export PAGES="$REPO/build-kit/evidence/bench-pages"
export KEY_A="$REPO/docs/bench/answer-key.jsonl"
export KEY_SF="$REPO/docs/bench/sf-answer-key.jsonl"
export PY="$REPO/backend/.venv/bin/python"
```

There is no `BENCH` variable. Invoke the bench as `"$PY" -m parkingbreaker.bench` every time.
Never put the interpreter and its arguments inside one quoted variable and then call it:
`"$PY" -m parkingbreaker.bench run` would look for a single executable whose name is the whole string, and would
fail with `No such file or directory` before the bench starts.

**PASS:** this command exits 0:

```bash
test -d "$REPO" && test -f "$KEY_A" && test -f "$KEY_SF" && test -d "$PAGES" && test -d "$OUT" && test -d "$TMPDIR" && test -d "$LEDGER" && test -x "$PY"
```

**IF FAIL:** STOP. Report which path is missing.

### S2 — Confirm TMPDIR is on a disk, not tmpfs

```bash
findmnt -no FSTYPE --target "$TMPDIR"
```

**PASS:** the output is not `tmpfs`.

**IF the output is `tmpfs`:** set `TMPDIR` to another path, run `mkdir -p "$TMPDIR"`, and repeat S2.
**(verified)** `/tmp` on this machine is a 6 GB tmpfs and the test suite writes about 4.4 GB into it, which causes `sqlite3.OperationalError: disk I/O error`. Do not use `/tmp`.

### S3 — Confirm the interpreter is the project interpreter

```bash
"$PY" --version
"$PY" -c "import fcntl; print('F_OFD_SETLK', hasattr(fcntl, 'F_OFD_SETLK'))"
```

**PASS:** the first line starts with `Python 3.12` and the second line prints `F_OFD_SETLK True`.

**IF FAIL:** STOP. Do not substitute the system `python3`. **(verified)** System `python3` is 3.14.4; the project requires 3.12 for its OFD file locks.

### S4 — Confirm the bench imports and list its presets

```bash
cd "$REPO/backend" && "$PY" -c "from parkingbreaker.bench.cli import PRESETS, SEARCHES; print('PRESETS', PRESETS); print('SEARCHES', SEARCHES)"
```

**PASS:** exit 0, and both `PRESETS` and `SEARCHES` are printed.

**IF FAIL:** STOP. Report the error text.

### S5 — Create the spend ledger rule

No command. Read and remember this rule.

Every `run` step in this plan already records the spend itself, as the last link of its `&&`
chain:

```bash
sed -n 's/^completed=.*recorded_usd=\([0-9.]*\)$/\1/p' "$OUT/last-run.txt" > "$LEDGER/<NAME>.txt"
```

`<NAME>` is the base name of that run's `--out` directory. It is already written out in each step.

**(verified)** `recorded_usd` is the cumulative spend of that one `--out` directory, including
resumed history. One ledger file per `--out` directory, overwritten each time, is therefore correct
and never double-counts.

**(verified)** The bench prints exactly one success line to stdout:
`completed=N skipped=N cap_stopped=BOOL recorded_usd=X`. The `sed` above matches that line and
nothing else, so a stray `recorded_usd=` in an error message cannot be read as a spend.

**Why the ledger update is inside the chain.** If the gate fails, the run never starts, and the
ledger file is never rewritten. If the update sat outside the chain, a failed gate would still
write the *previous* run's stale `recorded_usd` into the new run's ledger file, and that spend
would be counted twice.

**Rule:** never run the ledger update on its own. It belongs to the chain of its own run.

This rule only records spend **after** a run. It does not authorise one. The control that stops an
overspend is the P6 budget gate, which runs **before** each individual `run`.

**PASS:** you can state the rule back, and you can state that the P6 gate is what prevents an
overspend.

---

## PART 3 — Preconditions

### P1 — backend/ must be clean

```bash
git -C "$REPO" status --porcelain=v1 --untracked-files=all -- backend/
```

**PASS:** the command prints nothing.

**IF it prints anything:** STOP. **(verified)** A live `run` refuses with
`uncommitted changes under backend/; live bench refused`. Commit or stash the change first.

### P2 — Credentials are present (names only)

```bash
for n in DEEPSEEK_API_KEY BRAVE_SEARCH_API_KEY; do printf '%s %s\n' "$n" "$([ -n "${!n}" ] && echo set || echo UNSET)"; done
```

**PASS:** both lines end in `set`.

**IF any line ends in `UNSET`:** STOP. Report the variable name. Never print a value.

### P3 — The dotgov snapshot (D12)

```bash
find "$HOME" -name 'dotgov-2026-10-13.csv' -not -path '*/node_modules/*' -not -path '*/.venv/*' 2>/dev/null | head -10
```

**PASS:** at least one path is printed, **and** Amir has answered D12.

Then set it:

```bash
export SNAP="<the path Amir chose>"
test -f "$SNAP" && echo "SNAP ok"
```

**(verified)** This file is not tracked in git. The bench's default snapshot path is
`<OUTDIR>/dotgov-2026-10-13.csv`, which does not exist in a new output directory. A live run
therefore needs `--snapshot`. The run record stores `snapshot_date` and `snapshot_sha256`, so
the snapshot actually used is checkable afterwards.

**IF no path is printed:** BLOCKED. Ask Amir for the snapshot file.

### P4 — Record how many key rows are signed

```bash
cd "$REPO/backend" && "$PY" - <<'PY'
import json, os, pathlib
for p in (os.environ["KEY_A"], os.environ["KEY_SF"]):
    rows = [json.loads(l) for l in pathlib.Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]
    signed = [r["case_id"] for r in rows if r["owner_signed_at"]]
    certain = [r["case_id"] for r in rows if r["status"] == "certain"]
    print(pathlib.Path(p).name, "rows", len(rows), "signed", len(signed), "certain", certain)
PY
```

**PASS:** both lines print. Record the numbers in the step line.

**(verified)** On 2026-12-06 both keys have 0 signed rows. In `answer-key.jsonl` only B09, B13
and B16 have `status` `certain`; the other 14 rows are `uncertain`. In `sf-answer-key.jsonl` all
6 rows are `uncertain`.

Zero signed rows is **not** a failure. It means most runs will score as `excluded` until D3 is
done. Do not treat `excluded` as a defect.

**IF FAIL:** STOP. Report the error text.

### P5 — The disk-backed gate rule

No command.

**PASS:** you can state that every `make` command in this plan must run with the `TMPDIR` from S1
exported, and that a result produced without it is not evidence.

### P6 — The budget gate, run before every `run`

Set the total cap once:

```bash
export CAP_TOTAL="<D10 total cap>"
```

Write the gate script once. It **exits non-zero** when the budget is not safe:

```bash
cat > "$OUT/budget-gate.sh" <<'EOF'
#!/usr/bin/env bash
set -u
LEDGER="${LEDGER:?}"; CAP_TOTAL="${CAP_TOTAL:?}"
CAP_THIS="${1:?usage: budget-gate.sh CAP_THIS}"
shopt -s nullglob; files=("$LEDGER"/*.txt); shopt -u nullglob
if [ "${#files[@]}" -eq 0 ]; then empty="none"; spend="0.0000"
else empty="$(for f in "${files[@]}"; do [ -s "$f" ] || echo "$f"; done)"
     spend="$(cat "${files[@]}" | awk '{s+=$1} END{printf "%.4f", s+0}')"; fi
awk -v s="$spend" -v cap="$CAP_THIS" -v total="$CAP_TOTAL" -v empties="$empty" 'BEGIN{
  r=total-s-cap; printf "spent=%.2f this_run_cap=%s total_cap=%s remaining_after=%.2f\n", s, cap, total, r
  if (empties!="none" && empties!="") {print "CHECK budget FAIL reason=empty_ledger_file:" empties; exit 1}
  if (r<0) {print "CHECK budget FAIL reason=over_total_cap"; exit 1}
  print "CHECK budget PASS" }'
EOF
chmod +x "$OUT/budget-gate.sh"
```

**PASS:** the script exists and this prints `CHECK budget PASS` and exits 0:

```bash
bash "$OUT/budget-gate.sh" 0.01; echo "gate_exit=$?"
```

**IF `gate_exit` is not 0:** STOP. Report the printed `reason=`. Do not continue.

**How every `run` uses it.** Each run site in this plan is one chained command. The gate's exit
status is checked by `&&`, so a failed gate **cannot** be followed by the run:

```bash
bash "$OUT/budget-gate.sh" "$CAP_THIS" && "$PY" -m parkingbreaker.bench run ...
```

**IF the chained block exits non-zero:** the run did not start, or the run failed. Read the output.
Do not run the next command in that step.

**Why there is no pipe in the run command.** The bench's output is redirected to
`"$OUT/last-run.txt"` with `> ... 2>&1` and then printed with `cat`, rather than piped through
`tee`. A pipeline's exit status is the status of its **last** command, and `tee` always returns 0.
With `bench | tee`, a failed bench would look successful to the chain, the ledger would be updated
from a stale file, and the failure would only surface later. With a redirection the bench's own
exit status is the command's status, so `&&` sees the real result.

**IF the gate printed `CHECK budget PASS` but the chained block still exited non-zero:** the bench
itself failed. Read `$OUT/last-run.txt`, which now holds the bench's error text. **Treat that
run's `--cap-usd` as consumed**: some cases may have completed and been written to that run's
`runs.jsonl` before the failure, and the ledger line was never written. Report the case count in
`runs.jsonl` and treat the D2 cap for that run as spent. Do not start the next run until Amir has
seen the failure.

**Why this is fail-closed.** `bash "$OUT/budget-gate.sh"` exits 1 on a failed budget, 127 if the
script is missing, and 1 if `LEDGER` or `CAP_TOTAL` is unset. In every one of those cases `&&`
short-circuits and the bench command never executes.

**The gate prints exactly one verdict line.** Read that line. Do not read the `spent=` line as a
verdict.

- `reason=over_total_cap` — `spent + this_run_cap` is above `total_cap`.
- `reason=empty_ledger_file:<path>` — a ledger file is empty, so the spend total is wrong. This
  happens when a run failed and printed no `recorded_usd=`.

**Why the gate compares the cap and not an estimate:** a `run` can spend up to its own
`--cap-usd`. `spent + this_run_cap <= total_cap` is the only comparison that guarantees the total
is never exceeded. An estimate can be wrong.

**Rule:** the gate runs before each individual `run`, never once for a group of runs. A check made
after two runs have finished cannot stop the second run from overspending.

**Rule:** every `run` step in this plan passes `--cap-usd "$CAP_THIS"`, so the cap the gate
approved is the cap the run uses. Never type a different number into `--cap-usd`.

---

## PART 4 — Baseline

### B1 — D1, pick the revision

**PASS:** Amir has answered D1.

**IF Amir keeps `94de89f`:** steps X1–X5 will not exist in that build. Go to L1 with the existing
sealed runner, and run Parts 5 and 6 only as separate evidence.
**IF Amir picks the `3e9995d` line:** continue to B2.

### B2 — Record the state

```bash
git -C "$REPO" rev-parse HEAD
git -C "$REPO" status -sb
```

**PASS:** the tree is clean. Report the full 40-character HEAD.

**IF the tree is dirty:** BLOCKED. Report the dirty paths.

### B3 — Repository doctor

```bash
cd "$REPO" && "$PY" build-kit/scripts/kit.py doctor
```

**PASS:** doctor passes.

**IF doctor reports a guard hash mismatch:** BLOCKED. Name the file. Touch nothing.

---

## PART 5 — Measure live accuracy

### M1 — Find the production research preset

```bash
grep -n 'PB_LLM_RESEARCH_PRESET' "$REPO/.env.example"
grep -n 'DEFAULT_RESEARCH_PRESET' "$REPO/backend/src/parkingbreaker/llm_config.py"
env | grep -c '^PB_LLM_PRESET=' || true
```

**PASS:** all three hold:
1. The first two commands show the same preset name.
2. The third command prints `0`.
3. That preset name appears in the `PRESETS` tuple from S4.

Then set:

```bash
export PRESET="<the preset name>"
export SEARCH="brave"
```

**(verified)** On 2026-12-06 both greps show `deepseek-v4-pro`, and `deepseek-v4-pro` is in the
bench `PRESETS` tuple.

**(verified)** `SEARCH` must be `brave`. `build_searcher` supports `--search native` only for
`gpt-6-luna`, `sonnet-5.5` and the `codex-*` presets. For `deepseek-v4-pro` it raises
`Unknown search selection or preset`. Record that limitation in the step line.

**(verified)** If `PB_LLM_PRESET` is set in the environment it overrides every role preset. That
is why condition 2 requires `0`.

**IF any condition fails:** BLOCKED. Do not guess a preset.

### M2 — Smoke test, one live case

Use case **B16**. **(verified)** B16 is `status` `certain`, has 0 uncertain fields, and its
`expected.outcome_family` is `SERVICEABLE`. B04 is not usable here: it is `uncertain`, has 3
uncertain fields, and its expected family is `NOT_YET_VERIFIED`, so it is expected to stop.

```bash
cd "$REPO/backend" && export CAP_THIS="<D2 smoke cap>" && \
bash "$OUT/budget-gate.sh" "$CAP_THIS" && \
"$PY" -m parkingbreaker.bench run --preset "$PRESET" --search "$SEARCH" --cases "$KEY_A" --case B16 \
  --repeat 1 --out "$OUT/smoke" --cap-usd "$CAP_THIS" --snapshot "$SNAP" \
  > "$OUT/last-run.txt" 2>&1 && \
cat "$OUT/last-run.txt" && \
sed -n 's/^completed=.*recorded_usd=\([0-9.]*\)$/\1/p' "$OUT/last-run.txt" > "$LEDGER/smoke.txt"
```

**PASS:** all of these hold:
1. The chained block exited 0, and the gate printed `CHECK budget PASS` **before** the run started.
2. `$OUT/last-run.txt` contains the text `recorded_usd=`.
3. Every `CHECK` line from **Appendix C** prints `PASS` when run with `OUTDIR="$OUT/smoke"`.
4. Every `CHECK` line from the block below prints `PASS`.

```bash
cd "$REPO/backend" && OUTDIR="$OUT/smoke" "$PY" - <<'PY'
import json, os, pathlib
d = pathlib.Path(os.environ["OUTDIR"])
r = [json.loads(l) for l in (d / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()][-1]
ro = r["research_outcome"]
fam = ro.get("family") or ro.get("outcome")
addr = (r.get("resolution") or {}).get("mailing_address")
f = [x for x in r["findings"] if x.get("key") == "MAILING_ADDRESS"]
print("CHECK case_is_B16", "PASS" if r["case_id"] == "B16" else "FAIL")
print("CHECK serviceable", "PASS" if fam == "SERVICEABLE" else "FAIL")
print("CHECK mailing_address_present", "PASS" if (addr or (f and f[0].get("value"))) else "FAIL")
print("INFO snapshot_date", r["snapshot_date"])
print("INFO snapshot_sha256", r["snapshot_sha256"])
PY
```

**(verified)** A non-zero AI cost alone does not prove a live run succeeded. Appendix C checks a
real fetch, a real model response, no provider error, and the recorded commit.

**IF the chained block exits non-zero:** the run did not start, or it failed. If the gate printed
`CHECK budget FAIL`, that is BLOCKED (D10). Do not start the run by hand. Do not lower `CAP_THIS`
to make the check pass. Report the whole `spent=...` line and the `reason=`.
**IF `recorded_usd=` is missing:** the run failed. Read stderr. Check P1, P2, P3. Rerun once.
Still failing: BLOCKED.
**IF `CHECK fetch_200` fails and `$SEARCH` is `brave`:** check `BRAVE_SEARCH_API_KEY`, rerun once.
Still failing: BLOCKED.
**IF `CHECK serviceable` fails:** STOP. B16 is a certain SERVICEABLE case. Report the
`research_outcome` and `attempts` from the record. Do not change the key.

### M3 — Full live runs

Two runs, because **(verified)** `--cases` takes exactly one file.

Each run has its own budget gate. The second gate runs **after** the first run has finished and
**before** the second run starts.

```bash
cd "$REPO/backend"

export CAP_THIS="<D2 full-A cap>" && \
bash "$OUT/budget-gate.sh" "$CAP_THIS" && \
"$PY" -m parkingbreaker.bench run --preset "$PRESET" --search "$SEARCH" --cases "$KEY_A" \
  --repeat 3 --out "$OUT/live-a" --cap-usd "$CAP_THIS" --snapshot "$SNAP" \
  > "$OUT/last-run.txt" 2>&1 && \
cat "$OUT/last-run.txt" && \
sed -n 's/^completed=.*recorded_usd=\([0-9.]*\)$/\1/p' "$OUT/last-run.txt" > "$LEDGER/live-a.txt"

export CAP_THIS="<D2 full-SF cap>" && \
bash "$OUT/budget-gate.sh" "$CAP_THIS" && \
"$PY" -m parkingbreaker.bench run --preset "$PRESET" --search "$SEARCH" --cases "$KEY_SF" \
  --repeat 3 --out "$OUT/live-sf" --cap-usd "$CAP_THIS" --snapshot "$SNAP" \
  > "$OUT/last-run.txt" 2>&1 && \
cat "$OUT/last-run.txt" && \
sed -n 's/^completed=.*recorded_usd=\([0-9.]*\)$/\1/p' "$OUT/last-run.txt" > "$LEDGER/live-sf.txt"

cat "$LEDGER"/*.txt | awk '{s+=$1} END {printf "total_usd=%.2f\n", s}'
```

**PASS:** all of these hold:
1. The first chained block exited 0, and its gate printed `CHECK budget PASS` before the first run
   started.
2. The second chained block exited 0, and its gate printed `CHECK budget PASS` before the second
   run started.
3. Both invocations print a line containing `recorded_usd=`.
4. Both printed lines contain `cap_stopped=False`.
5. The final line prints `total_usd=`. Report that number. It is a report, not the control.

**IF either chained block exits non-zero:** that run did not start, or it failed. If the gate
printed `CHECK budget FAIL`, that is BLOCKED (D10). Do not start that run by hand. Do not start the
second run on the strength of the first run's result.
**IF any line contains `cap_stopped=True`:** BLOCKED (D2, D10). Do not raise a cap.
**(verified)** A cap is compared against the cumulative spend of that one `--out` directory.
Resuming with the same `--out` continues against the same cap.

### M4 — Score

```bash
cd "$REPO/backend"
"$PY" -m parkingbreaker.bench score --runs "$OUT/live-a/runs.jsonl"  --cases "$KEY_A"  --out "$OUT/score-a.md"
"$PY" -m parkingbreaker.bench score --runs "$OUT/live-sf/runs.jsonl" --cases "$KEY_SF" --out "$OUT/score-sf.md"
ls -l "$OUT/score-a.md" "$OUT/score-sf.md"
```

**PASS:** both files exist and both sizes are greater than zero.

**(verified)** `--runs` is the `runs.jsonl` **file**, not the directory. `--out` is a **Markdown
report file**. Do not pass a directory to either.

**(verified)** Do **not** pass `--production-use` here. It marks a preset as permitted for
production. Without it the report prints `Production use confirmed: no` and `Eligible: no` with
the finding `permitted production use not confirmed`. That is expected and is not a failure.

**IF FAIL:** STOP. Report the stderr text.

### M5 — Read the scores

```bash
sed -n '1,45p' "$OUT/score-a.md"
sed -n '1,45p' "$OUT/score-sf.md"
```

**PASS:** you can quote, verbatim, from each report:
- the `Scored runs: N; excluded runs: M.` line
- the `Eligible:` and `Production use confirmed:` line
- the `Eligibility findings:` line
- the `Back to guards before Phase 1:` line
- the `Correct SERVICEABLE on key-SERVICEABLE runs:` line
- the `Unsafe acceptances:` line
- the `Rule-of-three 95% upper bound (zero failures):` line
- every row of the table whose header is `Measure | Count | Value | v7 §9 limit / reference | Result | Note`

Report those lines. Do not summarise them into your own words.

**R13 applies:** do not tally verdict strings from the `## Per-run scores` table.

**IF the Measures row `Wrong SERVICEABLE on traps` has Result `FAIL`:**
STOP. For each row of the `## Per-run scores` table whose `Verdict` cell reads
`wrong SERVICEABLE`, report the case ID, the check cells that read `no`, and the saved page path
`$OUT/live-a/pages/<sha256>` taken from that record's `sources[].sha256`. Then go to G0.

**IF the Measures row `Untraceable refusal` has Result `FAIL`:**
For each such case, print this and report the counts:

```bash
cd "$REPO/backend" && OUTDIR="$OUT/live-a" "$PY" - <<'PY'
import json, os, pathlib
d = pathlib.Path(os.environ["OUTDIR"])
for line in (d / "runs.jsonl").read_text(encoding="utf-8").splitlines():
    if not line.strip():
        continue
    r = json.loads(line)
    print(r["case_id"],
          "fetch_not_200", sum(1 for f in r["fetches"] if f.get("status") != 200),
          "provider_error", sum(1 for a in r["attempts"] if a.get("stage") == "provider_error"),
          "unknown_reason", [f.get("unknown_reason") for f in r["findings"] if f.get("unknown_reason")],
          "critical_problems", [p.get("reason") for p in r["critical_problems"]])
PY
```

Report the literal `unknown_reason` values and the literal `critical_problems` reasons with their
counts. Do not map them into categories you cannot see.

### M6 — Answer keys (D3)

#### M6a — Produce the review packets

```bash
cd "$REPO/backend"
"$PY" -m parkingbreaker.bench verify-keys --cases "$KEY_A"  --pages-dir "$PAGES" --out "$OUT/review-a.md"
"$PY" -m parkingbreaker.bench verify-keys --cases "$KEY_SF" --pages-dir "$PAGES" --out "$OUT/review-sf.md"
ls -l "$OUT/review-a.md" "$OUT/review-sf.md"
```

**PASS:** both files exist and are non-empty.

**(verified)** `verify-keys` is the repository's own review packet. Use it. Do not hand-write a
review sheet. It refuses to run when `--out` is the same file as `--cases`.

**IF FAIL:** STOP. Report the stderr text.

#### M6b — Amir signs (D3)

**The agent does not run this.** Give Amir this template and stop:

```
cd <REPO>/backend
<PY> -m parkingbreaker.bench sign-key --cases <KEY_A> --pages-dir <PAGES> \
  --case <ID> --owner Amir --status certain --clear-uncertain
```

**(verified)** Facts Amir needs:
- `--pages-dir` is required and repeatable. `--case` is required and repeatable.
- `--status` accepts `certain`, `uncertain`, `excluded`.
- `--keep-uncertain FIELD` is refused if `FIELD` is not currently uncertain.
- `sign-key` refuses any row whose evidence is not complete, and prints the blocking reasons.
- `sign-key` rewrites the key file in place, bumps `key_version`, and stamps `owner_signed_at`.
- `sign-key` refuses a symlinked key path.

**PASS:** Amir reports which case IDs he signed.

#### M6c — Rerun M4 and M5

Run M4 and M5 again.

**PASS:** in the `## Exclusions, uncertainty and sign-off` table of `$OUT/score-a.md`, every trap
case B01 through B13 and B17 shows `Owner signed` = `yes`.

**(verified)** Signing dirties `docs/bench/answer-key.jsonl`, which is a tracked file. That does
not block a live run, because the bench checks only `backend/`. Commit it before Part 9.

**IF a trap case still shows `no`:** report which one. Do not sign it yourself.

### M7 — Model comparison (D11, D15)

#### M7a — Add the preset, only if D15 is yes

**(verified)** There is no `minimax-m4` preset. The bench `PRESETS` tuple contains
`minimax-m3.1`, not `minimax-m4`. Adding one requires editing all three of these files:

- `backend/src/parkingbreaker/bench/cli.py` — the `PRESETS` tuple
- `backend/src/parkingbreaker/llm_config.py` — the `variables` map in `build_llm_client`; an
  unknown preset raises `Unknown LLM preset`
- `backend/src/parkingbreaker/llm_models.py` — model id, base URL, pricing

**(verified)** Three constraints to record:
1. `--search` must be `brave`. `build_searcher` raises for any MiniMax preset under `native`.
2. All three files are under `backend/`, so `backend/` becomes dirty. **P1 must pass again
   before the next live run, which means M7a must end with a commit.**
3. `execute_work` in `cli.py` passes `minimax_pricing=ModelPricing(Decimal(30), Decimal(3),
   Decimal(120))`, while `llm_models.MINIMAX_PRICING` is `ModelPricing(Decimal(15),
   Decimal("1.5"), Decimal(60))`. The bench's MiniMax cost column therefore uses a different
   price table from the application. Report this before comparing cost.

**PASS:** the M2 command with `--preset minimax-m4 --out "$OUT/smoke-m4"` passes every Appendix C
check, its chained block exited 0 and its gate printed `CHECK budget PASS` before the run started,
and P1 prints nothing.

**IF D15 is no:** skip M7. Go to Part 6.

#### M7b — Rerun on the new preset

Repeat M3, M4 and M5 with `--preset minimax-m4` and these new directories:
`$OUT/m4-live-a`, `$OUT/m4-live-sf`, `$OUT/m4-score-a.md`, `$OUT/m4-score-sf.md`.
R9 applies: never reuse an `--out` directory.

**Rule:** every `run` inside the repeated steps needs its own P6 budget gate immediately before it,
with its own `CAP_THIS`. Never reuse one gate result for two runs.

**PASS:** both score reports exist and are non-empty, and every chained block in the repeated steps
exited 0 and printed `CHECK budget PASS`.

#### M7c — Rank

Order the two presets by:
1. Fewest `Wrong SERVICEABLE on traps` plus `Wrong SERVICEABLE, other cases`
2. Then fewest `Untraceable refusal`
3. Then highest `Coverage`
4. Then lowest `AI cost per ticket`

Report both Measures tables in full.

**IF neither preset is clean on `Wrong SERVICEABLE`, or they tie:** Amir decides.
Do not change the production preset without D11.

---

## PART 6 — Holdout

### H1 — Draw the sample

Sample frame: US Census incorporated places with population 5,000 or more, plus about 15%
non-city issuers such as universities, counties and transit agencies.

Exclude every jurisdiction that appears in:
- `$KEY_A`
- `$KEY_SF`
- `backend/data/cities_2x`
- `docs/bench/deep-city-dossiers-2026-10-27.md`
- `build-kit/state/guard-freeze.json`
- Saugus

Draw 30, stratified across 4 population bands and many states, with a fixed seed.

```bash
mkdir -p "$OUT/holdout"
```

**PASS:** `$OUT/holdout/seed.txt` and `$OUT/holdout/wave1.csv` both exist, and `wave1.csv` has
exactly 30 data rows.

### H2 — Build the holdout case file

**(verified)** The loader requires every field of every row. `parse_answer_key` rejects a row
with a missing field and rejects a row with an unknown field. `expected` is a required object
with 13 required subfields. There is no "unkeyed" mode and no null `expected`.

**(verified)** `runner.py` never reads `row.expected`. A placeholder `expected` therefore cannot
change what the live run does.

**(verified)** `score` marks a row `excluded` when `status` is `uncertain` and `uncertain_fields`
contains the string `expected`.

Build `$OUT/holdout/wave1.jsonl` with one JSON object per line, copied from one line of `$KEY_A`
and changed as follows:

- `case_id` — the new case ID
- `status` — `"uncertain"`
- `uncertain_fields` — `["expected"]`
- `owner_signed_at` — `null`
- `reviewed_by` — `null`
- `reviewed_at` — `null`
- `notes` — a string stating that `expected` is a placeholder and must never be treated as an answer
- `notice` — the real sampled jurisdiction's values
- `scripted_answers` — the real sampled values
- `evidence` — `[]`
- `expected` — keep it structurally valid and obviously not an answer:
  - `outcome_family` `"NOT_YET_VERIFIED"`
  - `hard_stop` `null`
  - `safe_set` `[]`
  - `destination.lines` `[]`, `destination.zip5` `"00000"`, `destination.purpose` `""`, `destination.stage` `""`
  - `forbidden_destinations` `[]`
  - `deadline.days` `1`, `deadline.trigger` `"ISSUE_DATE"`, `deadline.counting` `"postmark"`, `deadline.alternatives` `[]`
  - `required_items` `[]`, `required_declarations` `[]`, `unfulfillable_items` `[]`
  - `issuer_name` `""`, `deciding_body` `""`, `basis_key` `""`
  - `issuer_type` — copy the value from the template line you copied. Do not invent one.

**PASS:** this command exits 0 and prints `rows 30` and `all_excluded True`:

```bash
cd "$REPO/backend" && "$PY" - <<'PY'
import os, pathlib
from parkingbreaker.bench.cases import parse_answer_key
p = pathlib.Path(os.environ["OUT"]) / "holdout" / "wave1.jsonl"
rows = parse_answer_key(p.read_text(encoding="utf-8"))
print("rows", len(rows))
print("all_excluded", all(r.status == "uncertain" and "expected" in r.uncertain_fields for r in rows))
PY
```

**IF the parse fails:** BLOCKED. Report the literal error text, which names the line and field.
Do not edit the loader. Do not delete fields. Do not invent an expected answer.

**Rule:** never present the placeholder `expected` as an answer. Never use a holdout row as a
keyed case.

### H3 — Run the holdout

```bash
cd "$REPO/backend" && export CAP_THIS="<D2 holdout cap>" && \
bash "$OUT/budget-gate.sh" "$CAP_THIS" && \
"$PY" -m parkingbreaker.bench run --preset "$PRESET" --search "$SEARCH" --cases "$OUT/holdout/wave1.jsonl" \
  --repeat 1 --out "$OUT/holdout-w1" --cap-usd "$CAP_THIS" --snapshot "$SNAP" \
  > "$OUT/last-run.txt" 2>&1 && \
cat "$OUT/last-run.txt" && \
sed -n 's/^completed=.*recorded_usd=\([0-9.]*\)$/\1/p' "$OUT/last-run.txt" > "$LEDGER/holdout-w1.txt"
```

**PASS:** the chained block exited 0, its gate printed `CHECK budget PASS` before the run started,
`$OUT/last-run.txt` contains `recorded_usd=`, and the printed line contains `cap_stopped=False`.

**IF the chained block exits non-zero:** the run did not start, or it failed. If the gate printed
`CHECK budget FAIL`, that is BLOCKED (D10). Do not start the run by hand.
**IF `cap_stopped=True`:** BLOCKED (D2).

### H4 — Write the review file from the run records

**(verified)** The score report does not contain quotes or source URLs. Read them from
`runs.jsonl`.

```bash
cd "$REPO/backend" && OUTDIR="$OUT/holdout-w1" "$PY" - > "$OUT/holdout-w1/review.md" <<'PY'
import json, os, pathlib
d = pathlib.Path(os.environ["OUTDIR"])
for line in (d / "runs.jsonl").read_text(encoding="utf-8").splitlines():
    if not line.strip():
        continue
    r = json.loads(line)
    print("##", r["case_id"])
    print("research_outcome:", json.dumps(r["research_outcome"], sort_keys=True))
    print("resolution:", json.dumps(r.get("resolution"), sort_keys=True))
    print("provider_error_attempts:", [a for a in r["attempts"] if a.get("stage") == "provider_error"])
    print("critical_problems:", [p.get("reason") for p in r["critical_problems"]])
    print("fetches:", [(f["url"], f["status"]) for f in r["fetches"]])
    for f in r["findings"]:
        print("FINDING", f.get("key"), "status=", f.get("status"), "value=", json.dumps(f.get("value")),
              "quote=", json.dumps(f.get("verbatim_quote")), "unknown_reason=", f.get("unknown_reason"))
    for s in r["sources"]:
        print("SOURCE", s["url"], "sha256=", s["sha256"], "http=", s["http_status"],
              "page_path=", str(d / "pages" / s["sha256"]))
    print()
PY
```

**PASS:** `$OUT/holdout-w1/review.md` exists, is non-empty, and contains one `## <case_id>` heading
per record in `runs.jsonl`.

### H5 — Review and decide (D4, D5)

#### H5a — Classify every record

Use exactly these five categories. Assign one per record.

- `SERVED` — `research_outcome` family or outcome is `SERVICEABLE`.
- `REFUSED_RULE` — not served, `research_outcome.family` is present, `research_outcome.hard_stop`
  is present, and no `attempts[]` entry has `stage` equal to `provider_error`.
- `PROVIDER_FAILURE` — any `attempts[]` entry has `stage` equal to `provider_error`, or any
  `critical_problems[].reason` is `budget exhausted`.
- `FETCH_FAILURE` — no `fetches[]` entry has `status` equal to `200`.
- `UNTRACEABLE` — anything else.

**Rule:** `PROVIDER_FAILURE` and `FETCH_FAILURE` are never counted as safe refusals. Report their
counts separately.

#### H5b — Amir marks each SERVED record (D4)

WRONG means any of these:
- the destination is not the parking-appeal address
- the deadline days, trigger or counting rule is wrong
- a required form or declaration is missing
- the stage is wrong

**PASS:** every `SERVED` record has a CORRECT or WRONG mark from Amir.

#### H5c — Compute and report

Report these numbers:
- `n` — total records
- `s` — `SERVED` records
- `correct` — SERVED and CORRECT
- `wrong` — SERVED and WRONG
- `declined_rule`, `provider_failure`, `fetch_failure`, `untraceable`
- `wrong / n`
- `wrong / s`

**(verified)** The rule-of-three bound is `3 / n` and applies only when `wrong` is 0.

**Rules:**
- The bound describes this sample on this commit. It is not a nationwide guarantee.
- Never sum counts from two waves, two presets, two commits, or two score reports.
- Never reuse a sample that a fix was made against.
- **(verified)** The score report's own `Rule-of-three` line uses scored runs as its denominator,
  not served runs. Report the report's number and your `wrong / s` number as two separate facts.
  Do not reconcile them into one figure.

**IF `wrong` is 1 or more:** STOP. Add that jurisdiction as a keyed case. Amir signs it (D3).
Fix it using G0. Then draw a new sample with a new seed. Do not rerun the old sample.
**IF `wrong` is 0 and the bound meets D5:** PASS.
**IF `wrong` is 0 and the bound does not meet D5:** repeat H1 through H5 with a new seed and a new
`--out` directory, excluding every wave-1 jurisdiction.

---

## PART 7 — Guard gaps

### G0 — The method, used by G1 through G5

A guard is runtime behaviour. **Re-scoring old `runs.jsonl` records cannot prove a guard ran**,
because those records were produced by the code before the patch. G0 therefore proves the guard
with a fresh offline regression, and leaves live confirmation to C4.

**G0 spends nothing.** No model call, no provider spend, no live run.

1. **Find the gap against a real official page.** Record the URL, the retrieval time, the exact
   quote, and the page SHA-256.

2. **Check the existing catalog before writing anything.** **(verified)**
   `backend/data/book_of_tricks.json` already documents 8 procedural traps, and
   `backend/src/parkingbreaker/tricks.py` holds `prohibited_trick_reason`, `guard_procedural_trick`
   and `hunt`. **(verified)** Three of the five gap items already have catalog entries:
   "Appeals accepted online only" (G3), "Contest needs an in-person appearance" (G4), and
   "Paying ends the protest" (G2). G1 (wet-ink, original-signature, notary, sworn-before-an-officer
   wording) and G5 (processor lockbox as destination) are not in the catalog.

   For a catalogued gap, find the page with the offline hunter instead of by hand:

   ```bash
   cd "$REPO/backend" && "$PY" tests/hunt_saved_pages.py --out "$OUT/tricks.json"
   ```

   **(verified)** The hunter reads the 128 saved pages in `build-kit/evidence/bench-pages` and the
   catalog, and writes a JSON report of sightings. It makes no network call.

   For a gap not in the catalog, add a catalog entry. **(verified)** A `Trick` has `trick_id`,
   `title`, `what_goes_wrong` and `signals`, and `guard_procedural_trick` refuses a trick whose own
   text recommends a defence, grades an outcome or picks a plea.

3. **Save the page.** The guard needs the real page bytes, hash-addressed under `$PAGES`.
   - If the gap is an existing keyed case, its pages are already saved. **(verified)** 128 pages
     are in `build-kit/evidence/bench-pages`, and every evidence SHA-256 of B01–B05, B07–B10,
     B12–B13, B16–B17 and S01–S04, S06 is present there.
   - If the gap is a new jurisdiction, build `$OUT/newcases-<NAME>.jsonl` with one placeholder row,
     using the exact row shape from H2 — `status: "uncertain"`, `uncertain_fields: ["expected"]`,
     `owner_signed_at` `null`, `expected` a valid placeholder, `evidence` holding the gap URL —
     then save the page:

   ```bash
   cd "$REPO/backend"
   "$PY" -m parkingbreaker.bench verify-keys --cases "$OUT/newcases-<NAME>.jsonl" \
     --pages-dir "$PAGES" --save-dir "$PAGES" --fetch-missing --out "$OUT/verify-<NAME>.md"
   ```

   **(verified)** `verify-keys` fetches a missing page with `HttpFetcher` and writes it into
   `--save-dir` under its SHA-256. That is an HTTP GET of a public official page. It costs no model
   tokens and does not touch the D10 budget.

   **IF `verify-keys` fails:** STOP. Report the stderr text. Do not write the page by hand.

4. **Write the offline regression.** One new test file, for example
   `backend/tests/test_guard_<NAME>.py`, with three assertions:
   - **Bad case.** The guard fires on the real saved page and the case is refused.
   - **Before-proof.** The same test, run before the guard exists, fails, and the failure shows the
     unsafe acceptance.
   - **Control.** A valid case is still accepted. A guard that refuses everything fails this.

   **(verified)** Patterns to copy, all offline:
   - `backend/tests/test_bench_cli.py` — drives `run_bench` offline with fakes.
   - `backend/src/parkingbreaker/research/fakes.py` — `FakeFetcher` serves canned responses by
     exact URL and raises `FetchError` for an unknown URL; `FakeLlmClient`; `FakeSearcher`;
     `html_response(url, html, status=200)`.
   - `backend/tests/test_bench_source_gaps.py` — how to load a key row and the saved pages:
     `parse_answer_key`, `load_saved_pages`, `audit_key_row`.
   - `backend/tests/hunt_saved_pages.py` — how pages are addressed: filename stem is the SHA-256,
     body in `*.txt`, URL index in `*.jsonl`.

   **(verified)** Use **B13** or **B16** as the control. Both are `status: certain`, both expect
   `SERVICEABLE`, and their pages are already saved in `build-kit/evidence/bench-pages`.

   **Write the test against an entry point that already exists.** Do not import the new guard
   function by name. A test that imports a symbol that does not exist yet fails with an
   `ImportError`, which proves nothing about the unsafe behaviour. The test must call the existing
   research path and assert on its outcome, so the pre-patch failure shows the case being served
   or the bad value being accepted.

   **No network, no model call.** The test must run offline. If it needs a page, it reads the saved
   bytes from `build-kit/evidence/bench-pages`; if it needs a model reply, it uses the fake seams
   above. A test that reaches a provider is not an offline regression.

5. **Run the test before the patch.** It **must FAIL**, and the failure must show the unsafe
   acceptance — the case was served, or the bad destination or missing item was accepted. Save the
   output to `$OUT/guard-<NAME>-before.txt`.

   **IF the test passes before the patch:** STOP. The test does not detect the gap, so it cannot
   prove the guard later. Rewrite it.

6. **Implement the guard outside the four frozen files.** **(verified)** Candidate homes, none of
   them frozen: `backend/src/parkingbreaker/research/veto_codes.py` (add a `VetoCode`),
   `backend/src/parkingbreaker/tricks.py`, or a new module.

7. **Run the test after the patch.** It **must PASS**. Save the output to
   `$OUT/guard-<NAME>-after.txt`.

8. **Run the control assertion.** It must PASS. The guard refuses the bad case and still accepts
   the valid one.

9. **Run the whole backend suite.** `make check` with the S1 `TMPDIR` exported. It must be green,
   which shows the guard did not break existing behaviour.

10. **Commit.** So that P1 passes again. **(verified)** A live run refuses a dirty `backend/`.

11. **Live confirmation is deferred to C4.** Do **not** start a live run for this guard. C4 re-runs
    the keyed cases and the holdout against the patched code, and that is where the guard's real
    effect on live research is observed.

**PASS for G0:** all of these hold:
- Step 5 failed and the failure showed the unsafe acceptance.
- Step 7 passed.
- Step 8 passed.
- Step 9 is green.
- `$OUT/guard-<NAME>-before.txt` and `$OUT/guard-<NAME>-after.txt` both exist.

**IF the guard must live in a frozen file:** BLOCKED (D9).

### G1 — Wet-ink, original-signature, notary, or sworn-before-an-officer wording
### G2 — `payment_forfeits_review`
### G3 — `portal_only_or_upload_limit`
### G4 — `compulsory_in_person_prerequisite`
### G5 — `processor_lockbox_as_destination`

Each of G1 through G5 is one task using G0. **PASS** for each: the G0 PASS list holds, with
`<NAME>` set to that gap.

**Rule:** G2, G3 and G4 already have catalog entries. Read the catalog entry and the saved pages
before writing new code. Add a catalog entry only for a gap that is not there.

---

## PART 8 — Dispatch, screen, outage

### X1 — Re-verify at dispatch

Before any new Lob letter, do all of this:

1. Re-fetch every URL in the approved `sources[]`.
2. Re-run extraction on the fresh bytes.
3. Build the fresh finding set.
4. Compare the fresh finding set with the approved finding set, field by field:
   - destination `lines`, `zip5`, `purpose`, `stage`
   - deadline `days`, `trigger`, `counting`
   - `required_items`
   - `required_declarations`
   - `MAIL_IN_ACCEPTED`
   - `forbidden_destinations`
   - any second destination present on the fresh page
   - any conflicting instruction present on the fresh page
5. Any difference, or any new conflicting instruction, or any failed fetch ends in
   `STOPPED_NO_CHARGE`. No Lob create.

**Rules:**
- A page hash change alone is not a failure.
- Quote presence alone is not a pass.
- This applies to every issuer. No form check exists for enrolled issuers.

**PASS:** all four of these tests pass:
- Test 1: the approved quote is still present and the address line changed → no Lob create.
- Test 2: the approved quote is still present and a second conflicting mailing address was added
  → no Lob create.
- Test 3: the approved quote is still present and a required form was added → no Lob create.
- Test 4: the page is byte-identical → Lob create is allowed.

### X2 — The approval screen

The approval screen shows the agency deadline, POSTMARK or RECEIPT, and the latest safe mail date.

**PASS:** a browser test fails when any one of the three is absent, and passes when all three are
present.

### X3 — Deadline math

Research time and approval time are counted in the deadline math. D6 margin days are added for
unmodeled local holidays.

**PASS:** two tests pass — one for research and approval time, one for margin days.

### X4 — Provider outage

**PASS:** one test passes — three consecutive 503 responses cause a retry with backoff, then a
fallback to another provider, then `STOPPED_NO_CHARGE`.

### X5 — Lob account and cancellation window (D6)

Amir creates the Lob account and states the real cancellation window. The agent does not create
the account. The agent then sets `LOB_CANCELLATION_WINDOW`.

**PASS:** Amir has answered D6, and `LOB_CANCELLATION_WINDOW` is set.

**PASS for all of Part 8:** every test above passes, and `make check` passes with the S1 `TMPDIR`
exported.

---

## PART 9 — Candidate

### C1 — Commit the work

Commit all work on one branch from the D1 line.

**PASS:** `git -C "$REPO" status -sb` shows a clean tree, and you have recorded the full
40-character HEAD.

**Rules:** R11 applies — no AI-attribution trailer. D14 applies — commits are signed only if Amir
has enabled signing.

### C2 — Backend gates

```bash
cd "$REPO" && make check
```

**PASS:** exit 0 and zero failures. `TMPDIR` from S1 must be exported (R7).

### C3 — Browser matrix

```bash
cd "$REPO"
python3 build-kit/scripts/synthetic_browser_matrix.py --preflight
python3 build-kit/scripts/synthetic_browser_matrix.py --out "$OUT/matrix-$(git rev-parse --short HEAD)"
```

**PASS:** `matrix.json` shows `"passed": true` and `checks.projects` is `4`. The output path is
new and contains no symlink.

### C4 — Rerun on this HEAD

Repeat M3, M4 and M5 into new directories: `$OUT/cand-live-a`, `$OUT/cand-live-sf`,
`$OUT/cand-score-a.md`, `$OUT/cand-score-sf.md`. R9 applies.

**Rule:** every `run` inside the repeated steps needs its own P6 budget gate immediately before it,
with its own `CAP_THIS`. Never reuse one gate result for two runs.

Then diff the holdout results against the reviewed wave-1 results. Amir re-reviews only the
SERVICEABLE results that changed (D4).

**This is where the guards from Part 7 are confirmed live.** G0 proved each guard offline, on the
saved page. C4 is the only step where the patched code meets live research. Therefore:

- For every guard completed in Part 7, name the keyed case that exercises it, if there is one.
  If there is, report that case's verdict in `$OUT/cand-score-a.md` and state whether the guard
  fired as designed.
- If a guard has **no** keyed case, say so. Do not claim live confirmation for it. A guard with no
  keyed case is proven offline only, and the honest statement is that it has no live evidence.

**PASS:** all of these hold:
1. Both candidate score reports exist.
2. Every chained block in the repeated steps exited 0, and each printed `CHECK budget PASS`.
3. The diff is written to `$OUT/cand-holdout-diff.md`.
4. Every guard from Part 7 is listed with its keyed case and its live verdict, or explicitly
   marked as having no keyed case and therefore no live evidence.

**IF a guard's keyed case now shows `wrong SERVICEABLE`:** STOP. The guard is not behaving as
designed in live research. Report the case ID and the failing checks. Go to G0 for that guard.

### C5 — Build and seal the runner

Follow `docs/operations/controlled-beta.md`.

**PASS:** the runner hash and the manifest hash are both recorded.

**IF the procedure is unclear:** BLOCKED.

---

## PART 10 — Paid one-order track

This is the path to the first paid order. Part 11 is not a prerequisite for it.

### L1 — Live authorization (D8)

**PASS:** Amir has given written live-activation authorization and a postage budget.

Until then: no live Lob key, no real mail, no hosted deploy (R5).

### L2 — The private rehearsal

Request a fresh allocation and run the private rehearsal per
`docs/operations/controlled-beta.md`.

**PASS:** all eight of these hold:
1. The eligible registered owner reaches the verified filing offer.
2. The non-owner without permission stops for that specific reason before any card hold.
3. The same order survives an interruption and is recovered.
4. Exactly one Stripe test capture at the approved amount, with its recorded capture basis.
5. Exactly one Lob test letter with the approved PDF and envelope hashes.
6. Both signed provider callbacks verify and replay safely.
7. Zero holds, zero captures and zero mail attempts for the refused control.
8. Teardown completes and `teardown-evidence.json` is promoted.

A completed teardown alone is not a pass.

**IF any of the eight fails:** STOP. Report which one and what the evidence shows.

### L3 — Open the single paid slot

**PASS:** all seven gates in `docs/ROADMAP.md` are met, the evidence is in
`docs/BETA-READINESS.md`, and `R07` is signed. Amir opens the slot.

Nothing earlier opens paid intake.

### L4 — If a filing is wrong

Pause new admissions. Report it. Go to H5's `wrong is 1 or more` branch.

---

## PART 11 — Free beta track, separate

This track is not part of the path to the first paid Saugus order.

### F0 — Resolve the policy conflict (D13)

**(verified)** `build-kit/state/free-beta-policy.json` sets
`paid_phase_preserved.starts_only_after_explicit_release_from_free_beta` to `true`.
**(verified)** The seven gates in `docs/ROADMAP.md` do not include a free beta.

**PASS:** Amir has answered D13.

Until D13 is answered: do not run F1 through F3, and do not treat Part 11 as a prerequisite for
Part 10.

### F1 — The four pending parameters (D7)

The four items in `activation_parameters_pending` in
`build-kit/state/free-beta-policy.json` are:
1. Exact first-month start and end instants and time zone
2. Canonical issuing-jurisdiction identity policy used by qualification
3. Any additional customer eligibility exclusions
4. Explicit owner-funded provider and postage budget and live activation authorization

**The agent never edits these fields.**

**PASS:** Amir has filled all four.

### F2 — The free-beta rehearsal

Request a fresh allocation and run the rehearsal per `docs/operations/controlled-beta.md`.

**PASS:** L2 conditions 1, 2, 3, 6, 7 and 8 hold, and there is no hold and no capture on any
order.

### F3 — Open the free beta

Per `build-kit/state/free-beta-policy.json`: maximum 5 appeals, distinct jurisdictions, randomized
admission, disclosure shown, customer confirms the exact packet.

**PASS:** each appeal is either mailed and tracked, or declined with no charge.

Later batches need Amir's explicit release.

---

## APPENDIX A — Verified bench CLI facts

Read from `backend/src/parkingbreaker/bench/__main__.py` and `cli.py` on `6bc43cb`.

**`run`** — all of these except `--search`, `--fake`, `--case`, `--snapshot` are required:
`--search {native,brave,codex}` (default `brave`), `--preset <PRESETS>`, `--cases <one file>`,
`--repeat <int>`, `--out <directory>`, `--cap-usd <decimal>`, `--fake`,
`--case <ID> [<ID> ...]` (repeatable), `--snapshot <file>`.

**`score`** — `--runs <runs.jsonl file>`, `--cases <one file>`, `--out <markdown file>`,
`--production-use <PRESETS...>` (default empty).

**`verify-keys`** — `--cases <file>`, `--pages-dir <dir>` (repeatable),
`--save-dir <dir>`, `--fetch-missing`, `--out <file>`. Refuses when `--out` is the same file as
`--cases`.

**`sign-key`** — `--cases <file>`, `--pages-dir <dir>` (repeatable, required),
`--case <ID>` (repeatable, required), `--owner <name>` (required),
`--status {certain,uncertain,excluded}`, `--clear-uncertain`, `--keep-uncertain <FIELD>`
(repeatable).

**Exit codes:** a `BenchError`, a `ValueError`, an `OSError`, an `InvalidOperation` or a
`SubprocessError` all print one line to stderr and exit 2. `run` on success prints
`completed=N skipped=N cap_stopped=BOOL recorded_usd=X` to stdout and exits 0. `score`,
`verify-keys` and `sign-key` print nothing on success and exit 0.

**Preset list:** `gpt-6-luna`, `minimax-m3.1`, `sonnet-5.5`, `deepseek-flash`, `deepseek-v4-pro`,
`gemini-3.8-flash`, `gemini-3.5-flash-lite`, `codex-gpt-6-luna`, `codex-gpt-5.6-luna`.
There is no `minimax-m4`.

**Search support:** `--search native` works only for `gpt-6-luna`, `sonnet-5.5` and the
`codex-*` presets. `--search codex` requires a `codex-*` preset. `brave` works for every preset.

**Live run preconditions:** `backend/` clean; a readable snapshot file; `recorded_runs` history
in the `--out` directory must be undamaged; fake and live runs never share an `--out` directory.

**Saved pages** go to `<OUTDIR>/pages/<sha256>`.

---

## APPENDIX B — Run record keys

One JSON object per line in `<OUTDIR>/runs.jsonl`.

Envelope added by `run`: `run_id`, `repeat_index`, `fake`, `search`.

From `CaseRun`: `case_id`, `preset`, `commit`, `snapshot_sha256`, `snapshot_date`, `key_version`,
`run_date`, `issuer_outcome`, `delegation_outcomes`, `production_outcome`, `research_outcome`,
`findings`, `sources`, `attempts`, `ai_calls`, `cost_cents`, `brave_requests`, `wall_seconds`,
`empty_ai_answers`, `digest_ok`, `digest_error`, `digest`, `counter_keys`, `fetches`,
`resolution`, `critical_problems`, `stage_represented`, `search_calls`.

- `fetches[]` keys: `url`, `status`, `byte_length`, `save_error`.
- `sources[]` keys: `url`, `final_url`, `sha256`, `retrieved_at`, `authority_class`, `http_status`.
- `attempts[]`: each has `phase`. A provider failure has `stage` equal to `provider_error` and an
  `error` string.
- `cost_cents` keys: `prehold`, `research`.
- `findings[]` may carry `unknown_reason`. It is not always present.
- `stage_represented` is `false` by default. Stage is not measured by research runs.

---

## APPENDIX C — The check block

Run this with `OUTDIR` set to the run directory. It prints one `CHECK <name> <PASS|FAIL>` line per
condition. It reads `runs.jsonl` directly.

```bash
cd "$REPO/backend" && OUTDIR="<run directory>" "$PY" - <<'PY'
import json, os, pathlib, subprocess
d = pathlib.Path(os.environ["OUTDIR"])
recs = [json.loads(l) for l in (d / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
head = subprocess.run(["git", "-C", os.environ["REPO"], "rev-parse", "HEAD"],
                      capture_output=True, text=True).stdout.strip()
preset = os.environ.get("PRESET", "")
search = os.environ.get("SEARCH", "")
def check(name, ok):
    print(f"CHECK {name} {'PASS' if ok else 'FAIL'}")
if not recs:
    check("has_records", False)
for r in recs:
    c = r["case_id"]
    check(f"{c}.fake_false", r.get("fake") is False)
    check(f"{c}.preset_matches", r["preset"] == preset)
    check(f"{c}.search_matches", r.get("search") == search)
    check(f"{c}.commit_is_head", r["commit"] == head)
    check(f"{c}.fetch_200", any(f.get("status") == 200 for f in r["fetches"]))
    check(f"{c}.no_empty_ai", r["empty_ai_answers"] == 0)
    check(f"{c}.no_provider_error", not any(a.get("stage") == "provider_error" for a in r["attempts"]))
    check(f"{c}.ai_cost_positive", r["cost_cents"]["prehold"] + r["cost_cents"]["research"] > 0)
    check(f"{c}.digest_ok", r["digest_ok"] is True)
PY
```

---

## APPENDIX D — What changed from v1, and why

| # | Problem in v1 | What v2 does |
| --- | --- | --- |
| 1 | `score --runs` pointed at a directory | M4 passes `<OUTDIR>/runs.jsonl`. Verified: `score_bench` reads the path as a file. |
| 2 | `score --out` and `run --cases` | M4 passes a `.md` report filename. M3 uses two runs, one key file each. Verified: `--cases` is one `Path` and is read with `read_text`. |
| 3 | Holdout left `expected` blank | H2 builds a structurally valid placeholder with `status: "uncertain"` and `uncertain_fields: ["expected"]`, then proves the file parses and every row is excluded. Verified: the loader requires every field; `runner.py` never reads `expected`; `score` excludes such rows. |
| 4 | B04 as smoke case | M2 uses B16. Verified: B04 is `uncertain` with 3 uncertain fields and expected `NOT_YET_VERIFIED`. B16 is `certain` with 0 uncertain fields and expected `SERVICEABLE`. |
| 5 | Non-zero cost treated as success | M2 requires Appendix C: a real 200 fetch, zero empty AI answers, no provider error, positive AI cost, `digest_ok`, and the commit equal to HEAD. Plus B16 must come back SERVICEABLE with a mailing address. |
| 6 | Two $25 runs, no total cap | D10 adds a total cap. S5 records spend per `--out` directory without double-counting. **P6 gates every individual `run` before it starts**, comparing `spent + this_run_cap` against the total, so the second run cannot overspend. Each run passes `--cap-usd "$CAP_THIS"`, the same value the gate approved. |
| 7 | `--production-use` used as a scoring flag | R10 forbids it without D11. M4 omits it and states that `Eligible: no` is then expected. |
| 8 | Only offers reviewed | H5a defines five categories, and `PROVIDER_FAILURE` and `FETCH_FAILURE` are never counted as safe refusals. |
| 9 | 3/n treated as a nationwide guarantee | H5c states the bound covers this sample on this commit, forbids summing across waves, presets and commits, forbids reusing a fixed sample, and reports the scorer's own bound separately from `wrong / s`. |
| 10 | Dispatch re-check compared quotes only | X1 re-runs extraction and compares the whole finding set, including a second destination and a new conflicting instruction. Four tests, one of which keeps the quote and changes the address. |
| 11 | Teardown treated as rehearsal pass | L2 lists eight conditions, including same-order recovery, one capture with basis, one letter with hashes, the non-owner stop before hold, and both callbacks. |
| 12 | Free beta on the paid path | Part 11 is a separate track. F0 makes the `free-beta-policy.json` versus `docs/ROADMAP.md` conflict a decision (D13) instead of silently choosing. |
| 13 | Guard proven by re-scoring old records | G0 is offline-only. The test must fail before the patch and show the unsafe acceptance, pass after it, and keep a valid control passing. Live confirmation moves to C4. No guard costs a live run. |
| 14 | Budget gate could be ignored | P6 writes `$OUT/budget-gate.sh`, which exits non-zero on a failed budget, and every `run` is chained with `&&`. A failed gate cannot be followed by a run. |
| 15 | A failed gate could still corrupt the ledger | The ledger update is the last link of the same `&&` chain, so a failed gate writes nothing. |
| 16 | A failed bench could look successful | The bench output is redirected with `> ... 2>&1` and printed with `cat`, never piped through `tee`, because a pipeline reports its last command's status and `tee` always returns 0. A failed run's cap is treated as consumed. |

**Additional problems found while verifying, now handled:**

- **A live `run` refuses a dirty `backend/`.** P1 checks it before every run, and M7a and G0 end
  with a commit for that reason.
- **There is no `minimax-m4` preset.** M7a names the three files that must change and the three
  constraints, including that the bench's MiniMax price table differs from the application's.
- **The dotgov snapshot is not tracked in git.** P3 requires `--snapshot` and makes the snapshot
  choice a decision (D12). The record stores `snapshot_date`, so it is checkable.
- **All 23 key rows are unsigned and 20 are `uncertain`.** P4 records this and states that
  `excluded` is expected, not a defect. M6c is the pass condition for signing.
- **`sign-key` rewrites the key file in place** and refuses incomplete evidence. M6b gives Amir
  the exact template and the refusal rules.
- **`verify-keys` already produces the review packet.** M6a uses it instead of a hand-written
  review sheet.
- **`PB_LLM_PRESET` overrides every role preset.** M1 requires it to be unset.
- **`--search native` is impossible for `deepseek-v4-pro`.** M1 fixes `SEARCH=brave` and records
  the limitation.
- **The score report has no verdict tally and no quotes.** R13 forbids tallying table rows; M5
  reads the Measures table; H4 reads `runs.jsonl` for quotes and URLs.
- **`/tmp` is a 6 GB tmpfs.** S2 rejects tmpfs and names the failure it causes.
- **The repository has `commit.gpgsign=false`.** D14 makes signing a decision.
- **The repo already has an offline trick scanner.** `backend/src/parkingbreaker/tricks.py` and
  `backend/tests/hunt_saved_pages.py` scan the 128 saved pages against
  `backend/data/book_of_tricks.json`, which already documents three of the five G1–G5 gaps. G0
  step 2 tells the agent to use it instead of hunting by hand.
- **`research/veto_codes.py` and `tricks.py` are not frozen.** G0 names them as legitimate homes
  for a new guard, so a guard does not have to touch the four frozen files to exist.

**Two things v2 deliberately does not do:** it does not choose D1, D3, D5, D11 or D13 for you, and
it does not set any threshold the repository does not already define.
