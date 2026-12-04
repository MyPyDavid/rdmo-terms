"""Experimental commands isolated from the existing Terms website build."""

import json
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated
from urllib.parse import urlsplit

import typer

from ..config import public_path
from .attribution import SIDECAR, git, read_history, read_sidecar, repository_root
from .graph import build_graph
from .schema import (
    DEFAULT_BASE,
    FIELDS,
    NORMALIZER,
    REQUIRED,
    SCHEMA,
    TERMS,
    TERMS_REQUIRED,
    ontology,
    portable_schema,
    property_id,
)
from .source import FIXTURE_GROUPS, FIXTURES, audit, fingerprint, read_sources
from .validation import load_artifacts, require_complete

atomic = typer.Typer(help='Inspect and convert RDMO XML to experimental Atomic Data.')
DEFAULT_OUTPUT = Path('build/atomic')
Source = Annotated[Path, typer.Option(help='Root directory of RDMO XML files.')]
Selection = Annotated[list[str] | None, typer.Option('--file', help='Relative input file or directory; repeatable.')]
Group = Annotated[str | None, typer.Option(help='Fixture group: small, baseline, overlap, legacy, or negative.')]


def prepare_output(output, *protected):
    output = output.resolve()
    for path in (public_path, *protected):
        path = path.resolve()
        if path.is_relative_to(output) or output.is_relative_to(path):
            raise ValueError(f'Output overlaps a protected directory: {path}')
    marker = output / '.terms-atomic-output'
    if marker.is_symlink() or (output.exists() and any(output.iterdir()) and not marker.is_file()):
        raise ValueError('Choose an empty directory or a previous Atomic prototype output')
    output.mkdir(parents=True, exist_ok=True)
    if not marker.exists():
        marker.touch(exist_ok=False)
    return output


