#!/usr/bin/env bash
# Download GitHub's main and ducking branches, then select the updated ducking branch.
# Run from a regular terminal. This script never pushes or reinstalls packages.
set -Eeuo pipefail
umask 077

duck_sync_repository=''
duck_sync_backup=''
duck_sync_saved_edits=''
duck_sync_stamp=''

duck_sync_git() { git -C "$duck_sync_repository" "$@"; }
duck_sync_die() { printf 'Error: %s\n' "$*" >&2; exit 1; }
duck_sync_usage() {
    cat <<'USAGE'
Usage: bash sync_ducking_from_github.sh [repository-directory]

Fetch origin/main and origin/feature/ducking, save local branch tips and edits,
make both local branches match GitHub, then check out feature/ducking.

Staged, unstaged and untracked edits are backed up, not reapplied. Ignored files
such as .venv, recordings and runtime databases stay in place. Other branches,
including feature/chat, are preserved. Nothing is pushed to GitHub.

Close UbunCast before running. Use a regular terminal without sudo; a restricted
Codex session with read-only .git cannot run this synchronization. This script
does not change permissions or remove Git locks. Resolve unfinished Git work
and branches checked out in other worktrees first.

The default repository is this script's parent project, or the current directory
when run from a downloaded copy. Pass the checkout path to select it explicitly.
Use --help to print this message.
USAGE
}

duck_sync_exit() {
    local duck_sync_status=$?
    trap - EXIT
    if (( duck_sync_status != 0 )) && [[ -n "$duck_sync_backup" ]]; then
        printf '\nPrevious HEAD saved at: %s/original\n' "$duck_sync_backup" >&2
        if [[ -n "$duck_sync_saved_edits" ]]; then
            printf 'Local edits remain saved at: %s\n' "$duck_sync_saved_edits" >&2
            printf 'Recover them on their original base:\n' >&2
            printf '  git -C %q switch -c %q %q\n' "$duck_sync_repository" \
                "recovered/ducking-$duck_sync_stamp" "$duck_sync_backup/original" >&2
            printf '  git -C %q stash apply --index %q\n' \
                "$duck_sync_repository" "$duck_sync_saved_edits" >&2
        fi
        printf 'No backup was dropped. Review the Git error before retrying.\n' >&2
    fi
    exit "$duck_sync_status"
}
trap duck_sync_exit EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

