"""Compare a Terms graph and subject mapping with an AtomicServer CLI export."""

import argparse
import json
from pathlib import Path

from terms.content.runtime import PROPERTIES, stored_subject
from terms.content.schema import IS_A


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def verify(graph, schema, mapping, exported):
    stored = {row['@id']: row for row in exported}
    datatypes = {
        row['@id']: row[PROPERTIES + 'datatype'].rsplit('/', 1)[-1]
        for row in schema if PROPERTIES + 'datatype' in row
    }
    differences = []
    for row in graph:
        subject = stored_subject(mapping[row['@id']])
        actual = stored.get(subject)
        if actual is None:
            differences.append(f'Missing resource {subject}')
            continue
        for field, value in row.items():
            datatype = datatypes.get(field)
            if field == '@id':
                value = subject
            elif datatype == 'atomicURL':
                value = stored_subject(mapping[value])
            elif datatype == 'resourceArray' or field == IS_A:
                value = [stored_subject(mapping[item]) for item in value]
            key = mapping.get(field, field)
            if key not in actual or value != actual[key] or (datatype == 'boolean' and type(actual[key]) is not bool):
                differences.append(f'Field differs on {subject} ({field})')
    for row in schema:
        subject = stored_subject(mapping[row['@id']])
        if subject not in stored:
            differences.append(f'Missing ontology resource {subject}')
    return differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('graph_directory', type=Path)
    parser.add_argument('subjects', type=Path, help='subjects.json from project-runtime')
    parser.add_argument('export', type=Path)
    args = parser.parse_args()
    graph = load(args.graph_directory / 'resources.jsonad.json')
    schema = load(args.graph_directory / 'schema' / 'ontology.jsonad.json')
    differences = verify(graph, schema, load(args.subjects), load(args.export))
    if differences:
        for difference in differences[:10]:
            print(difference)
        raise SystemExit(f'Found {len(differences)} differences')
    print(f'Verified {len(graph)} content resources and {len(schema)} ontology subjects')


if __name__ == '__main__':
    main()
