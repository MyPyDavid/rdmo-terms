"""Declared creator credits and first-parent catalog history."""

import hashlib
import json
import os
import re
import subprocess
from collections import defaultdict
from copy import copy
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .source import CREATOR, fingerprint, parse_source, source_tree

SIDECAR = 'terms-attribution.json'
COMMIT_SHA = re.compile(r'(?:[0-9a-f]{40}|[0-9a-f]{64})')
CO_AUTHOR = re.compile(r'(.+?)\s*<[^<>\s]+@[^<>\s]+>')


def public_name(value):
    """Accept names without contact details or control characters."""
    if isinstance(value, str):
        name = value.strip()
        if name and name.isprintable() and not any(character in name for character in '@<>'):
            return name
    return None


def declared_creators(occurrence, fallback):
    names = []
    malformed = 0
    for node in occurrence.node.findall(CREATOR):
        name = public_name(node.text)
        if name and not (node.attrib or len(node)):
            names.append(name)
        else:
            malformed += 1
    if names:
        return list(dict.fromkeys(names)), 'xml', malformed
    return fallback, SIDECAR if fallback else None, malformed


def read_sidecar(data):
    credits, problems = {}, []

    def object_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('repeated object key')
            result[key] = value
        return result

    try:
        by_path = json.loads(data, object_pairs_hook=object_pairs)
    except (ValueError, RecursionError):
        return credits, [{'location': SIDECAR, 'reason': 'Expected a JSON object with unique keys'}]
    if not isinstance(by_path, dict):
        return credits, [{'location': SIDECAR, 'reason': 'Expected an object keyed by XML path'}]
    for path, by_kind in by_path.items():
        relative = PurePosixPath(path)
        if (
            relative.is_absolute() or '..' in relative.parts or relative.as_posix() != path
            or relative.suffix != '.xml' or not isinstance(by_kind, dict)
        ):
            problems.append({'location': path, 'reason': 'Expected a repository-relative XML path and kind map'})
            continue
        for kind, by_uri in by_kind.items():
            location = {'location': path, 'kind': kind}
            if not kind or not isinstance(by_uri, dict):
                problems.append(location | {'reason': 'Expected an element kind and URI map'})
                continue
            for uri, values in by_uri.items():
                names = [name for value in values if (name := public_name(value))] if isinstance(values, list) else []
                if not uri or not names or len(names) != len(values):
                    problems.append(location | {'uri': uri, 'reason': 'Expected a non-empty array of names'})
                if uri and names:
                    credits[path, kind, uri] = list(dict.fromkeys(names))
    return credits, problems


def git(root, *args, optional=False):
    try:
        result = subprocess.run(
            ['git', '--no-pager', '--no-replace-objects', '-C', str(root), *args],
            capture_output=True, check=False,
        )
    except FileNotFoundError as exc:
        if optional:
            return None
        raise ValueError('Git is required for catalog provenance') from exc
    if result.returncode:
        if optional:
            return None
        error = os.fsdecode(result.stderr).strip()
        raise ValueError(f'Git {args[0]} failed: {error}')
    return result.stdout


def repository_root(source):
    root = git(source, 'rev-parse', '--show-toplevel', optional=True)
    return Path(os.fsdecode(root.removesuffix(b'\n'))) if root else None


@dataclass(frozen=True)
class GitCommit:
    sha: str
    date: str
    author: str | None
    co_authors: tuple[str, ...]


def commit_credit(root, sha):
    data = git(
        root, 'show', '-s', '--no-notes', '--no-show-signature',
        '--format=%an%x00%aI%x00%(trailers:key=Co-authored-by,valueonly,unfold,separator=%x00)', sha,
    )
    author, date, *trailers = data.decode('utf-8', errors='replace').removesuffix('\n').split('\0')
    co_authors = []
    for trailer in trailers:
        match = CO_AUTHOR.fullmatch(trailer.strip())
        if match and (name := public_name(match[1])):
            co_authors.append(name)
    return GitCommit(sha, date, public_name(author), tuple(dict.fromkeys(co_authors)))


def file_timelines(root, revision, paths):
    """Walk changes from the pinned tree towards the root, following detected renames."""
    output = git(
        root, 'log', '--no-notes', '--no-show-signature', '--first-parent', '--diff-merges=first-parent', '--root',
        '--find-renames=50%', '--diff-filter=AMRT', '--name-status', '-z', '--format=%x00%H', revision, '--',
    )
    tokens = iter(output.split(b'\0'))
    timelines = {path: [] for path in paths}
    active = {path: path for path in paths}
    previous_paths = {}
    for token in tokens:
        if not token:
            # Apply renames together when entering the parent tree. A commit
            # can reuse a renamed file's old path.
            for destination in previous_paths:
                active.pop(destination)
            active.update({path: original for path, original in previous_paths.values() if path is not None})
            previous_paths.clear()
            sha = next(tokens, b'').decode('ascii')
            if not active:
                break
            continue
        status = token.lstrip(b'\n')[:1]
        path = os.fsdecode(next(tokens))
        destination = os.fsdecode(next(tokens)) if status == b'R' else path
        original = active.get(destination)
        if original is not None:
            timelines[original].append((sha, destination))
            if status in {b'A', b'R'}:
                previous_paths[destination] = (path if status == b'R' else None, original)
    return timelines


def content_fingerprints(source):
    values = defaultdict(set)
    for occurrence in source.occurrences:
        if occurrence.uri:
            node = copy(occurrence.node)
            node[:] = [child for child in occurrence.node if child.tag != CREATOR]
            values[occurrence.kind, occurrence.uri].add(fingerprint(source_tree(node)))
    return values


def read_history(root, revision, sources, paths):
    pinned = {}
    for entry in git(root, 'ls-tree', '-r', '-z', revision).split(b'\0'):
        if entry:
            header, path = entry.split(b'\t', 1)
            mode, _, oid = header.split()
            pinned[os.fsdecode(path)] = (mode, oid.decode('ascii'))

    def pinned_blob(path):
        mode, oid = pinned.get(path, (None, None))
        if mode not in {b'100644', b'100755'}:
            raise ValueError(f'Expected a regular tracked file at {revision}: {path}')
        return git(root, 'cat-file', 'blob', oid)

    for source, path in zip(sources, paths, strict=True):
        if hashlib.sha256(pinned_blob(path)).hexdigest() != source.digest:
            raise ValueError(f'Selected XML differs from pinned Git revision {revision}: {path}')
    sidecar = pinned_blob(SIDECAR) if SIDECAR in pinned else b'{}'

    timelines = file_timelines(root, revision, paths)
    history, commits = {}, {}

    def credit(sha):
        if sha not in commits:
            commits[sha] = commit_credit(root, sha)
        return commits[sha]

    for source, path in zip(sources, paths, strict=True):
        current_keys = {(item.kind, item.uri) for item in source.occurrences if item.uri}
        first, changes, previous = {}, defaultdict(list), {}
        for sha, historical_path in reversed(timelines[path]):
            snapshot = parse_source(historical_path, git(root, 'cat-file', 'blob', f'{sha}:{historical_path}'))
            if snapshot.problem:
                source.history_gaps.append({'commitSha': sha, 'path': historical_path})
                previous.clear()
                continue
            observed = content_fingerprints(snapshot)
            for key in current_keys & observed.keys():
                if key not in first:
                    first[key] = credit(sha)
                elif key in previous and observed[key] != previous[key]:
                    changes[key].append(credit(sha))
            previous.update(observed)
        for key in first:
            history[source.path, *key] = first[key], changes[key]
    return sidecar, history
