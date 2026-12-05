#!/usr/bin/env bash
set -euo pipefail
task_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
task_action="${1:-install}"
if (( $# > 0 )); then shift; fi
export PYTHONIOENCODING=utf-8
if [[ "$task_action" == prepare ]]; then
 exec python3 "$task_dir/prepare.py" "$@"
fi
exec python3 "$task_dir/setup.py" "$task_action" "$@"
