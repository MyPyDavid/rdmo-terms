"""Opt-in experiment using the released AtomicServer executable and a fresh store."""

import json
import os
import socket
import subprocess
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree

import pytest

from terms.content.graph import build_graph
from terms.content.runtime import PROPERTIES, public_preview_importer, runtime_projection, stored_subject
from terms.content.schema import IS_A, class_id, ontology, property_id
from terms.content.source import FIXTURE_GROUPS, FIXTURES, read_sources


@pytest.mark.atomic_server
def test_server_import_readback_reimport_and_edit(tmp_path):
    binary = os.environ.get('ATOMIC_SERVER_BIN')
    if not binary:
        pytest.skip('Set ATOMIC_SERVER_BIN to the AtomicServer 0.41.0 executable')

    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    origin = f'http://localhost:{port}'
    command = [
        str(Path(binary).resolve()), '--config-dir', str(tmp_path / 'config'),
        '--data-dir', str(tmp_path / 'data'), '--domain', 'localhost', '--port', str(port),
        '--ip', '127.0.0.1', '--http-workers', '2',
    ]

    def run(*arguments):
        result = subprocess.run(
            [*command, *map(str, arguments)], capture_output=True, text=True, timeout=45, cwd=tmp_path,
        )
        assert result.returncode == 0, result.stderr
        return result

    def import_json(name, data):
        artifact = tmp_path / name
        artifact.write_text(json.dumps(data), encoding='utf-8')
        run('import', '--file', artifact)

    def export(name):
        artifact = tmp_path / name
        run('export', '-p', artifact)
        return {row['@id']: row for row in json.loads(artifact.read_text())}

    assert run('--version').stdout.strip() == 'atomic-server 0.41.0'
    sources = read_sources(FIXTURES, FIXTURE_GROUPS['small'])
    graph, _ = build_graph(sources, namespace='rdmorganiser/rdmo', revision='runtime-test')
    schema, import_rows, mapping = runtime_projection(graph, ontology(), origin)
    import_json('preview-importer.json', public_preview_importer(origin))
    import_json('ontology.json', schema)
    import_json('resources.json', import_rows)
    first = export('first.json')

    assert len({stored_subject(mapping[row['@id']]) for row in graph}) == len(graph) == 307
    assert {stored_subject(subject) for subject in mapping.values()} <= first.keys()
    text, attr, defs, owner = [mapping[property_id(name)] for name in ('text', 'attribute', 'definitions', 'identity')]
    question_class = mapping[class_id('Question')]
    questions = [row for row in first.values() if stored_subject(question_class) in row.get(IS_A, [])]
    assert len(questions) == 6
    changed, = [row for row in questions if row[text]['en'] == 'A?111']
    identity = first[changed[owner]]
    assert len(identity[defs]) == 2
    assert {first[subject][text]['en'] for subject in identity[defs]} == {'A?', 'A?111'}
    assert changed[mapping[property_id('is_collection')]] is False
    assert changed[mapping[property_id('width')]] == 6
    assert stored_subject(mapping[class_id('ElementIdentity')]) in first[changed[attr]][IS_A]

    import_json('resources.json', import_rows)
    second = export('second.json')
    assert first.keys() == second.keys()
    last_commit = PROPERTIES + 'lastCommit'
    for subject in identity[defs]:
        assert second[subject][last_commit] != first[subject][last_commit]
        assert {k: v for k, v in second[subject].items() if k != last_commit} == {
            k: v for k, v in first[subject].items() if k != last_commit
        }

    original, = [
        row for row in import_rows if row[PROPERTIES + 'localId'] == changed[PROPERTIES + 'localId']
    ]
    edited_text = original[text] | {'de': 'Geänderte Frage?'}
    import_json('edit.json', [original | {text: edited_text}])
    edited = export('edited.json')[changed['@id']]
    assert edited[text] == edited_text
    fragment = ElementTree.Element('question')
    for lang, wording in sorted(edited[text].items()):
        ElementTree.SubElement(fragment, 'text', lang=lang).text = wording
    assert ElementTree.fromstring(ElementTree.tostring(fragment)).findtext("text[@lang='de']") == 'Geänderte Frage?'

    with (tmp_path / 'server.log').open('w+') as log, subprocess.Popen(
        command, cwd=tmp_path, stdout=log, stderr=subprocess.STDOUT,
    ) as process:
        try:
            def get(url):
                assert url.startswith(origin + '/')
                request = Request(url, headers={'Accept': 'application/ad+json'})
                with urlopen(request, timeout=3) as response:
                    return json.load(response)

            deadline = time.monotonic() + 15
            while True:
                try:
                    get(origin + '/query')
                    break
                except (URLError, TimeoutError):
                    if process.poll() is not None or time.monotonic() >= deadline:
                        log.seek(0)
                        pytest.fail(f'AtomicServer HTTP startup failed: {log.read()}')
                    time.sleep(0.2)

            def query(field, value):
                params = urlencode({'property': field, 'value': value, 'page_size': 100})
                return get(f'{origin}/query?{params}')[PROPERTIES + 'collection/members']

            question_subjects = query(IS_A, question_class)
            assert len(question_subjects) == 6
            assert len(query(IS_A, mapping[class_id('Attribute')])) == 86
            http_changed = origin + changed['@id'].removeprefix('internal:')
            assert http_changed in question_subjects
            question = get(http_changed)
            assert question[text] == edited_text
            variants = {origin + item.removeprefix('internal:') for item in identity[defs]}
            assert set(query(attr, question[attr])) == variants

            container_uri = 'http://example.com/terms/questions/catalog/blocks/set/block'
            uri_field = mapping[property_id('rdmoUri')]
            match, = query(uri_field, container_uri)
            definition, = get(match)[defs]
            container = get(definition)
            relationship = mapping[property_id('relationship')]
            order = mapping[property_id('order')]
            target = mapping[property_id('target')]
            memberships = [get(link) for field in ('questions', 'questionsets')
                           for link in container[mapping[property_id(field)]]]
            assert sorted((row[order], row[relationship]) for row in memberships) == [
                (0, 'questions'), (1, 'questions'), (2, 'questions'), (10, 'questionsets'),
            ]
            assert query(target, question[owner]) == [row['@id'] for row in memberships if row[order] == 0]
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
