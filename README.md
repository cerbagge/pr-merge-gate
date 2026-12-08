# pr-merge-gate

Claude Code 플러그인. Claude 가 만든 PR 을 **Sonnet 검증을 거친 커밋만 머지**하게 하는 게이트입니다.

A Claude Code plugin: a PR is merged only after two Sonnet reviewers (problem-finding and security) have covered its HEAD commit, with ambiguous findings judged by Opus.

## 동작

1. **사전 판단** — 기능 완료, 푸시 완료, 내 PR, 보류 지시 없음을 Claude 가 확인합니다.
2. **Sonnet 검증** — 에이전트 2개를 동시에 띄웁니다.
   - 문제 찾기: 어떻게든 문제를 찾고, 없으면 개선점·최적화를 봅니다.
   - 보안: 어떻게든 보안 위험을 찾고, 없으면 방어 보강을 봅니다.
3. **지적 처리** — 확실한 문제는 고칩니다. 애매한 지적은 Opus 가 코드를 읽어 판정합니다. 개선점·최적화는 머지를 막지 않습니다.
4. **재검증** — 새 커밋을 올리면 검증을 다시 합니다. 3번 돌려도 문제가 계속 나오면 멈추고 사용자에게 묻습니다.
5. **기록 → 머지** — 검증 결과를 PR 댓글로 남기고, 스크립트가 조건을 확인해 `--match-head-commit` 으로 머지합니다.

스크립트(`scripts/merge-gate`)가 확인하는 것:

- PR 이 열려 있고 draft 가 아님
- 지금 HEAD 에 대한 검증 기록 댓글이 있음 (기록 뒤에 새 커밋이 오면 무효)
- 미해결 리뷰 스레드 0, 충돌 없음, 실패한 체크 없음

## 설치

```
/plugin marketplace add cerbagge/pr-merge-gate
/plugin install pr-merge-gate@pr-merge-gate-local
```

필요한 것: [GitHub CLI](https://cli.github.com/)(`gh`, 로그인된 상태), Python 3.

## 사용

PR 을 다 만들었을 때 Claude 에게 "검증하고 머지해 줘" 라고 하면 스킬이 실행됩니다. 스크립트만 따로 쓸 수도 있습니다.

```bash
# 상태만 보기 (머지 안 함)
python3 skills/pr-merge-gate/scripts/merge-gate 123 --repo owner/name --dry-run

# 검증 결과 기록 (본문은 stdin, 검증한 커밋이 HEAD 가 아니면 거부)
python3 skills/pr-merge-gate/scripts/merge-gate 123 --repo owner/name --record-review abc1234 < review.md

# 판정 후 머지
python3 skills/pr-merge-gate/scripts/merge-gate 123 --repo owner/name
```

리뷰어 프롬프트는 `skills/pr-merge-gate/prompts/` 에 있습니다. 팀 기준에 맞게 고쳐 쓰세요.

## 테스트

```bash
python3 tests/run_tests.py
```

가짜 `gh`(`tests/bin/gh`)로 돌기 때문에 실제 PR 을 건드리지 않습니다.

## 알아 둘 점

- 검증 기록은 PR 댓글의 마커입니다. 같은 형식의 댓글을 달 수 있는 사람은 게이트를 통과시킬 수 있으므로, 브랜치 보호를 대신하지 않습니다.
- 리뷰어는 빈손으로 끝내지 않도록 되어 있어 차수마다 지적이 나옵니다. 한 차수에 Sonnet 에이전트 2개(애매한 지적이 있으면 Opus 1개)의 토큰이 듭니다.
- 저장소 설정 변경, `--admin` 머지, force-push 는 하지 않습니다.

## 라이선스

MIT
