"""Integrity checks for the portable graph artifact."""

import json
from datetime import datetime
from urllib.parse import urlsplit

from .attribution import COMMIT_SHA, SIDECAR, public_name
from .graph import read_graph
from .schema import (
    CORE,
    DEFINITION,
    FIELDS,
    IS_A,
    NORMALIZER,
    ORDERED,
    REQUIRED,
    TARGETS,
    TERMS,
    TERMS_REQUIRED,
    class_id,
    class_name,
    property_id,
)
from .source import fingerprint

DEFINITION_KINDS = {class_id(class_name(kind)): kind for kind in FIELDS}
CLASSES = {class_id(name): (fields, TERMS_REQUIRED[name]) for name, fields in TERMS.items()} | {
    cls: (DEFINITION | FIELDS[kind], (*DEFINITION, *REQUIRED.get(kind, ()))) for cls, kind in DEFINITION_KINDS.items()
}


def absolute_subject(subject):
    if not isinstance(subject, str) or any(character.isspace() for character in subject):
        return False
    parsed = urlsplit(subject)
    return bool(parsed.scheme and (parsed.hostname if parsed.scheme in {'http', 'https'} else parsed.path))


def valid_value(value, datatype, subjects):
    if datatype == 'resourceArray':
        return isinstance(value, list) and all(isinstance(item, str) and item in subjects for item in value)
    if datatype == 'atomicURL':
        return isinstance(value, str) and value in subjects
    if datatype == 'localizedText':
        return isinstance(value, dict) and all(isinstance(text, str) for text in value.values())
    if datatype == 'json':
        return True
    scalar_types = {'integer': {int}, 'float': {int, float}, 'boolean': {bool}, 'uri': {str}, 'string': {str}}
    return type(value) in scalar_types[datatype]


def valid_names(values):
    return isinstance(values, list) and all(public_name(value) == value and value for value in values)


def validate_links(graph):
    rows = {row['@id']: row for row in read_graph(graph)}

    def target(subject, classes):
        row = rows[subject]
        if row['isA'][0] not in classes:
            raise ValueError(f'Unexpected target class at {subject}')
        return row

    def identity(subject):
        row = target(subject, {class_id('ElementIdentity')})
        kinds = row['observedKinds']
        if not isinstance(kinds, list) or not all(isinstance(kind, str) for kind in kinds):
            raise ValueError(f'Invalid observed kinds at {subject}')
        return row

    for subject, row in rows.items():
        cls = row['isA'][0]
        if cls in DEFINITION_KINDS:
            kind = DEFINITION_KINDS[cls]
            owner = identity(row['identity'])
            if subject not in owner['definitions'] or kind not in owner['observedKinds']:
                raise ValueError(f'Definition ownership differs at {subject}')
            values = {name: row[name] for name in FIELDS[kind].keys() & row.keys()}
            for name in values.keys() & TARGETS.keys():
                value = values[name]
                if name in ORDERED:
                    values[name] = []
                    for item in value:
                        link = target(item, {class_id('OrderedReference')})
                        if link['relationship'] != name:
                            raise ValueError(f'Ordered relationship differs at {item}')
                        values[name].append({'target': identity(link['target'])['rdmoUri'], 'order': link['order']})
                elif isinstance(value, list):
                    values[name] = [identity(item)['rdmoUri'] for item in value]
                else:
                    values[name] = identity(value)['rdmoUri']
            expected = fingerprint([owner['rdmoUri'], kind, row['normalizer'], values])
            if (
                row['normalizer'] != NORMALIZER or row['semanticFingerprint'] != expected
                or not subject.endswith('/definition/' + fingerprint(expected))
            ):
                raise ValueError(f'Definition fingerprint differs at {subject}')
        elif cls == class_id('ElementIdentity'):
            identity(subject)
            if len(row['definitions']) != len(set(row['definitions'])):
                raise ValueError(f'Duplicate definition links at {subject}')
            for definition in row['definitions']:
                if target(definition, DEFINITION_KINDS)['identity'] != subject:
                    raise ValueError(f'Definition ownership differs at {definition}')
        elif cls == class_id('SourceOccurrence'):
            file = target(row['sourceFile'], {class_id('SourceFile')})
            if (
                row['ordinal'] < 1 or not isinstance(row['sourceTree'], dict)
                or not isinstance(row['appliedDefaults'], dict)
                or fingerprint(row['sourceTree']) != row['rawFingerprint']
            ):
                raise ValueError(f'Invalid source evidence at {subject}')
            if 'identity' in row:
                identity(row['identity'])
            if 'declaredCreators' in row or 'creatorSource' in row:
                names = row.get('declaredCreators')
                if not names or not valid_names(names) or row.get('creatorSource') not in {'xml', SIDECAR}:
                    raise ValueError(f'Invalid declared creator credit at {subject}')
            commits = [row['firstRecorded']] if 'firstRecorded' in row else []
            if 'gitChanges' in row:
                if not commits:
                    raise ValueError(f'Missing first Git record at {subject}')
                commits.extend(row['gitChanges'])
            for commit in commits:
                attribution = target(commit, {class_id('GitAttribution')})
                if attribution['sourceNamespace'] != file['sourceNamespace']:
                    raise ValueError(f'Git attribution namespace differs at {subject}')
            if 'definition' in row:
                definition = target(row['definition'], DEFINITION_KINDS)
                kind_matches = DEFINITION_KINDS[definition['isA'][0]] == row['kind']
                if definition['identity'] != row.get('identity') or not kind_matches:
                    raise ValueError(f'Source occurrence disagrees with its definition at {subject}')
        elif cls == class_id('ContentBundle'):
            for source in row['sourceFiles']:
                target(source, {class_id('SourceFile')})
        elif cls == class_id('GitAttribution'):
            author = row.get('gitAuthor')
            date = datetime.fromisoformat(row['commitDate'])
            if (
                not COMMIT_SHA.fullmatch(row['commitSha']) or date.tzinfo is None
                or not valid_names(row['gitCoAuthors'])
                or (author is not None and public_name(author) != author)
            ):
                raise ValueError(f'Invalid Git attribution at {subject}')
        elif cls == class_id('OrderedReference'):
            identity(row['target'])
        elif cls == class_id('Diagnostic'):
            if not isinstance(row['details'], dict) or row['severity'] not in {'info', 'warning', 'error'}:
                raise ValueError(f'Invalid diagnostic at {subject}')
            if row['code'] == 'conflicting-definition':
                changed = row['details'].get('changedFields')
                if not isinstance(changed, list) or not all(isinstance(field, str) for field in changed):
                    raise ValueError(f'Invalid changed fields at {subject}')


