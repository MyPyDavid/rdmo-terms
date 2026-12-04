import os
import shutil
from pathlib import Path

import pytest

from terms.content.graph import build_graph, read_graph
from terms.content.runtime import PROPERTIES, runtime_projection, stored_subject
from terms.content.schema import IS_A, class_id, ontology, property_id
from terms.content.source import FIXTURES, audit, read_sources

SYNTHETIC = Path(__file__).parent / 'fixtures'
ANCHOR = 'http://example.com/terms/questions/catalog/blocks/set/block/a'


def resources(graph, kind):
    return [item for item in read_graph(graph) if class_id(kind) in item['isA']]


def test_top_level_occurrences_and_typed_definitions():
    sources = list(read_sources(SYNTHETIC))
    report = audit(sources)
    assert report['counts'] == {'files': 1, 'identities': 2, 'occurrences': 4, 'repeatedUris': 1, 'rawVariants': 3}
    assert [item['ordinal'] for item in report['repeated']['https://example.test/q']] == [2, 3, 4]
    graph, diagnostics = build_graph(sources, namespace='synthetic', revision='v1')
    attr, = resources(graph, 'Attribute')
    assert attr['key'] == '001'
    questions = resources(graph, 'Question')
    assert len(questions) == 2
    assert {q['text']['en'] for q in questions} == {'A?', 'B?'}
    for question in questions:
        assert question['text']['de'] == ''
        assert question['is_collection'] is False
        assert question['width'] == 6
        assert question['attribute'] == attr['identity']
    assert {'duplicate-identical', 'source-variant', 'conflicting-definition'} == {d['code'] for d in diagnostics}
    assert len(resources(graph, 'SourceOccurrence')) == 4
    file, = resources(graph, 'SourceFile')
    assert file['sha256'] == report['files'][0]['sha256']
    assert file['revision'] == 'v1'
    assert all(occ['sourceFile'] == file['@id'] for occ in resources(graph, 'SourceOccurrence'))


def test_ontology_covers_graph():
    graph, _ = build_graph(read_sources(SYNTHETIC), namespace='synthetic', revision='v1')
    schema = {item['@id']: item for item in ontology()}
    for item in graph:
        assert set(item) - {'@id', 'https://atomicdata.dev/properties/isA'} <= schema.keys()
        assert set(item['https://atomicdata.dev/properties/isA']) <= schema.keys()
    datatype = 'https://atomicdata.dev/properties/datatype'
    assert schema[property_id('text')][datatype] == 'https://atomicdata.dev/datatypes/localizedText'
    assert schema[property_id('attribute')][datatype] == 'https://atomicdata.dev/datatypes/atomicURL'


def test_runtime_projection_only_rewrites_resource_links():
    graph, _ = build_graph(read_sources(SYNTHETIC), namespace='synthetic', revision='v1')
    question = next(row for row in graph if class_id('Question') in row[IS_A])
    original_attribute = question[property_id('attribute')]
    # A URI-looking value in a translation is still text.
    question[property_id('text')]['en'] = original_attribute
    _, projected, mapping = runtime_projection(graph, ontology(), 'http://localhost:19883')
    subject = mapping[question['@id']]
    runtime_question, = [
        row for row in projected if row[PROPERTIES + 'localId'] == subject.rsplit('/', 1)[-1]
    ]
    assert runtime_question[IS_A] == [stored_subject(mapping[class_id('Question')])]
    assert runtime_question[mapping[property_id('attribute')]] == mapping[original_attribute].rsplit('/', 1)[-1]
    assert runtime_question[mapping[property_id('text')]]['en'] == original_attribute

    with pytest.raises(ValueError, match='loopback'):
        runtime_projection(graph, ontology(), 'https://example.test')


@pytest.mark.rdmo
def test_anchor_question():
    root = Path(os.environ.get('RDMO_CHECKOUT', FIXTURES.parents[2])) / 'testing/xml/elements'
    if not root.is_dir():
        pytest.skip('Set RDMO_CHECKOUT to run against upstream XML fixtures')
    names = ('catalogs.xml', 'pages.xml', 'questions.xml', 'questionsets.xml',
             'sections.xml', 'question.xml', 'question-error.xml')
    sources = list(read_sources(root, names))
    report = audit(sources)
    assert len(report['repeated'][ANCHOR]) == 7
    assert len({item['rawFingerprint'] for item in report['repeated'][ANCHOR]}) == 3
    graph, diagnostics = build_graph(sources, namespace='rdmo', revision='fixture')
    anchor, = [item for item in resources(graph, 'ElementIdentity') if item['rdmoUri'] == ANCHOR]
    assert len(anchor['definitions']) == 2
    occurrences = [item for item in resources(graph, 'SourceOccurrence') if item.get('identity') == anchor['@id']]
    assert len(occurrences) == 7
    defaulted, = [item for item in occurrences if item['appliedDefaults'].get('value_type')]
    assert defaulted['appliedDefaults']['value_type'] == 'text'
    assert not any(child['node']['tag'] == 'value_type' for child in defaulted['sourceTree']['children'])
    assert {d['code'] for d in diagnostics if anchor['@id'] in d['related']} >= {
        'duplicate-identical', 'source-variant', 'conflicting-definition',
    }


