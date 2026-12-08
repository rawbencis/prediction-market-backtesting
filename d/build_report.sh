#!/bin/bash
# Assemble reports/dublin/2026-12-08-overnight.md from parts/ (text) and tables/ (generated). Lines "@@table NAME" are replaced by tables/NAME.md.
cd "$(dirname "$0")/.." || exit 1
out=reports/dublin/2026-12-08-overnight.md; : > $out
for p in reports/dublin/parts/[0-9]*.md; do
  while IFS= read -r line; do
    if [[ "$line" == "@@table "* ]]; then cat "reports/dublin/tables/${line#@@table }.md"; else printf '%s\n' "$line"; fi
  done < "$p" >> $out
  echo >> $out
done
wc -l $out