duck_sync_run() {
    if [[ ${1:-} == --help || ${1:-} == -h ]]; then duck_sync_usage; return 0; fi
    (( $# <= 1 )) || duck_sync_die "Usage: $0 [repository-directory]"
    [[ -z ${GIT_DIR:-} && -z ${GIT_WORK_TREE:-} && -z ${GIT_INDEX_FILE:-} &&
       -z ${GIT_COMMON_DIR:-} && -z ${GIT_OBJECT_DIRECTORY:-} &&
       -z ${GIT_ALTERNATE_OBJECT_DIRECTORIES:-} && -z ${GIT_NAMESPACE:-} ]] \
        || duck_sync_die 'Unset Git directory, index, namespace and object-store environment overrides first.'

    local duck_sync_script_dir duck_sync_script_path duck_sync_helper_relative
    local duck_sync_original_branch duck_sync_original_head duck_sync_old_main duck_sync_old_feature
    local duck_sync_target_main duck_sync_target_feature duck_sync_operation duck_sync_owner
    local duck_sync_branch duck_sync_directory duck_sync_probe duck_sync_prefix
    local duck_sync_previous_stash duck_sync_stash_oid
    local -a duck_sync_exclusions=()

    duck_sync_script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
    duck_sync_script_path="$duck_sync_script_dir/$(basename -- "${BASH_SOURCE[0]}")"
    if (( $# )); then
        duck_sync_repository=$1
    elif [[ -f "$duck_sync_script_dir/../ubuncast/__init__.py" ]]; then
        duck_sync_repository="$duck_sync_script_dir/.."
    else
        duck_sync_repository=$PWD
    fi
    duck_sync_repository=$(git -C "$duck_sync_repository" rev-parse --show-toplevel) \
        || duck_sync_die 'Choose an existing UbunCast working checkout.'
    duck_sync_repository=$(cd -- "$duck_sync_repository" && pwd -P)
    [[ -f "$duck_sync_repository/ubuncast/__init__.py" && -d "$duck_sync_repository/ubuncast-relay/relay" ]] \
        || duck_sync_die 'The selected directory is not the expected UbunCast project.'
    [[ -z $(duck_sync_git ls-files --unmerged) ]] || duck_sync_die 'Resolve existing index conflicts first.'
    for duck_sync_operation in MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD rebase-merge rebase-apply BISECT_LOG sequencer; do
        [[ ! -e $(duck_sync_git rev-parse --path-format=absolute --git-path "$duck_sync_operation") ]] \
            || duck_sync_die "Finish the existing Git operation first ($duck_sync_operation)."
    done
    duck_sync_git remote get-url origin >/dev/null || duck_sync_die 'Configure the GitHub origin remote first.'
    duck_sync_original_branch=$(duck_sync_git symbolic-ref --quiet --short HEAD || true)
    duck_sync_original_head=$(duck_sync_git rev-parse --verify HEAD)
    duck_sync_old_main=$(duck_sync_git rev-parse --verify refs/heads/main 2>/dev/null || true)
    duck_sync_old_feature=$(duck_sync_git rev-parse --verify refs/heads/feature/ducking 2>/dev/null || true)

    # Moving a branch that another worktree is using would leave its files stale.
    for duck_sync_branch in main feature/ducking; do
        duck_sync_owner=$(duck_sync_git for-each-ref --format='%(worktreepath)' "refs/heads/$duck_sync_branch")
        [[ -z "$duck_sync_owner" || "$duck_sync_owner" == "$duck_sync_repository" ]] \
            || duck_sync_die "$duck_sync_branch is checked out at $duck_sync_owner. Switch that worktree away first."
    done

    # Do not stash away a downloaded, untracked copy of the running helper.
    if [[ "$duck_sync_script_path" == "$duck_sync_repository/"* ]]; then
        duck_sync_helper_relative=${duck_sync_script_path#"$duck_sync_repository/"}
        if ! duck_sync_git ls-files --error-unmatch -- "$duck_sync_helper_relative" >/dev/null 2>&1; then
            duck_sync_exclusions+=(":(top,literal,exclude)$duck_sync_helper_relative")
        fi
    fi
    for duck_sync_directory in \
        "$(duck_sync_git rev-parse --absolute-git-dir)" \
        "$(duck_sync_git rev-parse --path-format=absolute --git-common-dir)"; do
        duck_sync_probe=$(mktemp "$duck_sync_directory/ducking-sync-write-check.XXXXXXXX" 2>/dev/null) \
            || duck_sync_die 'Git metadata is read-only here. Run this script in your regular terminal without sudo.'
        rm -f -- "$duck_sync_probe"
    done

    printf 'Fetching GitHub main and feature/ducking into %s ...\n' "$duck_sync_repository"
    duck_sync_git fetch --atomic --no-tags --no-recurse-submodules --no-auto-maintenance origin \
        '+refs/heads/main:refs/remotes/origin/main' \
        '+refs/heads/feature/ducking:refs/remotes/origin/feature/ducking'
    duck_sync_target_main=$(duck_sync_git rev-parse --verify 'refs/remotes/origin/main^{commit}')
    duck_sync_target_feature=$(duck_sync_git rev-parse --verify 'refs/remotes/origin/feature/ducking^{commit}')
    # Once GitHub tracks this helper, save the old untracked copy with the
    # other edits so checkout can install the new tracked version. This final
    # function call has already been parsed by Bash; its old file can be stashed.
    if (( ${#duck_sync_exclusions[@]} )) && duck_sync_git cat-file -e \
        "$duck_sync_target_feature:$duck_sync_helper_relative" 2>/dev/null; then
        duck_sync_exclusions=()
    fi
    [[ $(duck_sync_git rev-parse HEAD) == "$duck_sync_original_head" &&
       $(duck_sync_git symbolic-ref --quiet --short HEAD || true) == "$duck_sync_original_branch" &&
       $(duck_sync_git rev-parse --verify refs/heads/main 2>/dev/null || true) == "$duck_sync_old_main" &&
       $(duck_sync_git rev-parse --verify refs/heads/feature/ducking 2>/dev/null || true) == "$duck_sync_old_feature" ]] \
        || duck_sync_die 'The checkout changed during fetch. Stop other Git activity and rerun.'

    if [[ "$duck_sync_original_branch" == feature/ducking &&
          "$duck_sync_old_main" == "$duck_sync_target_main" &&
          "$duck_sync_old_feature" == "$duck_sync_target_feature" &&
          -z $(duck_sync_git status --porcelain=v1 --untracked-files=all -- . "${duck_sync_exclusions[@]}") ]]; then
        duck_sync_git branch --set-upstream-to=origin/main main
        duck_sync_git branch --set-upstream-to=origin/feature/ducking feature/ducking
        printf 'Both branches already match GitHub; feature/ducking is checked out.\n'
        return 0
    fi

    duck_sync_stamp=$(date -u +%Y%m%dT%H%M%SZ)-$$
    duck_sync_prefix="backup/github-ducking-$duck_sync_stamp"
    duck_sync_git branch "$duck_sync_prefix/original" "$duck_sync_original_head"
    duck_sync_backup=$duck_sync_prefix
    if [[ -n "$duck_sync_old_main" ]]; then duck_sync_git branch "$duck_sync_backup/main" "$duck_sync_old_main"; fi
    if [[ -n "$duck_sync_old_feature" ]]; then duck_sync_git branch "$duck_sync_backup/ducking" "$duck_sync_old_feature"; fi
    if [[ -n $(duck_sync_git status --porcelain=v1 --untracked-files=all -- . "${duck_sync_exclusions[@]}") ]]; then
        duck_sync_previous_stash=$(duck_sync_git rev-parse --verify refs/stash 2>/dev/null || true)
        duck_sync_git stash push --include-untracked --message "Before syncing GitHub ducking $duck_sync_stamp" \
            -- . "${duck_sync_exclusions[@]}"
        duck_sync_stash_oid=$(duck_sync_git rev-parse --verify refs/stash)
        [[ "$duck_sync_stash_oid" != "$duck_sync_previous_stash" ]] \
            || duck_sync_die 'Local edits could not be saved; branch tips were not changed.'
        duck_sync_saved_edits=$duck_sync_stash_oid
        duck_sync_git branch "$duck_sync_backup/local-edits" "$duck_sync_stash_oid"
        duck_sync_saved_edits="refs/heads/$duck_sync_backup/local-edits"
    fi
    [[ -z $(duck_sync_git status --porcelain=v1 --untracked-files=all -- . "${duck_sync_exclusions[@]}") ]] \
        || duck_sync_die 'Working files changed while saving edits; branch tips were not changed.'
    [[ $(duck_sync_git rev-parse HEAD) == "$duck_sync_original_head" &&
       $(duck_sync_git symbolic-ref --quiet --short HEAD || true) == "$duck_sync_original_branch" ]] \
        || duck_sync_die 'The active checkout changed while saving edits. Stop other Git activity and rerun.'

    # Refuse ignored-file collisions rather than overwriting profiles or data.
    duck_sync_git switch --no-guess --no-overwrite-ignore --detach "$duck_sync_target_feature"
    for duck_sync_branch in main feature/ducking; do
        duck_sync_owner=$(duck_sync_git for-each-ref --format='%(worktreepath)' "refs/heads/$duck_sync_branch")
        [[ -z "$duck_sync_owner" ]] \
            || duck_sync_die "$duck_sync_branch was checked out concurrently at $duck_sync_owner."
    done
    # Update both local tips atomically and only if they still have the old SHAs.
    {
        printf 'start\n'
        if [[ -n "$duck_sync_old_main" ]]; then
            printf 'update refs/heads/main %s %s\n' "$duck_sync_target_main" "$duck_sync_old_main"
        else
            printf 'create refs/heads/main %s\n' "$duck_sync_target_main"
        fi
        if [[ -n "$duck_sync_old_feature" ]]; then
            printf 'update refs/heads/feature/ducking %s %s\n' "$duck_sync_target_feature" "$duck_sync_old_feature"
        else
            printf 'create refs/heads/feature/ducking %s\n' "$duck_sync_target_feature"
        fi
        printf 'prepare\ncommit\n'
    } | duck_sync_git update-ref --stdin
    duck_sync_git switch --no-guess --no-overwrite-ignore feature/ducking
    duck_sync_git branch --set-upstream-to=origin/main main
    duck_sync_git branch --set-upstream-to=origin/feature/ducking feature/ducking
    [[ $(duck_sync_git rev-parse HEAD) == "$duck_sync_target_feature" &&
       $(duck_sync_git branch --show-current) == feature/ducking &&
       $(duck_sync_git rev-parse refs/heads/main) == "$duck_sync_target_main" ]] \
        || duck_sync_die 'The local branches do not match the fetched GitHub commits.'
    duck_sync_git diff --quiet && duck_sync_git diff --cached --quiet \
        || duck_sync_die 'Tracked files changed during synchronization. Review those edits.'

    printf '\nLocal main and feature/ducking now match GitHub.\n'
    printf 'Active branch: feature/ducking\n'
    printf 'Previous branch tips: %s\n' "$duck_sync_backup"
    if [[ -n "$duck_sync_saved_edits" ]]; then
        printf 'Local edits saved at %s; they were not reapplied.\n' "$duck_sync_saved_edits"
        printf 'To recover them on their original base:\n'
        printf '  git -C %q switch -c %q %q\n' "$duck_sync_repository" \
            "recovered/ducking-$duck_sync_stamp" "$duck_sync_backup/original"
        printf '  git -C %q stash apply --index %q\n' "$duck_sync_repository" "$duck_sync_saved_edits"
    fi
    duck_sync_git log -1 --format='%h %s'
    printf '\nLaunch the updated app:\n  bash %q\n' "$duck_sync_repository/run.sh"
}
duck_sync_run "$@"
