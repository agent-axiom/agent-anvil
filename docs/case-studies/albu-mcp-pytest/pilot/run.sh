#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p evidence
printf 'revision\trunner\texpected\tactual\n' > evidence/matrix.tsv
failed=0
for rev in before fixed "$@"; do
  if [[ "$rev" == current ]]; then
    export ALBU_SRC="$(realpath ../albu/src)"
    export ALBU_PYTHON="$(realpath ../albu)/.venv/bin/python"
  else
    export ALBU_SRC="$(realpath ../"$rev"/src)"
    unset ALBU_PYTHON
  fi
  expected=0
  [[ "$rev" != before ]] || expected=1
  for runner in pytest anvil; do
    if [[ "$runner" == pytest ]]; then
      cmd=(../fixed/.venv/bin/python -m pytest -q test_feedback.py)
    else
      cmd=(../anvil/.venv/bin/anvil run feedback.yaml --offline --agent-mode offline --runs-dir "evidence/runs-$rev")
    fi
    actual=0
    "${cmd[@]}" > "evidence/$rev-$runner.log" 2>&1 || actual=$?
    printf '%s\t%s\t%s\t%s\n' "$rev" "$runner" "$expected" "$actual" | tee -a evidence/matrix.tsv
    [[ "$actual" == "$expected" ]] || failed=1
  done
done
exit "$failed"
