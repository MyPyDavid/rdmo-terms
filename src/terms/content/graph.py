"""Construct typed definitions and diagnostic resources from XML occurrences."""

import math
import re
from collections import Counter, defaultdict
from urllib.parse import urlsplit

from .attribution import declared_creators
from .schema import (
    DEFAULT_BASE,
    FIELDS,
    NORMALIZER,
    ORDERED,
    REQUIRED,
    TARGETS,
    class_name,
    property_id,
    resource,
)
from .source import CREATOR, DC, fingerprint, source_tree

LANGUAGE = re.compile(r'[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*')
VERSION = re.compile(r'[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}')
DEFAULTS = {'question': {'value_type': 'text', 'widget_type': 'text', 'default_external_id': '', 'unit': ''}}


def parse_value(text, datatype):
    if datatype == 'boolean':
        if text in ('True', 'true', '1'):
            return True
        if text in ('False', 'false', '0'):
            return False
        raise ValueError('expected a Boolean')
    if datatype == 'integer':
        if not re.fullmatch(r'[+-]?[0-9]+', text.strip()):
            raise ValueError('expected an integer')
        value = int(text)
        if not -(2**53 - 1) <= value <= 2**53 - 1:
            raise ValueError('integer outside the interoperable JSON range')
        return value
    if datatype == 'float':
        value = float(text)
        if not math.isfinite(value):
            raise ValueError('expected a finite number')
        return value if value else 0.0
    return text


def normalize(occurrence):
    fields = FIELDS[occurrence.kind]
    values, applied, issues = {}, {}, []
    seen = set()
    for node in occurrence.node:
        if node.tag == CREATOR:
            continue
        name = 'comment' if node.tag == f'{DC}comment' else node.tag
        datatype = fields.get(name)
        if datatype is None:
            issues.append(('unsupported-field-or-version', f'Unsupported field {node.tag}'))
            continue
        attributes = {
            'localizedText': {'lang'}, 'atomicURL': {f'{DC}uri'},
        }.get(datatype, set())
        if node.attrib.keys() - attributes or (len(node) and datatype != 'resourceArray'):
            issues.append(('unsupported-field-or-version', f'Unexpected XML structure in {name}'))
            continue
        if datatype != 'localizedText':
            if name in seen:
                issues.append(('missing-or-invalid-value', f'Repeated field {name}'))
                continue
            seen.add(name)
        try:
            if datatype == 'localizedText':
                language = node.get('lang', '')
                if not LANGUAGE.fullmatch(language):
                    raise ValueError('invalid language tag')
                translations = values.setdefault(name, {})
                if language.lower() in (key.lower() for key in translations):
                    raise ValueError('repeated translation')
                translations[language] = node.text or ''
            elif datatype == 'atomicURL':
                uri = node.get(f'{DC}uri')
                if uri and not (node.text and node.text.strip()):
                    values[name] = uri
                elif node.attrib or (node.text and node.text.strip()):
                    raise ValueError('expected a URI reference')
            elif datatype == 'resourceArray':
                targets = []
                ordered = name in ORDERED
                attributes = {f'{DC}uri', 'order'} if ordered else {f'{DC}uri'}
                for child in node:
                    uri = child.get(f'{DC}uri')
                    if (
                        not uri or child.tag != TARGETS[name] or len(child)
                        or child.attrib.keys() != attributes or (child.text and child.text.strip())
                        or (child.tail and child.tail.strip())
                    ):
                        raise ValueError('invalid relationship entry')
                    targets.append({'target': uri, 'order': parse_value(child.attrib['order'], 'integer')}
                                   if ordered else uri)
                if node.text and node.text.strip():
                    raise ValueError('unexpected text in a relationship list')
                values[name] = sorted(targets, key=lambda item: item['order']) if ordered else sorted(set(targets))
            elif name == 'template':
                values[name] = node.text or ''
            elif node.text and node.text.strip():
                values[name] = parse_value(node.text, datatype)
        except ValueError as exc:
            issues.append(('missing-or-invalid-value', f'{name}: {exc}'))
    for name, default in DEFAULTS.get(occurrence.kind, {}).items():
        if name not in values and not any(message.startswith(f'{name}:') for _, message in issues):
            values[name] = default
            applied[name] = default
    for name in REQUIRED.get(occurrence.kind, ()):
        if name not in values:
            issues.append(('missing-or-invalid-value', f'Required field {name} is absent or invalid'))
    return values, applied, issues


def derived_attributes(definitions):
    """Derive paths through unique Attribute definitions, guarding against cycles."""
    for uri, variants in definitions.items():
        for definition_id, (kind, values) in variants.items():
            if kind != 'attribute':
                continue
            keys = [values['key']]
            visited = {uri}
            current = values
            while parent := current.get('parent'):
                available = definitions.get(parent, {})
                if parent in visited or len(available) != 1:
                    break
                parent_kind, current = next(iter(available.values()))
                if parent_kind != 'attribute':
                    break
                keys.append(current['key'])
                visited.add(parent)
            else:
                path = '/'.join(reversed(keys))
                derived_uri = values['uri_prefix'].rstrip('/') + '/domain/' + path.lstrip('/')
                yield uri, definition_id, derived_uri


