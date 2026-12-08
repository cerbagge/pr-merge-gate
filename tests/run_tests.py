"""merge-gate 시나리오 테스트 — 가짜 gh(tests/bin/gh)로 실제 PR 을 건드리지 않는다. 실행: python3 tests/run_tests.py"""
import json, os, subprocess, sys, tempfile
S = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="merge-gate-test-")
GATE = os.path.join(S, "..", "skills", "pr-merge-gate", "scripts", "merge-gate")
HEAD = "a" * 40
OLD = "b" * 40
def record(sha=HEAD):
    return {"author": {"login": "me"}, "createdAt": "2026-10-01T00:05:00Z",
            "body": f"검증 결과: 문제 없음\n\n<!-- merge-gate:sonnet-review={sha} -->"}
def base(reviewed=True):
    return {"fetches": 0, "pr": {
        "url": "https://x/pull/1", "state": "OPEN", "isDraft": False, "mergeable": "MERGEABLE",
        "mergeStateStatus": "CLEAN", "headRefOid": HEAD,
        "commits": {"nodes": [{"commit": {"oid": HEAD, "statusCheckRollup": None}}]},
        "comments": {"nodes": [record()] if reviewed else []},
        "reviewThreads": {"nodes": []}}}
def run(name, st, args, expect_exit, expect_log, stdin=None, expect_out=None):
    sp, lp = f"{TMP}/{name}.json", f"{TMP}/{name}.log"
    json.dump(st, open(sp, "w")); open(lp, "w").close()
    env = dict(os.environ, PATH=f"{S}/bin:" + os.environ["PATH"], FAKE_STATE=sp, FAKE_LOG=lp)
    p = subprocess.run([GATE, "1", *args], env=env, capture_output=True, text=True, timeout=60, input=stdin)
    log = open(lp).read()
    ok = p.returncode == expect_exit and all(log.count(k) == n for k, n in expect_log.items()) \
        and (expect_out is None or expect_out in p.stdout)
    print(("PASS" if ok else "FAIL"), name, "exit", p.returncode, {k: log.count(k) for k in expect_log})
    if not ok:
        print(p.stdout, p.stderr, log)
    return ok, json.load(open(sp))
fast = ["--poll", "0", "--wait", "3"]
res = []
def t(*a, **k):
    ok, st = run(*a, **k); res.append(ok); return st
# 1) HEAD 검증 기록 있음 → HEAD 고정 머지
t("reviewed_merge", base(), fast, 0, {"pr merge": 1, "--match-head-commit": 1})
# 2) 검증 기록 없음 → 머지 안 함, 댓글도 안 닮
t("no_review_blocked", base(False), fast, 1, {"pr merge": 0, "pr comment": 0}, expect_out="RESULT: needs-review")
# 3) 검증 기록이 옛 커밋 것 → 무효 (새 커밋을 푸시하면 다시 검증)
s = base(False); s["pr"]["comments"]["nodes"] = [record(OLD)]
t("old_review_not_enough", s, fast, 1, {"pr merge": 0}, expect_out="RESULT: needs-review")
# 4) Codex 👍·댓글만으로는 통과하지 못함 (이제 Sonnet 검증 기록만 인정)
s = base(False); s["pr"]["comments"]["nodes"] = [{"author": {"login": "chatgpt-codex-connector"}, "createdAt": "2026-10-01T00:05:00Z", "body": "<!-- codex-pull-request-review-summary -->\n| 📝 **Code Review** | ✅ **Completed** | `aaaaaaa` |"}]
t("codex_only_not_enough", s, fast, 1, {"pr merge": 0}, expect_out="RESULT: needs-review")
# 5) 검증됐지만 미해결 스레드 → 막힘
s = base(); s["pr"]["reviewThreads"]["nodes"] = [{"isResolved": False, "path": "a.py"}]
t("unresolved_blocked", s, fast, 1, {"pr merge": 0}, expect_out="RESULT: blocked")
# 6) 스레드 해결 → 머지
s["pr"]["reviewThreads"]["nodes"] = [{"isResolved": True, "path": "a.py"}]
t("resolved_merge", s, fast, 0, {"pr merge": 1})
# 7) 충돌 → 막힘
s = base(); s["pr"]["mergeable"] = "CONFLICTING"; s["pr"]["mergeStateStatus"] = "DIRTY"
t("conflict_blocked", s, fast, 1, {"pr merge": 0})
# 8) draft → 막힘
s = base(); s["pr"]["isDraft"] = True
t("draft_blocked", s, fast, 1, {"pr merge": 0})
# 9) 체크 실패 → 막힘
s = base(); s["pr"]["commits"]["nodes"][0]["commit"]["statusCheckRollup"] = {"state": "FAILURE"}
t("checks_failed_blocked", s, fast, 1, {"pr merge": 0})
# 10) 체크 진행 중 → 기다렸다가 통과하면 머지
s = base(); s["pr"]["commits"]["nodes"][0]["commit"]["statusCheckRollup"] = {"state": "PENDING"}; s["checks_pass_fetch"] = 3
t("checks_pending_then_merge", s, ["--poll", "1", "--wait", "20"], 0, {"pr merge": 1})
# 11) 체크가 끝나지 않음 → 시간 초과, 머지 안 함
s = base(); s["pr"]["commits"]["nodes"][0]["commit"]["statusCheckRollup"] = {"state": "PENDING"}
t("checks_pending_timeout", s, ["--poll", "1", "--wait", "2"], 2, {"pr merge": 0})
# 12) dry-run 은 쓰기 없음
t("dry_run_no_write", base(), ["--dry-run"], 0, {"pr comment": 0, "pr merge": 0})
# 13) dry-run + 검증 기록 없음 → needs-review
t("dry_run_no_review", base(False), ["--dry-run"], 1, {"pr comment": 0, "pr merge": 0}, expect_out="RESULT: needs-review")
# 14) 이미 머지됨
s = base(); s["pr"]["state"] = "MERGED"
t("already_merged", s, fast, 0, {"pr merge": 0}, expect_out="RESULT: already-merged")
# 15) --record-review: HEAD 를 검증했으면 마커와 함께 댓글 1개, 머지는 안 함
st = t("record_head", base(False), ["--record-review", "aaaaaaa"], 0, {"pr comment": 1, "pr merge": 0}, stdin="문제 없음")
ok = st["pr"]["comments"]["nodes"][-1]["body"] == f"문제 없음\n\n<!-- merge-gate:sonnet-review={HEAD} -->"
print("PASS" if ok else "FAIL", "record_head_body"); res.append(ok)
# 16) 기록한 뒤 게이트를 돌리면 머지 (기록 → 판정이 이어짐)
st["fetches"] = 0
t("record_then_merge", st, fast, 0, {"pr merge": 1})
# 17) --record-review: 검증한 커밋이 지금 HEAD 가 아님 → 거부, 댓글 없음
t("record_stale_sha_refused", base(False), ["--record-review", "bbbbbbb"], 3, {"pr comment": 0}, stdin="문제 없음")
# 18) --record-review: 너무 짧은 커밋 → 거부
t("record_short_sha_refused", base(False), ["--record-review", "aaa"], 3, {"pr comment": 0}, stdin="문제 없음")
# 19) --record-review: 본문이 비어 있음 → 거부
t("record_empty_body_refused", base(False), ["--record-review", "aaaaaaa"], 3, {"pr comment": 0}, stdin="  \n")
print(f"{sum(res)}/{len(res)} passed")
sys.exit(0 if all(res) else 1)
