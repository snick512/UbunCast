#!/usr/bin/env bash
# Radio Ready Production: live-preset voice cleanup plus two-pass file mastering.
# Copyright (c) 2026 Tyeme Clifford. MIT licensed; see LICENSE.txt.
set -euo pipefail
if [[ $# -lt 1 || $# -gt 2 ]]; then
    printf 'Usage: %s <input file> [new output file]\n' "$0" >&2
    exit 2
fi
task_input="$(realpath -- "$1")"
task_output=()
if [[ $# -eq 2 ]]; then
    task_output=(--master-output "$(realpath -m -- "$2")")
fi
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
exec ./run.sh --master-file "$task_input" "${task_output[@]}" --apply-voice-chain
