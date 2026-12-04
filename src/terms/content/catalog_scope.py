"""Browse the declared dependency closure of a catalog in one source export."""

from collections import defaultdict

from .graph import read_graph
from .schema import ORDERED, TARGETS, class_id, class_name, property_id
from .source import fingerprint


def catalog_views(graph, export_paths):
    if not export_paths:
        return

    atomic = {row['@id']: row for row in graph}
    rows = {row['@id']: row for row in read_graph(graph)}
    files = defaultdict(list)
    for row in rows.values():
        if row['isA'] == [class_id('SourceFile')]:
            path = row['relativePath'] if row['sourceRoot'] == '.' else f'{row["sourceRoot"]}/{row["relativePath"]}'
            files[path].append(row['@id'])
    occurrences = defaultdict(list)
    for row in rows.values():
        if row['isA'] == [class_id('SourceOccurrence')] and 'identity' in row:
            occurrences[row['sourceFile']].append(row)

    for path in dict.fromkeys(export_paths):
        if len(files[path]) != 1:
            raise ValueError(f'Expected one source file for catalog export {path}')
        source, = files[path]
        observed = defaultdict(list)
        for occurrence in occurrences[source]:
            observed[occurrence['identity']].append(occurrence)
        catalog_ids = {
            row['definition'] for row in occurrences[source]
            if row['kind'] == 'catalog' and 'definition' in row
        }
        if not catalog_ids:
            raise ValueError(f'No normalized Catalog definitions in {path}')
        for catalog in sorted(catalog_ids):
            root = rows[catalog]['identity']
            title = rows[catalog].get('title', {})
            name = title.get('en') or title.get('de') or next(iter(title.values()), '') or rows[root]['rdmoUri']
            scope = dependency_view(rows, atomic, observed, source, catalog)
            yield {
                'id': fingerprint([source, catalog]), 'title': name, 'source': path, 'root': root, 'graph': scope,
            }


def dependency_view(rows, atomic, observed, source, catalog):
    root = rows[catalog]['identity']
    definitions = defaultdict(set, {root: {catalog}})
    dependencies = set()
    seen = set()
    pending = [catalog]
    while pending:
        subject = pending.pop()
        if subject in seen:
            continue
        seen.add(subject)
        row = rows[subject]
        for field in row.keys() & TARGETS.keys():
            links = row[field] if isinstance(row[field], list) else [row[field]]
            for handle in links:
                if field in ORDERED:
                    dependencies.add(handle)
                    target = rows[handle]['target']
                else:
                    target = handle
                candidates = definitions[target]
                if target != root:
                    expected = class_id(class_name(TARGETS[field]))
                    candidates.update(
                        occurrence['definition'] for occurrence in observed[target]
                        if 'definition' in occurrence and rows[occurrence['definition']]['isA'] == [expected]
                    )
                    pending.extend(candidates - seen)

    included = {source, *seen, *dependencies}
    for identity, selected in definitions.items():
        local = [row for row in observed[identity] if row.get('definition') in selected or 'definition' not in row]
        for row in local:
            included.add(row['@id'])
            if 'firstRecorded' in row:
                included.add(row['firstRecorded'])
            included.update(row.get('gitChanges', ()))
    projected = [atomic[subject] for subject in sorted(included)]
    for identity, selected in sorted(definitions.items()):
        kinds = sorted({row['kind'] for row in observed[identity]})
        projected.append(atomic[identity] | {
            property_id('observedKinds'): kinds, property_id('definitions'): sorted(selected),
        })
    return projected