@pytest.mark.rdmo
def test_ordered_membership_and_derived_path_collision(tmp_path):
    root = Path(os.environ.get('RDMO_CHECKOUT', FIXTURES.parents[2])) / 'testing/xml/elements'
    if not root.is_dir():
        pytest.skip('Set RDMO_CHECKOUT to run against upstream XML fixtures')
    names = ('attributes.xml', 'attributes-non-unique-path.xml', 'questionsets.xml')
    sources = list(read_sources(root, names))
    graph, diagnostics = build_graph(sources, namespace='rdmo', revision='fixture')
    anchor, = [
        item for item in resources(graph, 'ElementIdentity')
        if item['rdmoUri'] == 'http://example.com/terms/questions/catalog/blocks/set/block'
    ]
    definitions = {item['@id']: item for item in resources(graph, 'QuestionSet')}
    definition = definitions[anchor['definitions'][0]]
    references = {item['@id']: item for item in resources(graph, 'OrderedReference')}
    assert [references[item]['order'] for item in definition['questions']] == [0, 1, 2]
    assert [references[item]['order'] for item in definition['questionsets']] == [10]
    collision, = [item for item in diagnostics if item['code'] == 'derived-uri-collision']
    assert collision['details']['derivedUri'].endswith('/foobar/bar')
    assert graph == build_graph(reversed(sources), namespace='rdmo', revision='fixture')[0]
    for name in names:
        shutil.copyfile(root / name, tmp_path / name)
    relocated, _ = build_graph(
        read_sources(tmp_path, reversed(names)), namespace='rdmo', revision='fixture',
    )
    assert relocated == graph


def test_cross_type_conflict_and_bad_file_are_preserved(tmp_path):
    (tmp_path / 'mixed.xml').write_text("""
        <rdmo xmlns:dc="http://purl.org/dc/elements/1.1/" version="2.0.0">
          <attribute dc:uri="https://example.test/domain/a">
            <uri_prefix>https://example.test</uri_prefix><key>a</key>
          </attribute>
          <question dc:uri="https://example.test/domain/a">
            <attribute dc:uri="https://example.test/q"/>
            <text lang="en">A</text>
          </question>
          <question dc:uri="https://example.test/q">
            <attribute dc:uri="https://example.test/domain/a"/>
            <default_option dc:uri="https://example.test/unavailable"/>
            <text lang="en">B</text>
          </question>
          <condition dc:uri="https://example.test/condition">
            <source dc:uri="https://example.test/domain/a"/>
            <target_text>001</target_text>
          </condition>
        </rdmo>
    """)
    (tmp_path / 'broken.xml').write_text('<rdmo>')
    (tmp_path / 'doctype.xml').write_text('<!DOCTYPE rdmo><rdmo/>')
    graph, diagnostics = build_graph(read_sources(tmp_path), namespace='synthetic', revision='v1')
    assert len(resources(graph, 'SourceFile')) == 3
    assert len(resources(graph, 'SourceOccurrence')) == 4
    condition, = resources(graph, 'Condition')
    assert condition['target_text'] == '001'
    codes = [item['code'] for item in diagnostics]
    assert codes.count('parse-error') == 2
    assert {'conflicting-type', 'conflicting-definition', 'reference-kind-mismatch',
            'unresolved-reference', 'ambiguous-reference'} <= set(codes)


def test_serialized_graph_handles_search_and_untrusted_text(tmp_path):
    from typer.testing import CliRunner

    from terms.main import app

    runner = CliRunner()
    source = tmp_path / 'xml'
    source.mkdir()
    fixture = source / 'synthetic.xml'
    fixture.write_text((SYNTHETIC / 'occurrences.xml').read_text().replace('B?', '&lt;marker&gt;'))
    artifacts = tmp_path / 'graph'
    site = tmp_path / 'site'
    conversion = runner.invoke(app, ['atomic', 'convert', '--source', str(source), '--output', str(artifacts)])
    assert conversion.exit_code == 0, conversion.output
    unsafe = runner.invoke(app, ['atomic', 'convert', '--source', str(source), '--output', str(source)])
    assert unsafe.exit_code != 0
    assert 'overlaps a protected directory' in unsafe.output
    fixture.unlink()
    render = runner.invoke(app, [
        'atomic', 'render', '--input', str(artifacts), '--output', str(site),
        '--title', 'Fixture collection', '--collection-link', 'Other collection=../other/',
    ])
    assert render.exit_code == 0, render.output
    home = (site / 'index.html').read_text()
    assert '<h1>Fixture collection</h1>' in home
    assert '<a href="../other/">Other collection</a>' in home
    pages = [page.read_text() for page in (site / 'identity').glob('*.html')]
    assert any('Competing definitions. Changed fields: text.' in page for page in pages)
    assert any('<dt>Source occurrences</dt><dd>3</dd>' in page and 'duplicate-identical' in page for page in pages)
    assert any('&lt;marker&gt;' in page for page in pages)
    assert all('<marker>' not in page for page in pages)
    assert 'Question wording (en)' in (site / 'search.json').read_text()
