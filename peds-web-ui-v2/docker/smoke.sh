#!/bin/sh
set -eu
query='SELECT * FROM owned o FULL OUTER JOIN shared s ON (o.county = s.county AND o.year = s.year)'
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
run() {
  /opt/gprom/bin/gprom -backend postgres -host db -port 5432 -db aqi -user pxdv \
    -passwd "$PGPASSWORD" -treeify-algebra-graphs -sql "$1 OF ($query);" > "$tmp/$2"
  cat "$tmp/$2"
}
run IG prices
run 'IGEXPL TOP 10' patterns
awk -F'|' 'NF==30 && $2+0>0 {n++; ig+=$20; p+=$29}
  END {print "rows", n, "IG", ig, "price", p; exit !(n==5 && ig==59 && p==425)}' "$tmp/prices"
awk -F'|' 'NF>18 && $16+0>0 {n++; if ($18+0!=85) bad++}
  END {print "patterns", n; exit !(n==10 && !bad)}' "$tmp/patterns"
echo 'AQI output matches baseline. Known duplicate county diagnostic requires review.'
