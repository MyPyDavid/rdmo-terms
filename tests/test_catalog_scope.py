from terms.content.catalog_scope import catalog_views
from terms.content.explorer import graph_views
from terms.content.graph import build_graph
from terms.content.source import read_sources

HEADER = '<rdmo xmlns:dc="http://purl.org/dc/elements/1.1/" version="2.0.0">'


def test_catalog_navigation_follows_definitions_from_the_selected_export(tmp_path):
    (tmp_path / 'catalog.xml').write_text(HEADER + """
      <catalog dc:uri="https://example.test/catalog">
        <title lang="en">Scoped catalog</title>
        <sections><section dc:uri="https://example.test/section" order="3"/></sections>
      </catalog>
      <section dc:uri="https://example.test/section">
        <pages><page dc:uri="https://example.test/page" order="2"/></pages>
      </section>
      <page dc:uri="https://example.test/page">
        <questions><question dc:uri="https://example.test/question" order="5"/></questions>
      </page>
      <question dc:uri="https://example.test/question">
        <attribute dc:uri="https://example.test/domain/project"/>
        <text lang="en">Wording in the catalog</text>
      </question>
      <catalog dc:uri="https://example.test/unrelated"><title lang="en">Other catalog</title></catalog>
    </rdmo>""")
    (tmp_path / 'other.xml').write_text(HEADER + """
      <question dc:uri="https://example.test/question">
        <attribute dc:uri="https://example.test/domain/project"/>
        <text lang="en">Wording in a separate export</text>
      </question>
      <attribute dc:uri="https://example.test/domain/project">
        <uri_prefix>https://example.test</uri_prefix><key>project</key>
      </attribute>
    </rdmo>""")
    graph, _ = build_graph(read_sources(tmp_path), namespace='fixtures', revision='v1')
    scoped = next(item for item in catalog_views(graph, ['catalog.xml']) if item['title'] == 'Scoped catalog')
    index, search, details, _ = graph_views(scoped['graph'], scoped=True)
    by_uri = {item['uri']: item for item in details.values()}
    assert len(index) == 5
    assert 'https://example.test/unrelated' not in by_uri
    question = by_uri['https://example.test/question']
    assert [row['wording'] for row in question['variants']] == [{'en': 'Wording in the catalog'}]
    attribute, = search
    assert attribute['state'] == 'unresolved'
    assert any(evidence['text'] == 'Wording in the catalog' for evidence in attribute['fields'])
    assert question['variants'][0]['links'][0]['status'] == 'No definition in this export'
    assert by_uri['https://example.test/page']['variants'][0]['links'][0]['order'] == 5
    usage, = by_uri['https://example.test/domain/project']['usages']
    assert {item['uri'] for item in usage['context']} == {
        'https://example.test/catalog', 'https://example.test/section', 'https://example.test/page',
    }