def version_supported(source):
    for version in (source.version, source.required_version):
        if version is not None and (
            not VERSION.fullmatch(version) or tuple(map(int, version.split('.'))) > (2, 5, 2)
        ):
            return False
    return source.version is None or int(source.version.split('.')[0]) == 2


def build_graph(
    sources, *, namespace, revision, source_root='.', bundle='selection', base=DEFAULT_BASE,
    credits=None, credit_problems=(), history=None,
):
    parsed = urlsplit(base)
    if parsed.scheme not in {'http', 'https'} or not parsed.hostname or parsed.query or parsed.fragment:
        raise ValueError('The publication namespace must be an HTTP(S) URL without a query or fragment')
    base = base.rstrip('/') + '/'
    resources = {}
    diagnostics = []
    definitions = defaultdict(dict)
    occurrences = defaultdict(list)
    kinds = defaultdict(set)
    referenced_uris = set()
    links = []
    files = []
    credits = credits or {}
    history = history or {}

    def subject(category, value):
        return f'{base}{category}/{fingerprint(value)}'

    def identity(uri):
        return subject('identity', uri)

    def diagnostic(code, message, related, *, severity='warning', details=None):
        entry = {
            'code': code, 'severity': severity, 'message': message,
            'related': sorted(set(related)), 'details': details or {},
        }
        diagnostics.append(entry)
        identifier = subject('diagnostic', entry)
        resources[identifier] = resource(identifier, 'Diagnostic', **entry)

    def commit_subject(commit):
        identifier = subject('git-attribution', [namespace, commit.sha])
        if identifier not in resources:
            resources[identifier] = resource(
                identifier, 'GitAttribution', sourceNamespace=namespace, commitSha=commit.sha,
                commitDate=commit.date, gitAuthor=commit.author, gitCoAuthors=list(commit.co_authors),
            )
        return identifier

    for source in sources:
        file_id = subject('source', [namespace, revision, source_root, source.path, source.digest])
        files.append(file_id)
        resources[file_id] = resource(
            file_id, 'SourceFile', sourceNamespace=namespace, revision=revision, sourceRoot=source_root,
            relativePath=source.path,
            sha256=source.digest, xmlVersion=source.version, requiredVersion=source.required_version,
            gitHistoryIncomplete=True if source.history_gaps else None,
        )
        for gap in source.history_gaps:
            diagnostic(
                'git-history-gap', 'Historical XML could not be parsed in catalog history',
                [file_id], details=gap,
            )
        if source.problem:
            code, message = source.problem
            diagnostic(code, message, [file_id], severity='error')
        supported_version = version_supported(source)
        if not source.problem and not supported_version:
            diagnostic(
                'unsupported-field-or-version', 'Unsupported version on the RDMO root', [file_id],
                severity='error', details={'version': source.version, 'required': source.required_version},
            )
        for occurrence in source.occurrences:
            uri, kind = occurrence.uri, occurrence.kind
            raw = source_tree(occurrence.node)
            raw_fp = fingerprint(raw)
            occurrence_id = subject('occurrence', [file_id, occurrence.ordinal])
            definition_id = None
            applied = {}
            if uri:
                kinds[uri].add(kind)
                occurrences[uri].append((occurrence_id, raw_fp))
            if not uri:
                diagnostic('missing-or-invalid-value', 'Declaration has no dc:uri', [occurrence_id], severity='error')
            elif kind not in FIELDS or (
                source.version is None and source.required_version is None and kind != 'attribute'
            ):
                diagnostic(
                    'unsupported-field-or-version', f'No mapping for {kind} in this XML version',
                    [file_id, occurrence_id, identity(uri)],
                )
            elif supported_version:
                values, applied, issues = normalize(occurrence)
                for code, message in issues:
                    diagnostic(code, message, [occurrence_id, identity(uri)])
                if not issues:
                    semantic_fp = fingerprint([uri, kind, NORMALIZER, values])
                    definition_id = subject('definition', semantic_fp)
                    if definition_id not in definitions[uri]:
                        definitions[uri][definition_id] = (kind, values)
                        mapped = values.copy()
                        for name in values.keys() & TARGETS.keys():
                            if name in ORDERED:
                                mapped[name] = []
                                for index, entry in enumerate(values[name]):
                                    target, order = entry['target'], entry['order']
                                    link_id = subject('ordered-reference', [definition_id, name, index])
                                    resources[link_id] = resource(
                                        link_id, 'OrderedReference', target=identity(target),
                                        relationship=name, order=order,
                                    )
                                    mapped[name].append(link_id)
                                    referenced_uris.add(target)
                                    links.append((definition_id, name, target))
                                if len({entry['order'] for entry in values[name]}) < len(values[name]):
                                    diagnostic(
                                        'ambiguous-order', f'{name} has equal order values within one relationship',
                                        [definition_id, identity(uri)],
                                    )
                                continue
                            targets = values[name] if isinstance(values[name], list) else [values[name]]
                            for target in targets:
                                referenced_uris.add(target)
                                links.append((definition_id, name, target))
                            mapped[name] = (
                                [identity(target) for target in targets]
                                if isinstance(values[name], list) else identity(targets[0])
                            )
                        resources[definition_id] = resource(
                            definition_id, class_name(kind), identity=identity(uri),
                            semanticFingerprint=semantic_fp, normalizer=NORMALIZER, **mapped,
                        )
            key = (source.path, kind, uri)
            names, creator_source, malformed = declared_creators(occurrence, credits.get(key))
            if malformed:
                diagnostic(
                    'invalid-creator-credit', 'Expected a name in a plain dc:creator tag',
                    [occurrence_id, identity(uri)] if uri else [occurrence_id], details={'count': malformed},
                )
            first, edits = history.get(key, (None, ()))
            resources[occurrence_id] = resource(
                occurrence_id, 'SourceOccurrence', sourceFile=file_id, ordinal=occurrence.ordinal, kind=kind,
                identity=identity(uri) if uri else None, rawFingerprint=raw_fp, sourceTree=raw,
                definition=definition_id, appliedDefaults=applied,
                declaredCreators=names, creatorSource=creator_source,
                firstRecorded=commit_subject(first) if first else None,
                gitChanges=[commit_subject(edit) for edit in edits] if edits else None,
            )

    for uri in sorted(referenced_uris | kinds.keys()):
        identifier = identity(uri)
        available = definitions.get(uri, {})
        resources[identifier] = resource(
            identifier, 'ElementIdentity', rdmoUri=uri, observedKinds=sorted(kinds[uri]),
            definitions=sorted(available),
        )
        observed = occurrences[uri]
        related = [identifier, *available, *(item[0] for item in observed)]
        counts = Counter(raw_fp for _, raw_fp in observed)
        if any(count > 1 for count in counts.values()):
            diagnostic('duplicate-identical', 'The same source variant occurs more than once', related, severity='info')
        if len(counts) > 1:
            diagnostic('source-variant', 'Multiple source variants occur', related, severity='info')
        if len(kinds[uri]) > 1:
            diagnostic('conflicting-type', 'Multiple element types declare this URI', related, severity='error')
        if len(available) > 1:
            fields = defaultdict(set)
            for _, values in available.values():
                for name, value in values.items():
                    fields[name].add(fingerprint(value))
            changed = [
                name for name, values in sorted(fields.items())
                if len(values) > 1 or any(name not in data for _, data in available.values())
            ]
            diagnostic('conflicting-definition', 'Multiple normalized definitions occur', related,
                       details={'changedFields': changed})

    derived = defaultdict(dict)
    for uri, definition_id, derived_uri in derived_attributes(definitions):
        derived[derived_uri].setdefault(uri, []).append(definition_id)
        if derived_uri != uri:
            diagnostic('derived-uri-differs', 'RDMO would derive a different Attribute URI',
                       [identity(uri), definition_id], details={'derivedUri': derived_uri})
    for derived_uri, identities in derived.items():
        if len(identities) > 1:
            related = [identifier for uri, defs in identities.items() for identifier in [identity(uri), *defs]]
            diagnostic('derived-uri-collision', 'Distinct declared Attributes derive the same URI',
                       related, details={'derivedUri': derived_uri})

    for definition_id, name, target in links:
        available = definitions.get(target, {})
        expected = TARGETS[name]
        related = [definition_id, identity(target)]
        if kinds[target] and kinds[target] != {expected}:
            diagnostic('reference-kind-mismatch', f'{name} expects {expected}', related, severity='error')
        if not available:
            diagnostic('unresolved-reference', f'{name} has no normalized target definition in the bundle', related)
        elif len(available) > 1:
            diagnostic('ambiguous-reference', f'{name} has competing target definitions in the bundle', related)

    bundle_id = subject('bundle', [bundle, sorted(files)])
    resources[bundle_id] = resource(bundle_id, 'ContentBundle', bundleName=bundle, sourceFiles=sorted(files))
    for problem in credit_problems:
        diagnostic(
            'invalid-creator-credit', f'Malformed creator credit in terms-attribution.json. {problem["reason"]}',
            [bundle_id], details=problem,
        )
    return sorted(resources.values(), key=lambda item: item['@id']), sorted(diagnostics, key=fingerprint)


def read_graph(graph):
    """Decode property shortnames for consumers of the serialized graph."""
    fields = {property_id(name): name for mapping in FIELDS.values() for name in mapping}
    return [
        {fields.get(key, key.rsplit('/', 1)[-1]): value for key, value in item.items()}
        for item in graph
    ]
