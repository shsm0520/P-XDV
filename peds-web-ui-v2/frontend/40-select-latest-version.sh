#!/bin/sh
set -eu

HTML_ROOT="${HTML_ROOT:-/usr/share/nginx/html}"
CONF_TEMPLATE="${CONF_TEMPLATE:-/etc/nginx/nginx.conf.template}"
CONF_OUT="${CONF_OUT:-/etc/nginx/conf.d/default.conf}"
VERSIONS_OUT="${VERSIONS_OUT:-/etc/nginx/versions.json}"

nums=""
for dir in "$HTML_ROOT"/v*; do
    [ -d "$dir" ] || continue
    base="$(basename "$dir")"
    case "$base" in
        v0|v0*) continue ;;
        v*[!0-9]*) continue ;;
        v[1-9]*)
            [ -f "$dir/index.html" ] || continue
            nums="${nums}${base#v}
"
            ;;
    esac
done

sorted_nums="$(printf '%s' "$nums" | grep -E '^[1-9][0-9]*$' | sort -n || true)"
if [ -z "$sorted_nums" ]; then
    echo "40-select-latest-version: no versioned UI directories (v1, v2, ...) with index.html found in $HTML_ROOT" >&2
    exit 1
fi

latest="v$(printf '%s\n' "$sorted_nums" | tail -n 1)"

if [ -n "${LATEST_VERSION:-}" ]; then
    case "$LATEST_VERSION" in
        v0|v0*|v*[!0-9]*)
            echo "40-select-latest-version: invalid LATEST_VERSION '$LATEST_VERSION' (expected v1, v2, ...)" >&2
            exit 1
            ;;
        v[1-9]*)
            if [ ! -f "$HTML_ROOT/$LATEST_VERSION/index.html" ]; then
                echo "40-select-latest-version: LATEST_VERSION '$LATEST_VERSION' has no index.html in $HTML_ROOT" >&2
                exit 1
            fi
            latest="$LATEST_VERSION"
            ;;
        *)
            echo "40-select-latest-version: invalid LATEST_VERSION '$LATEST_VERSION' (expected v1, v2, ...)" >&2
            exit 1
            ;;
    esac
fi

versions_json=""
for n in $sorted_nums; do
    if [ -n "$versions_json" ]; then
        versions_json="${versions_json}, \"v${n}\""
    else
        versions_json="\"v${n}\""
    fi
done

sed "s|__LATEST_VERSION__|${latest}|g" "$CONF_TEMPLATE" > "$CONF_OUT"
printf '{"latest": "%s", "versions": [%s]}\n' "$latest" "$versions_json" > "$VERSIONS_OUT"
echo "40-select-latest-version: root '/' -> ${latest} (available: [${versions_json}])" >&2