def write_text(path, contents):
    # Replacing the directory entry avoids following a file symlink or modifying a hard link.
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(contents)
            handle.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def write_json(path, data):
    write_text(path, json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n')


def inputs(source, file, group):
    if group and (file or group not in FIXTURE_GROUPS):
        raise ValueError('Choose one known --group or supply --file paths')
    selection = FIXTURE_GROUPS[group] if group else file
    sources = list(read_sources(source, selection))
    if not sources:
        raise ValueError('The selection contains no XML files')
    return sources


def write_report(output, manifest):
    summary = ['# RDMO Atomic Data corpus', '', '| Metric | Count |', '| --- | ---: |']
    summary.extend(f'| {key} | {count} |' for key, count in sorted(manifest['counts'].items()))
    if 'diagnostics' in manifest:
        summary.extend(['', '| Diagnostic | Count |', '| --- | ---: |'])
        summary.extend(f'| {code} | {count} |' for code, count in sorted(manifest['diagnostics'].items()))
    write_text(output / 'report.md', '\n'.join(summary) + '\n')


@atomic.command()
def inspect(
    source: Source = FIXTURES, file: Selection = None, group: Group = None, output: Path = DEFAULT_OUTPUT,
):
    """Count definitions and raw variants before URI grouping."""
    try:
        manifest = audit(inputs(source, file, group))
        output = prepare_output(output, source)
        write_json(output / 'audit.json', manifest)
        write_report(output, manifest)
    except (OSError, ValueError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(f'Wrote audit to {output}')


@atomic.command()
def convert(
    source: Source = FIXTURES,
    file: Selection = None,
    group: Group = None,
    output: Path = DEFAULT_OUTPUT,
    namespace: str = 'rdmorganiser/rdmo',
    revision: str | None = None,
    source_prefix: Annotated[Path | None, typer.Option(help='Source root relative to its repository.')] = None,
    base: str = DEFAULT_BASE,
    git_provenance: Annotated[
        bool, typer.Option(help='Verify XML and read attribution from a pinned, full Git history.'),
    ] = False,
):
    """Emit the graph and its ontology from a selected XML bundle."""
    try:
        sources = inputs(source, file, group)
        manifest = audit(sources)
        root = repository_root(source)
        repository_prefix = source.resolve().relative_to(root.resolve()) if root else Path('.')
        paths = [(repository_prefix / item.path).as_posix() for item in sources]
        history = {}
        if git_provenance:
            if root is None:
                raise ValueError('--git-provenance requires a Git checkout')
            if git(root, 'rev-parse', '--is-shallow-repository').strip() == b'true':
                raise ValueError('--git-provenance requires a full Git checkout (fetch history with --unshallow)')
            if source_prefix is not None and source_prefix != repository_prefix:
                raise ValueError('The source prefix must match the source directory in the Git repository')
            source_prefix = repository_prefix
            revision = git(
                root, 'rev-parse', '--verify', '--end-of-options', f'{revision or "HEAD"}^{{commit}}',
            ).decode('ascii').strip()
            sidecar_data, history = read_history(root, revision, sources, paths)
        else:
            sidecar = (root or source) / SIDECAR
            sidecar_data = sidecar.read_bytes() if sidecar.exists() else b'{}'
        credits, credit_problems = read_sidecar(sidecar_data)
        local_paths = dict(zip(paths, (item.path for item in sources), strict=True))
        revision = revision or 'sha256:' + fingerprint([(item.path, item.digest) for item in sources])
        if source_prefix is None:
            source_prefix = Path('testing/xml/elements') if source.resolve() == FIXTURES.resolve() else Path('.')
        if source_prefix.is_absolute() or '..' in source_prefix.parts:
            raise ValueError('The source prefix must be relative to the source repository')
        graph, diagnostics = build_graph(
            sources, namespace=namespace, revision=revision, source_root=source_prefix.as_posix(),
            bundle=group or 'selection', base=base, history=history,
            credits={(local_paths[path], kind, uri): names for (path, kind, uri), names in credits.items()
                     if path in local_paths},
            credit_problems=credit_problems,
        )
        manifest |= {'namespace': namespace, 'revision': revision, 'sourceRoot': source_prefix.as_posix(),
                     'normalizer': NORMALIZER, 'ontology': SCHEMA,
                     'gitProvenance': git_provenance,
                     'diagnostics': dict(Counter(entry['code'] for entry in diagnostics))}
        manifest['counts']['resources'] = len(graph)
        manifest['counts']['normalizedDefinitions'] = sum(property_id('semanticFingerprint') in row for row in graph)
        manifest['counts']['conflictingIdentities'] = sum(
            len(row.get(property_id('definitions'), [])) > 1 for row in graph
        )
        output = prepare_output(output, source)
        schema = output / 'schema'
        if schema.is_symlink():
            raise ValueError('The schema output directory cannot be a symbolic link')
        schema.mkdir(exist_ok=True)
        write_json(schema / 'rdmo-content.schema.json', portable_schema(FIELDS, REQUIRED))
        write_json(schema / 'terms.schema.json', portable_schema(TERMS, TERMS_REQUIRED))
        write_json(schema / 'ontology.jsonad.json', ontology())
        write_json(output / 'resources.jsonad.json', graph)
        write_json(output / 'diagnostics.json', diagnostics)
        write_json(output / 'manifest.json', manifest)
        write_report(output, manifest)
    except (OSError, ValueError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(f'Wrote {len(graph)} resources to {output}')


@atomic.command()
def validate(
    input_directory: Annotated[Path, typer.Option('--input')] = DEFAULT_OUTPUT,
    strict: bool = False,
):
    """Check graph types and local links against the exported Atomic ontology."""
    try:
        graph = load_artifacts(input_directory)
        if strict:
            require_complete(graph)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(f'Validated {len(graph)} resources')


@atomic.command()
def project_runtime(
    input_directory: Annotated[Path, typer.Option('--input')] = DEFAULT_OUTPUT,
    output: Path = Path('build/atomic-runtime-import'),
    origin: str = 'http://localhost:19883',
    public_read: Annotated[bool, typer.Option(help='Allow local preview reads of public fixtures.')] = False,
):
    """Prepare a separate JSON-AD import for a disposable AtomicServer."""
    from .runtime import public_preview_importer, runtime_projection

    try:
        graph = load_artifacts(input_directory)
        schema_path = input_directory / 'schema' / 'ontology.jsonad.json'
        schema = json.loads(schema_path.read_text(encoding='utf-8'))
        runtime_ontology, runtime_data, mapping = runtime_projection(graph, schema, origin)
        output = prepare_output(output, input_directory)
        write_json(output / 'ontology.jsonad.json', runtime_ontology)
        write_json(output / 'resources.jsonad.json', runtime_data)
        write_json(output / 'subjects.json', mapping)
        write_json(
            output / 'preview-importer.jsonad.json', public_preview_importer(origin) if public_read else [],
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(f'Projected {len(graph)} resources for {origin}')


@atomic.command()
def render(
    input_directory: Annotated[Path, typer.Option('--input')] = DEFAULT_OUTPUT,
    output: Path = Path('build/atomic-static'),
    title: str = 'RDMO Terms',
    collection_link: Annotated[
        list[str] | None, typer.Option(help='Link to another collection as LABEL=RELATIVE_URL. Repeatable.'),
    ] = None,
    catalog_export: Annotated[
        list[str] | None, typer.Option(help='Render a catalog scope for a repository-relative XML export. Repeatable.'),
    ] = None,
):
    """Render a static explorer using the graph artifacts alone."""
    from .explorer import render_site

    try:
        links = []
        for entry in collection_link or ():
            label, separator, href = entry.partition('=')
            url = urlsplit(href)
            if (
                not separator or not label.strip() or not url.path or url.scheme or url.netloc
                or href.startswith('/') or '\\' in href or any(character.isspace() for character in href)
            ):
                raise ValueError(f'Expected a collection link with a relative URL: {entry}')
            links.append((label.strip(), href))
        graph = load_artifacts(input_directory)
        output = prepare_output(output, input_directory)
        schema = output / 'schema'
        if schema.is_symlink():
            raise ValueError('The schema output directory cannot be a symbolic link')
        schema.mkdir(exist_ok=True)
        for name in ('ontology.jsonad.json', 'rdmo-content.schema.json', 'terms.schema.json'):
            write_text(schema / name, (input_directory / 'schema' / name).read_text(encoding='utf-8'))
        write_json(output / 'resources.jsonad.json', graph)
        render_site(
            graph, output, write_text, write_json, title=title, collection_links=links,
            catalog_exports=catalog_export or (),
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(f'Wrote static explorer to {output}')
