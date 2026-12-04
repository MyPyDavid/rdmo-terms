"""Project a static graph into the default importer of a loopback AtomicServer."""

from ipaddress import ip_address
from urllib.parse import urlsplit, urlunsplit

from .schema import CORE, IS_A
from .source import fingerprint

PROPERTIES = CORE + 'properties/'
DATATYPES = CORE + 'datatypes/'


def loopback_origin(value):
    parsed = urlsplit(value)
    try:
        loopback = parsed.hostname == 'localhost' or ip_address(parsed.hostname or '').is_loopback
    except ValueError:
        loopback = False
    if (
        not loopback or parsed.scheme != 'http' or parsed.path not in ('', '/')
        or parsed.query or parsed.fragment or parsed.username is not None
        or not parsed.port
    ):
        raise ValueError('Use a loopback HTTP origin with an explicit port, such as http://localhost:19883')
    hostname = parsed.hostname
    address = f'[{hostname}]' if ':' in hostname else hostname
    return urlunsplit(('http', f'{address}:{parsed.port}', '', '', ''))


def stored_subject(http_subject):
    """AtomicServer uses internal subjects in exports and HTTP aliases in its API."""
    return 'internal:' + urlsplit(http_subject).path


def public_preview_importer(origin):
    """A read-only public parent for a disposable loopback store of public fixtures."""
    origin = loopback_origin(origin)
    return [{
        '@id': f'{origin}/import',
        IS_A: [CORE + 'classes/Folder'],
        PROPERTIES + 'name': 'Terms runtime experiment',
        PROPERTIES + 'parent': f'{origin}/',
        PROPERTIES + 'read': [CORE + 'agents/publicAgent'],
    }]


def runtime_projection(graph, ontology, origin):
    """Keep lexical URIs and JSON evidence intact while rewriting actual links."""
    origin = loopback_origin(origin)
    ontology_ids = {
        row['@id']: f'{origin}/terms-atomic/schema/{fingerprint(row["@id"])}'
        for row in ontology
    }
    local_ids = {row['@id']: f'terms-{fingerprint(row["@id"])}' for row in graph}
    runtime_ids = ontology_ids | {
        original: f'{origin}/import/{local_id}' for original, local_id in local_ids.items()
    }
    link_ids = ontology_ids | local_ids
    datatypes = {
        row['@id']: row[PROPERTIES + 'datatype']
        for row in ontology if CORE + 'classes/Property' in row[IS_A]
    }
    datatypes.update({
        IS_A: DATATYPES + 'resourceArray',
        PROPERTIES + 'requires': DATATYPES + 'resourceArray',
        PROPERTIES + 'recommends': DATATYPES + 'resourceArray',
        PROPERTIES + 'datatype': DATATYPES + 'atomicURL',
    })

    def remap(row, *, importing_data):
        original = row['@id']
        projected = (
            {PROPERTIES + 'localId': local_ids[original]}
            if importing_data else {'@id': ontology_ids[original]}
        )
        for field, value in row.items():
            if field == '@id':
                continue
            datatype = datatypes.get(field)
            if field == IS_A and importing_data:
                # The collection query converts its class filter to the internal
                # subject. Store the class link in the same form for indexing.
                value = [stored_subject(ontology_ids[item]) if item in ontology_ids else item for item in value]
            elif datatype == DATATYPES + 'atomicURL':
                value = link_ids.get(value, value)
            elif datatype == DATATYPES + 'resourceArray':
                value = [link_ids.get(item, item) for item in value]
            projected[ontology_ids.get(field, field)] = value
        return projected

    return (
        [remap(row, importing_data=False) for row in ontology],
        [remap(row, importing_data=True) for row in graph],
        runtime_ids,
    )
