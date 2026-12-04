import json
import subprocess

from typer.testing import CliRunner

from terms.content.attribution import read_sidecar
from terms.content.export import export_definitions
from terms.content.graph import build_graph, read_graph
from terms.content.schema import class_id
from terms.content.source import CREATOR, read_sources
from terms.content.validation import load_artifacts
from terms.main import app

CATALOG = 'https://example.test/catalog'
QUESTION = 'https://example.test/question'
NAMESPACE = 'rdmorganiser/rdmo-catalog'
HEADER = '<rdmo xmlns:dc="http://purl.org/dc/elements/1.1/" version="2.0.0">'
CATALOG_XML = f"""
  <catalog dc:uri="{CATALOG}"><title lang="en">Example catalog</title>
    <sections><section dc:uri="urn:section" order="0"/></sections>
  </catalog>
  <section dc:uri="urn:section"><pages><page dc:uri="urn:page" order="0"/></pages></section>
  <page dc:uri="urn:page"><questions><question dc:uri="{QUESTION}" order="0"/></questions></page>
"""


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], text=True).strip()


def commit(root, name, *messages):
    git(root, 'add', '-A')
    arguments = [argument for message in messages for argument in ('-m', message)]
    git(root, '-c', f'user.name={name}', 'commit', '--allow-empty', *arguments)
    return git(root, 'rev-parse', 'HEAD')


def xml(question, creators='', *, reordered=False):
    item = f'<question dc:uri="{QUESTION}">{creators}<text lang="en">{question}</text></question>'
    children = (item, CATALOG_XML) if reordered else (CATALOG_XML, item)
    return HEADER + '\n  '.join(children) + '</rdmo>'


def convert(runner, source, output, *args):
    return runner.invoke(app, [
        'atomic', 'convert', '--source', str(source), '--output', str(output), '--namespace', NAMESPACE, *args,
    ])


def rows(graph, kind):
    return [row for row in read_graph(graph) if row['isA'] == [class_id(kind)]]


