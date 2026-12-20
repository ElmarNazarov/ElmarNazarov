#!/usr/bin/env bash
# Коммитит картинки и данные от имени бота: такие коммиты не попадают в календарь вкладов и не накручивают стрик.
set -euo pipefail
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add assets data
if git diff --cached --quiet; then echo "No changes"; exit 0; fi
git commit -q -m "$1"
for _ in 1 2 3 4 5; do
  if git push -q origin HEAD:main; then exit 0; fi
  git pull -q --rebase origin main # main ушёл вперёд: ставим свой коммит сверху
done
exit 1
