#!/bin/sh
# prints per-file line coverage and uncovered lines for files under 100%
npx vitest run --coverage --coverage.reporter=text "$@" 2>&1 | grep -E "^\s+\S+\.(ts|tsx)\s+\||^All files|Tests |FAIL" | awk -F'|' 'NF<3{print;next} $5+0<100 || /All files/ {printf "%-24s %6s  %s\n",$1,$5,$6}'
