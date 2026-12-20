#!/usr/bin/env bash
# Rebuild everything from scratch: synthetic data -> cleaning -> SQL -> Excel -> report -> dashboard screenshot.
# Requires python3 (stdlib + openpyxl) and Google Chrome (headless) on macOS.
set -euo pipefail
cd "$(dirname "$0")"
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"

echo "== clean previous outputs"
rm -rf build data/raw data/clean data/cleaning_log.md data/cleaning_log.csv sql/results docs/data.js \
       excel/*.xlsx report/findings_and_recommendations.* images/dashboard.png
mkdir -p build data/raw data/clean sql/results excel report images

echo "== 1/5 generate synthetic raw data";  python3 scripts/01_generate_data.py
echo "== 2/5 clean";                         python3 scripts/02_clean_data.py
echo "== 3/5 SQL analysis + dashboard data"; python3 scripts/03_run_analysis.py
echo "== 4/5 Excel workbook";                python3 scripts/04_build_excel.py
echo "== 5/5 report + README sections";      python3 scripts/05_build_report.py

echo "== dashboard: JS error check + screenshot"
PAGE="file://$PWD/docs/index.html"
DOM=$("$CHROME" --headless=new --disable-gpu --hide-scrollbars --window-size=1280,1600 --enable-logging=stderr --v=0 \
      --dump-dom "$PAGE" 2>build/chrome_console.log)
if grep -E "Uncaught|CONSOLE.*Error" build/chrome_console.log; then echo "JavaScript errors found"; exit 1; fi
HEIGHT=$(echo "$DOM" | grep -o 'data-page-height="[0-9]*"' | grep -o '[0-9]*' || echo 2600)
"$CHROME" --headless=new --disable-gpu --hide-scrollbars --window-size=1280,"$HEIGHT" \
  --screenshot="$PWD/images/dashboard.png" "$PAGE" 2>/dev/null
echo "screenshot: images/dashboard.png (1280x$HEIGHT)"

echo "== file sizes over 5 MB (should be none):"
find . -type f -size +5M -not -path "./build/*" -print
echo "done"
