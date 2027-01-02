#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
task_mysql=false
task_desktop=false
task_captions=false
for task_option in "$@"; do
    case "$task_option" in
        --mysql) task_mysql=true ;;
        --desktop) task_desktop=true ;;
        --captions) task_captions=true ;;
        *) printf 'Unknown option: %s\nUsage: ./install.sh [--mysql] [--desktop] [--captions]\n' "$task_option" >&2; exit 2 ;;
    esac
done
if ! command -v python3 >/dev/null || ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then
    printf '%s\n' 'Install Python 3.11+, python3-venv and FFmpeg first. See README.md.' >&2
    exit 1
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else "Python 3.11 or newer is required.")'
if [[ ! -x .venv/bin/python ]]; then
    python3 -m venv .venv
fi
.venv/bin/python -m pip install --upgrade --no-deps --only-binary=:all: --require-hashes -r requirements-bootstrap.txt
task_package='.'
if "$task_mysql"; then task_package='.[mysql]'; fi
if "$task_captions"; then
    if "$task_mysql"; then task_package='.[mysql,captions]'; else task_package='.[captions]'; fi
fi
.venv/bin/python -m pip install -e "$task_package"
if "$task_desktop"; then
    .venv/bin/python - <<'PY'
import os
from pathlib import Path
import shutil
root = Path.cwd()
data = Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local' / 'share'))
applications = data / 'applications'
icons = data / 'icons' / 'hicolor' / 'scalable' / 'apps'
applications.mkdir(parents=True, exist_ok=True)
icons.mkdir(parents=True, exist_ok=True)
shutil.copyfile(root / 'ubuncast' / 'assets' / 'ubuncast.svg', icons / 'ubuncast.svg')
executable = str(root / '.venv' / 'bin' / 'ubuncast').replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%')
text = (root / 'packaging' / 'ubuncast.desktop').read_text()
text = text.replace('Exec=ubuncast', 'Exec="' + executable + '"')
(applications / 'ubuncast.desktop').write_text(text)
PY
fi
printf '%s\n' 'UbunCast is installed. Launch with ./run.sh'
