#!/bin/bash
# Status tick: shadow summaries into the report, rebuild, commit, push. Prints a few lines.
cd "$(dirname "$0")/.." || exit 1
now=$(date -u +'%Y-%m-%d %H:%M')
{
  echo "Shadow status at $now UTC (from the last heartbeat of each; the counters of dt1 and dv1 restarted at 05:13 UTC; \`shadow/summary.py\` counts from the logs):"
  echo
  echo "| shadow | running | decisions | signals | fills at +1 s | settled | errors or stale | market sockets opened | MB/hour | free GiB |"
  echo "|---|---|---|---|---|---|---|---|---|---|"
  for r in dt1 dv1 w3; do
    hb=$(grep -h '"ev": "hb"' ~/shadows/$r-SUB-BAR/*.jsonl 2>/dev/null | tail -1)
    run=$(pgrep -f "shadows/$r-SUB-BA[R]" >/dev/null && echo yes || echo NO)
    echo "$hb" | ~/shadow-venv/bin/python -c "
import sys, json
r, run = sys.argv[1], sys.argv[2]
try: h = json.loads(sys.stdin.read())
except Exception: h = {}
print(f\"| \`{r}-SUB-BAR\` | {run} | {h.get('decisions','-')} | {h.get('signals','-')} | {h.get('fills','-')} | {h.get('settled','-')} | {h.get('errors', h.get('stale','-'))} | {h.get('pm_connects','-')} | {h.get('mb_per_hour','-')} | {h.get('free_gb','-')} |\")" $r $run
  done
} > reports/dublin/tables/e_status.md
sed -i -E "s/last update [0-9-]+ [0-9:]+ UTC\)/last update $now UTC)/" reports/dublin/parts/00_head.md
d/build_report.sh >/dev/null
git add -A reports d scout docs frozen shadow tests deploy briefs 2>/dev/null
git diff --cached | grep -n -i -E 'secret|private|apikey|0x[0-9a-f]{64}' | head -3
git commit -q -m "Status tick $now UTC" && git push -q git@github.com:rawbencis/prediction-market-backtesting.git research/overnight-1208 2>&1 | tail -1
tail -3 reports/dublin/tables/e_status.md | cut -c1-110; uptime | sed 's/.*load/load/'; df -h ~ | tail -1 | awk '{print $4" free"}'