def require_complete(graph):
    severity = property_id('severity')
    if any(row.get(severity) == 'error' for row in graph):
        raise ValueError('The graph contains error diagnostics')
    occurrences = [row for row in graph if class_id('SourceOccurrence') in row[IS_A]]
    missing = sum(property_id('definition') not in row for row in occurrences)
    if missing:
        raise ValueError(f'{missing} source occurrences have no normalized definition')


def reject_nonfinite(value):
    raise ValueError(f'Invalid JSON number {value}')


def load_artifacts(directory):
    graph_path = directory / 'resources.jsonad.json'
    graph = json.loads(graph_path.read_text(encoding='utf-8'), parse_constant=reject_nonfinite)
    schema = json.loads((directory / 'schema/ontology.jsonad.json').read_text(encoding='utf-8'))
    property_types = {
        row['@id']: row[CORE + 'properties/datatype']
        for row in schema if CORE + 'classes/Property' in row[IS_A]
    }
    schema_classes = {
        row['@id']: row[CORE + 'properties/requires'] for row in schema if CORE + 'classes/Class' in row[IS_A]
    }
    if not isinstance(graph, list) or any(
        not isinstance(row, dict) or not absolute_subject(row.get('@id')) for row in graph
    ):
        raise ValueError('The graph must be an array of resources with valid absolute subjects')
    subjects = {row['@id'] for row in graph}
    if len(subjects) != len(graph):
        raise ValueError('Duplicate graph subject')
    for row in graph:
        classes = row.get(IS_A)
        if not isinstance(classes, list) or len(classes) != 1 or not isinstance(classes[0], str):
            raise ValueError(f'Expected one content class on {row["@id"]}')
        cls = classes[0]
        if cls not in CLASSES or cls not in schema_classes:
            raise ValueError(f'Unknown class on {row["@id"]}')
        fields, mandatory = CLASSES[cls]
        required = {property_id(field) for field in mandatory} | set(schema_classes[cls])
        if required - row.keys():
            raise ValueError(f'Missing required field on {row["@id"]}')
        properties = {property_id(name): datatype for name, datatype in fields.items()}
        for key in row.keys() - {'@id', IS_A}:
            datatype = properties.get(key)
            if (
                not datatype or property_types.get(key) != CORE + 'datatypes/' + datatype
                or not valid_value(row[key], datatype, subjects)
            ):
                raise ValueError(f'Invalid value or unresolved graph link at {row["@id"]} for {key}')
    validate_links(graph)
    return graph
