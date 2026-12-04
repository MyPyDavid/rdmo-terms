import json
from pathlib import Path

import pytest

from terms.content.graph import build_graph
from terms.content.schema import IS_A, class_id, ontology, property_id
from terms.content.source import read_sources
from terms.content.validation import load_artifacts, require_complete

FIXTURES = Path(__file__).parent / 'fixtures'


def write_artifacts(directory, graph):
    schema = directory / 'schema'
    schema.mkdir(exist_ok=True)
    (schema / 'ontology.jsonad.json').write_text(json.dumps(ontology()))
    (directory / 'resources.jsonad.json').write_text(json.dumps(graph))


@pytest.mark.parametrize(('defect', 'message'), [
    ('required', 'Missing required field'),
    ('untyped', 'Expected one content class'),
    ('subject', 'valid absolute subjects'),
    ('target', 'Unexpected target class'),
    ('fingerprint', 'Definition fingerprint differs'),
])
def test_artifact_integrity(tmp_path, defect, message):
    graph, _ = build_graph(read_sources(FIXTURES), namespace='fixtures', revision='v1')
    identity = next(row for row in graph if row[IS_A] == [class_id('ElementIdentity')])
    question = next(row for row in graph if row[IS_A] == [class_id('Question')])
    if defect == 'required':
        del identity[property_id('rdmoUri')]
    elif defect == 'untyped':
        identity[IS_A] = []
    elif defect == 'subject':
        identity['@id'] = 'bad uri'
    elif defect == 'target':
        source = next(row for row in graph if row[IS_A] == [class_id('SourceFile')])
        question[property_id('attribute')] = source['@id']
    else:
        question[property_id('text')]['en'] = 'Edited wording'
    write_artifacts(tmp_path, graph)
    with pytest.raises(ValueError, match=message):
        load_artifacts(tmp_path)


def test_ingestion_preserves_occurrences_that_fail_strict_validation(tmp_path):
    source = tmp_path / 'record.xml'
    source.write_text("""
        <rdmo xmlns:dc="http://purl.org/dc/elements/1.1/" version="2.0.0">
            <question dc:uri="https://example.test/invalid"><is_optional>maybe</is_optional></question>
        </rdmo>
    """)
    graph, diagnostics = build_graph(read_sources(tmp_path), namespace='fixtures', revision='v1')
    assert all(row['severity'] == 'warning' for row in diagnostics)
    write_artifacts(tmp_path, graph)
    with pytest.raises(ValueError, match='1 source occurrences have no normalized definition'):
        require_complete(load_artifacts(tmp_path))