def test_catalog_attribution_at_pinned_revision(tmp_path, monkeypatch):
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', '/dev/null')
    repo = tmp_path / 'catalog'
    repo.mkdir()
    git(repo, 'init', '-b', 'main')
    git(repo, 'config', 'user.email', 'catalog-author@example.test')
    directory = repo / 'exports'
    directory.mkdir()
    original = directory / 'original.xml'
    original.write_text(xml('Original wording'))
    (repo / 'CITATION.cff').write_text('authors: [{given-names: Repository Credit}]')
    introduced = commit(repo, 'Bulk Importer', 'Import complete questionnaire',
                        'Co-authored-by: Import Partner <import-partner@example.test>')
    base_graph, _ = build_graph(read_sources(directory), namespace=NAMESPACE, revision=introduced)
    original.write_text(xml('Original wording', reordered=True).replace('\n  ', '\n\n    '))
    commit(repo, 'Formatter', 'Reformat and reorder export')
    renamed = directory / 'maintained.xml'
    original.rename(renamed)
    commit(repo, 'File Mover', 'Rename export')
    commit(repo, 'Empty Committer', 'Empty commit')

    renamed.write_text('<rdmo>')
    gap = commit(repo, 'Broken Export', 'Broken historical snapshot')
    renamed.write_text(xml('Original wording'))
    commit(repo, 'Restorer', 'Restore XML')
    renamed.write_text(xml('Changed wording'))
    edited = commit(repo, 'Catalog Editor', 'Edit one Question',
                    'Co-authored-by: Review Partner <review-partner@example.test>\n'
                    'Co-authored-by: Second Partner <second-partner@example.test>')
    renamed.write_text(xml('Changed wording', '<dc:creator>Declared Author</dc:creator>'
                                             '<dc:creator>Another Creator</dc:creator><dc:creator/>'))
    copied = directory / 'other.xml'
    copied.write_text(xml('Changed wording', '<dc:creator source="invalid">Rejected</dc:creator>'))
    sidecar = repo / 'terms-attribution.json'
    sidecar.write_text(json.dumps({
        'exports/maintained.xml': {'question': {QUESTION: ['Sidecar Loses']}},
        'exports/other.xml': {'question': {QUESTION: ['Sidecar Creator', 37]}},
    }))
    other_import = commit(repo, 'Other Importer', 'Add export and creator metadata')
    sidecar.write_text('{}')
    commit(repo, 'Sidecar Editor', 'Remove fallback in a later revision')

    artifacts = tmp_path / 'graph'
    runner = CliRunner()
    result = convert(runner, directory, artifacts, '--git-provenance', '--revision', other_import)
    assert result.exit_code == 0, result.output
    graph = load_artifacts(artifacts)
    files = {row['@id']: row for row in rows(graph, 'SourceFile')}
    attributions = {row['@id']: row for row in rows(graph, 'GitAttribution')}
    occurrences = {
        files[row['sourceFile']]['relativePath']: row for row in rows(graph, 'SourceOccurrence')
        if row['kind'] == 'question'
    }
    maintained, other = (occurrences[path] for path in ('maintained.xml', 'other.xml'))
    assert maintained['declaredCreators'] == ['Declared Author', 'Another Creator']
    assert maintained['creatorSource'] == 'xml'
    assert other['declaredCreators'] == ['Sidecar Creator']
    assert other['creatorSource'] == 'terms-attribution.json'
    assert maintained['definition'] == other['definition']
    assert any(child['node']['tag'] == CREATOR for child in maintained['sourceTree']['children'])
    assert files[maintained['sourceFile']]['gitHistoryIncomplete'] is True
    assert {row['revision'] for row in files.values()} == {other_import}
    assert {row['sourceRoot'] for row in files.values()} == {'exports'}
    assert {row['commitSha'] for row in attributions.values()} == {introduced, edited, other_import}
    first = attributions[maintained['firstRecorded']]
    assert first['commitSha'] == introduced
    assert first['gitAuthor'] == 'Bulk Importer'
    assert first['gitCoAuthors'] == ['Import Partner']
    changed, = maintained['gitChanges']
    assert attributions[changed]['commitSha'] == edited
    assert attributions[changed]['gitCoAuthors'] == ['Review Partner', 'Second Partner']
    assert attributions[other['firstRecorded']]['commitSha'] == other_import
    assert 'gitChanges' not in other
    catalogs = rows(graph, 'Catalog')
    assert catalogs == rows(base_graph, 'Catalog')
    diagnostics = rows(graph, 'Diagnostic')
    assert len([row for row in diagnostics if row['code'] == 'invalid-creator-credit']) == 3
    assert any(row['code'] == 'git-history-gap' and row['details']['commitSha'] == gap for row in diagnostics)

    # A credit-free definition stays identical in both graph and XML projection.
    selected = [definition for row in rows(graph, 'ElementIdentity') for definition in row['definitions']]
    projected = tmp_path / 'projected'
    projected.mkdir()
    projection = export_definitions(graph, selected)
    assert b'creator' not in projection
    (projected / 'plain.xml').write_bytes(projection)
    plain, _ = build_graph(read_sources(projected), namespace=NAMESPACE, revision='projection')
    assert rows(graph, 'Question') == rows(plain, 'Question')

    preview = tmp_path / 'preview'
    result = runner.invoke(app, [
        'atomic', 'render', '--input', str(artifacts), '--output', str(preview),
        '--catalog-export', 'exports/maintained.xml',
    ])
    assert result.exit_code == 0, result.output
    global_index = json.loads((preview / 'search.json').read_text())
    question = next(row for row in global_index if row['uri'] == QUESTION)
    assert {'field': 'Declared creator', 'text': 'Sidecar Creator'} in question['people']
    assert {'field': 'Git co-author', 'text': 'Review Partner'} in question['people']
    scope, = (preview / 'catalogs').iterdir()
    scoped_index = json.loads((scope / 'search.json').read_text())
    scoped_question = next(row for row in scoped_index if row['uri'] == QUESTION)
    assert {'field': 'Declared creator', 'text': 'Declared Author'} in scoped_question['people']
    assert {'field': 'Declared creator', 'text': 'Sidecar Creator'} not in scoped_question['people']
    scope_html = (scope / scoped_question['path']).read_text()
    assert f'https://github.com/{NAMESPACE}/commit/{introduced}' in scope_html
    assert f'/blob/{other_import}/exports/maintained.xml' in scope_html
    assert 'Other Importer' not in scope_html
    assert 'Sidecar Creator' not in scope_html
    assert 'View this identity in the full collection' in scope_html
    for directory in (artifacts, preview):
        for file in directory.rglob('*'):
            if file.is_file():
                assert '@example.test' not in file.read_text()
                assert 'Repository Credit' not in file.read_text()

    renamed.write_text(xml('Dirty working tree'))
    result = convert(runner, repo, tmp_path / 'dirty', '--git-provenance', '--revision', other_import)
    assert result.exit_code != 0
    assert 'Selected XML differs from pinned Git revision' in result.output
    shallow = tmp_path / 'shallow'
    git(tmp_path, 'clone', '--depth=1', repo.as_uri(), str(shallow))
    result = convert(runner, shallow, tmp_path / 'shallow-graph', '--git-provenance')
    assert result.exit_code != 0
    assert 'requires a full Git checkout' in result.output


def test_malformed_sidecar_keeps_valid_names():
    credits, problems = read_sidecar(b'{"file.xml":{"question":{"urn:question":[" Valid Name ", " ", 42]}}}')
    assert credits == {('file.xml', 'question', 'urn:question'): ['Valid Name']}
    assert len(problems) == 1
    for invalid in (b'{', b'[]', b'{"a":{},"a":{}}'):
        credits, problems = read_sidecar(invalid)
        assert not credits
        assert len(problems) == 1


def test_catalog_history_attributes_merges_along_first_parent(tmp_path, monkeypatch):
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', '/dev/null')
    repo = tmp_path / 'catalog'
    repo.mkdir()
    git(repo, 'init', '-b', 'main')
    git(repo, 'config', 'user.email', 'catalog-author@example.test')
    export = repo / 'export.xml'
    export.write_text(xml('Initial wording'))
    introduced = commit(repo, 'Initial Author', 'Introduce export')
    git(repo, 'checkout', '-b', 'topic')
    export.write_text(xml('Branch wording'))
    commit(repo, 'Branch Author', 'Edit export on branch')
    git(repo, 'checkout', 'main')
    git(repo, '-c', 'user.name=Merge Author', 'merge', '--no-ff', '-m', 'Merge a branch', 'topic')
    merged = git(repo, 'rev-parse', 'HEAD')
    output = tmp_path / 'graph'
    result = convert(CliRunner(), repo, output, '--git-provenance')
    assert result.exit_code == 0, result.output
    graph = load_artifacts(output)
    commits = {row['@id']: row for row in rows(graph, 'GitAttribution')}
    question, = (row for row in rows(graph, 'SourceOccurrence') if row['kind'] == 'question')
    assert commits[question['firstRecorded']]['commitSha'] == introduced
    changed, = question['gitChanges']
    assert commits[changed]['commitSha'] == merged
    assert commits[changed]['gitAuthor'] == 'Merge Author'
