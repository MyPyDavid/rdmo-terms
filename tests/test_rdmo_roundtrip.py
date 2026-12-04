"""Differential checks against RDMO's parser and importer using an in-memory database."""

import os

import pytest

from terms.content.export import export_definitions
from terms.content.graph import build_graph
from terms.content.schema import IS_A, class_id, property_id
from terms.content.source import FIXTURE_GROUPS, FIXTURES, read_sources


@pytest.mark.rdmo
def test_rdmo_roundtrip_and_ordering(tmp_path):
    if not os.environ.get('TERMS_TEST_RDMO_IMPORT'):
        pytest.skip('See the experiment setup for the optional Django importer test')
    import django
    from django.conf import settings
    from django.core.management import call_command

    settings.DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}}
    settings.DATABASE_ROUTERS = []
    django.setup()

    from rdmo.core.imports import ImportElementFields
    from rdmo.core.xml import parse_xml_to_elements
    from rdmo.management.imports import import_elements
    from rdmo.questions.models import Question, QuestionSet

    call_command('migrate', verbosity=0, interactive=False)
    sources = list(read_sources(FIXTURES, FIXTURE_GROUPS['baseline']))
    graph, diagnostics = build_graph(sources, namespace='rdmo', revision='roundtrip')
    assert diagnostics == []
    selected = [
        subject for row in graph if class_id('ElementIdentity') in row[IS_A]
        for subject in row[property_id('definitions')]
    ]
    xml = tmp_path / 'roundtrip.xml'
    xml.write_bytes(export_definitions(graph, selected))
    reparsed, diagnostics = build_graph(read_sources(tmp_path), namespace='rdmo', revision='reparse')
    assert diagnostics == []
    assert set(selected) <= {row['@id'] for row in reparsed}
    elements, errors = parse_xml_to_elements(xml)
    assert errors == []
    imported = import_elements(elements)
    assert len(imported) == len(selected)
    assert not [item for item in imported if item[ImportElementFields.ERRORS]]

    uri = 'http://example.com/terms/questions/catalog/blocks/set/block'
    question = Question.objects.get(uri=f'{uri}/a')
    assert question.value_type == 'text'
    assert question.is_collection is False
    assert question.text_lang1 == 'A?'
    assert question.text_lang2 == 'A?'
    assert [item.uri for item in QuestionSet.objects.get(uri=uri).elements] == [
        f'{uri}/{suffix}' for suffix in ('a', 'b', 'c', 'block')
    ]
    missing, errors = parse_xml_to_elements(FIXTURES / 'question-error.xml')
    assert errors == []
    assert 'value_type' not in missing[f'{uri}/a']
    imported = import_elements(missing)
    assert not imported[0][ImportElementFields.ERRORS]
    assert Question.objects.get(uri=f'{uri}/a').value_type == 'text'
