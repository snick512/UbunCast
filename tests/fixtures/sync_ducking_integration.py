import os
from pathlib import Path
import shutil
import subprocess
import tempfile


SCRIPT = Path(__file__).resolve().parents[2]/'tools/sync_ducking_from_github.sh'


def git(path, *args, check=True):
    return subprocess.run(['git', '-C', str(path), *args], check=check, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def head(path, branch='HEAD'):
    return git(path, 'rev-parse', branch).stdout.strip()


def configure(path):
    git(path, 'config', 'commit.gpgsign', 'false')
    git(path, 'config', 'core.hooksPath', '/dev/null')
    git(path, 'config', 'user.name', 'Sync fixture')
    git(path, 'config', 'user.email', 'sync-fixture@example.invalid')


def run_script(repo, script=SCRIPT, success=True):
    result = subprocess.run(['bash', str(script), str(repo)], text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
    if (result.returncode == 0) != success:
        raise AssertionError(f'Unexpected script result {result.returncode}\n{result.stdout}\n{result.stderr}')
    return result


def backups(repo):
    return git(repo, 'for-each-ref', '--format=%(refname)', 'refs/heads/backup/github-ducking-').stdout.splitlines()


with tempfile.TemporaryDirectory(prefix='ubuncast sync test ') as directory:
    root = Path(directory)
    seed, remote = root/'seed', root/'origin.git'
    seed.mkdir()
    git(seed, 'init', '-q', '-b', 'main')
    configure(seed)
    (seed/'ubuncast').mkdir()
    (seed/'ubuncast/__init__.py').write_text('# fixture\n')
    (seed/'ubuncast-relay/relay').mkdir(parents=True)
    (seed/'ubuncast-relay/relay/__init__.py').write_text('# fixture\n')
    (seed/'.gitignore').write_text('runtime/\nconfig.json\n.venv/\n')
    (seed/'README.md').write_text('base\n')
    (seed/'staged.txt').write_text('base\n')
    (seed/'run.sh').write_text('#!/bin/sh\necho fixture\n')
    git(seed, 'add', '.')
    git(seed, 'commit', '-qm', 'fixture base')
    initial = head(seed)
    subprocess.run(['git', 'clone', '-q', '--bare', str(seed), str(remote)], check=True)
    git(seed, 'remote', 'add', 'origin', str(remote))

    local = root/'dirty checkout'
    subprocess.run(['git', 'clone', '-q', str(remote), str(local)], check=True)
    configure(local)
    git(local, 'branch', 'feature/chat')
    git(local, 'branch', 'feature/ducking')
    (local/'README.md').write_text('local main commit\n')
    git(local, 'commit', '-qam', 'local main divergence')
    old_main = head(local)
    git(local, 'switch', '-q', 'feature/ducking')
    (local/'local-feature.txt').write_text('local ducking commit\n')
    git(local, 'add', 'local-feature.txt')
    git(local, 'commit', '-qm', 'local ducking divergence')
    old_feature = head(local)
    git(local, 'switch', '-q', 'feature/chat')

    (seed/'README.md').write_text('updated main\n')
    git(seed, 'commit', '-qam', 'remote main update')
    target_main = head(seed)
    git(seed, 'switch', '-qc', 'feature/ducking')
    (seed/'ducking.txt').write_text('updated ducking\n')
    git(seed, 'add', '.')
    git(seed, 'commit', '-qm', 'remote ducking update')
    target_feature = head(seed)
    git(seed, 'push', '-q', 'origin', 'main', 'feature/ducking')

    (local/'staged.txt').write_text('old stash\n')
    git(local, 'stash', 'push', '-qm', 'existing stash')
    old_stash = head(local, 'refs/stash')
    (local/'staged.txt').write_text('staged\n')
    git(local, 'add', 'staged.txt')
    (local/'staged.txt').write_text('staged\nunstaged\n')
    (local/'notes.txt').write_text('untracked notes\n')
    (local/'runtime').mkdir()
    (local/'runtime/session.dat').write_bytes(b'private runtime')
    (local/'config.json').write_text('{"keep":true}\n')
    helper = local/'tools/sync_ducking_from_github.sh'
    helper.parent.mkdir()
    shutil.copyfile(SCRIPT, helper)
    result = run_script(local, helper)
    assert head(local) == target_feature
    assert head(local, 'main') == target_main
    assert head(local, 'feature/chat') == initial
    assert git(local, 'branch', '--show-current').stdout.strip() == 'feature/ducking'
    assert (local/'ducking.txt').read_text() == 'updated ducking\n'
    assert (local/'runtime/session.dat').read_bytes() == b'private runtime'
    assert (local/'config.json').read_text() == '{"keep":true}\n'
    assert helper.is_file()
    assert not (local/'notes.txt').exists()
    assert git(local, 'diff', '--quiet', check=False).returncode == 0
    assert git(local, 'diff', '--cached', '--quiet', check=False).returncode == 0
    assert old_stash in git(local, 'stash', 'list', '--format=%H').stdout
    saved = git(local, 'for-each-ref', '--format=%(refname)', 'refs/heads/backup').stdout.splitlines()
    edits = next(ref for ref in saved if ref.endswith('/local-edits'))
    prefix = edits.removesuffix('/local-edits')
    assert head(local, prefix+'/main') == old_main
    assert head(local, prefix+'/ducking') == old_feature
    assert head(local, prefix+'/original') == initial
    assert head(remote, 'main') == target_main
    assert head(remote, 'feature/ducking') == target_feature
    assert git(local, 'rev-parse', 'feature/ducking@{upstream}').stdout.strip() == target_feature
    before_refs = git(local, 'for-each-ref', '--format=%(refname)', 'refs/heads/backup').stdout
    result = run_script(local, helper)
    assert 'already match GitHub' in result.stdout
    assert git(local, 'for-each-ref', '--format=%(refname)', 'refs/heads/backup').stdout == before_refs
    print('PASS: exact main/ducking sync, divergence backups, chat preservation, ignored data, helper survival and repeat run')

    recovery = root/'recovered edits'
    git(local, 'worktree', 'add', '-q', '-b', 'recovered-fixture', str(recovery), prefix+'/original')
    git(recovery, 'stash', 'apply', '--index', edits)
    assert git(recovery, 'show', ':staged.txt').stdout == 'staged\n'
    assert (recovery/'staged.txt').read_text() == 'staged\nunstaged\n'
    assert (recovery/'notes.txt').read_text() == 'untracked notes\n'
    print('PASS: staged, unstaged and untracked edits recover together from the named backup')

    main_worktree = root/'other main checkout'
    git(local, 'worktree', 'add', '-q', str(main_worktree), 'main')
    result = run_script(local, helper, success=False)
    assert 'checked out at' in result.stderr
    assert head(local) == target_feature
    git(local, 'worktree', 'remove', str(main_worktree))
    print('PASS: another worktree using a target branch blocks synchronization')

    # The script is initially downloaded/untracked, then later appears on GitHub.
    (seed/'tools').mkdir(exist_ok=True)
    shutil.copyfile(SCRIPT,seed/'tools/sync_ducking_from_github.sh')
    git(seed,'add','tools/sync_ducking_from_github.sh')
    git(seed,'commit','-qm','publish sync helper')
    target_feature=head(seed)
    git(seed,'push','-q','origin','feature/ducking')
    run_script(local,helper)
    assert head(local)==target_feature
    assert git(local,'ls-files','--error-unmatch','tools/sync_ducking_from_github.sh').returncode==0
    print('PASS: a published helper safely replaces its previously untracked running copy')

    clean = root/'clean checkout'
    subprocess.run(['git', 'clone', '-q', str(remote), str(clean)], check=True)
    configure(clean)
    assert git(clean, 'rev-parse', '--verify', 'refs/heads/feature/ducking', check=False).returncode != 0
    run_script(clean)
    assert head(clean) == target_feature
    assert head(clean, 'main') == target_main
    print('PASS: missing local ducking branch is created with its upstream')

    (clean/'.git/MERGE_HEAD').write_text(target_main+'\n')
    result = run_script(clean, success=False)
    assert 'existing Git operation' in result.stderr
    assert head(clean) == target_feature
    (clean/'.git/MERGE_HEAD').unlink()
    print('PASS: unfinished Git operation is refused')

    git(seed, 'switch', '-q', 'feature/ducking')
    (seed/'runtime').mkdir()
    (seed/'runtime/collision.txt').write_text('incoming tracked data\n')
    git(seed, 'add', '-f', 'runtime/collision.txt')
    git(seed, 'commit', '-qm', 'fixture ignored collision')
    collision_target = head(seed)
    git(seed, 'push', '-q', 'origin', 'feature/ducking')
    (clean/'runtime').mkdir()
    (clean/'runtime/collision.txt').write_text('local ignored data\n')
    (clean/'staged.txt').write_text('edits before collision\n')
    result = run_script(clean, success=False)
    assert (clean/'runtime/collision.txt').read_text() == 'local ignored data\n'
    assert head(clean, 'feature/ducking') == target_feature
    assert head(clean, 'main') == target_main
    assert head(clean, 'refs/stash')
    print('PASS: ignored-file collision refuses overwrite and retains the edits backup')

    git(remote, 'update-ref', '-d', 'refs/heads/feature/ducking')
    missing = root/'missing remote checkout'
    subprocess.run(['git', 'clone', '-q', str(remote), str(missing)], check=True)
    configure(missing)
    (missing/'notes.txt').write_text('keep notes\n')
    before = head(missing)
    result = run_script(missing, success=False)
    assert head(missing) == before
    assert (missing/'notes.txt').read_text() == 'keep notes\n'
    assert not git(missing, 'for-each-ref', '--format=%(refname)', 'refs/heads/backup').stdout
    assert git(missing, 'rev-parse', '--verify', 'refs/stash', check=False).returncode != 0
    print('PASS: missing GitHub feature branch aborts before stashing or moving local branches')

print('All isolated synchronization scenarios passed.')
