"""Read RDMO exports before grouping anything by URI."""

import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree.ElementTree import Element, ParseError

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

DC = '{http://purl.org/dc/elements/1.1/}'
CREATOR = f'{DC}creator'
FIXTURES = Path('../rdmo/testing/xml/elements')
FIXTURE_GROUPS = {
    'small': ('attributes.xml', 'questionsets.xml', 'question.xml'),
    'baseline': ('attributes.xml', 'conditions.xml', 'optionsets.xml', 'catalogs.xml', 'tasks.xml', 'views.xml'),
    'overlap': (
        'catalog.xml', 'catalogs.xml', 'pages.xml', 'question-error.xml', 'question.xml',
        'questions.xml', 'questionsets.xml', 'sections.xml',
        'updated-and-changed/catalog-1.xml', 'updated-and-changed/optionsets-1.xml',
    ),
    'legacy': ('attributes-non-unique-path.xml', 'legacy'),
    'negative': ('error.xml', 'error-version.xml', 'error-version-required.xml', 'project.xml'),
}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def source_tree(node):
    """Keep lexical values, attributes and element order, omitting layout whitespace."""
    children = list(node)
    text = node.text if not children or (node.text and node.text.strip()) else None
    return {
        'tag': node.tag,
        'attributes': node.attrib,
        'text': text,
        'children': [
            {'node': source_tree(child), 'tail': child.tail if child.tail and child.tail.strip() else None}
            for child in children
        ],
    }


@dataclass
class SourceFile:
    path: str
    digest: str | None = None
    version: str | None = None
    required_version: str | None = None
    occurrences: list = field(default_factory=list)
    problem: tuple[str, str] | None = None
    history_gaps: list[dict] = field(default_factory=list)


@dataclass
class Occurrence:
    ordinal: int
    node: Element

    @property
    def uri(self):
        return self.node.get(f'{DC}uri')

    @property
    def kind(self):
        return self.node.tag


def selected_paths(root, names=()):
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError('The source root must be a directory')
    paths = set()
    for name in names or ('.',):
        relative = Path(name)
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError(f'Input must be relative to the source root: {name}')
        candidate = (root / relative).resolve(strict=True)
        if not candidate.is_relative_to(root):
            raise ValueError(f'Input escapes the source root: {name}')
        files = candidate.rglob('*.xml') if candidate.is_dir() else (candidate,)
        for path in files:
            if not path.is_file() or path.suffix != '.xml' or not path.resolve().is_relative_to(root):
                raise ValueError(f'Expected an XML file inside the source root: {path.name}')
            paths.add(path.relative_to(root))
    return sorted(paths)


def parse_source(path, data):
    source = SourceFile(path, hashlib.sha256(data).hexdigest())
    try:
        xml = ElementTree.fromstring(data, forbid_dtd=True, forbid_entities=True, forbid_external=True)
        source.version = xml.get('version')
        source.required_version = xml.get('required')
        if xml.tag != 'rdmo':
            source.problem = ('unsupported-field-or-version', f'Expected rdmo root, got {xml.tag}')
        else:
            source.occurrences = [Occurrence(ordinal, node) for ordinal, node in enumerate(xml, start=1)]
    except (ParseError, DefusedXmlException, LookupError, ValueError) as exc:
        source.problem = ('parse-error', str(exc))
    return source


def read_sources(root, names=()):
    for relative in selected_paths(root, names):
        try:
            yield parse_source(relative.as_posix(), (root / relative).read_bytes())
        except OSError as exc:
            # OSError messages can contain absolute machine-specific paths.
            yield SourceFile(relative.as_posix(), problem=('parse-error', exc.strerror))


def audit(sources):
    files = []
    grouped = defaultdict(list)
    for source in sources:
        kinds = Counter(occ.kind for occ in source.occurrences)
        files.append({
            'path': source.path, 'sha256': source.digest, 'xml_version': source.version,
            'required_version': source.required_version, 'counts': dict(kinds), 'problem': source.problem,
        })
        for occurrence in source.occurrences:
            if occurrence.uri:
                grouped[occurrence.uri].append({
                    'file': source.path, 'ordinal': occurrence.ordinal, 'kind': occurrence.kind,
                    'rawFingerprint': fingerprint(source_tree(occurrence.node)),
                })
    return {
        'files': files,
        'counts': {
            'files': len(files), 'identities': len(grouped),
            'occurrences': sum(len(source.occurrences) for source in sources),
            'repeatedUris': sum(len(items) > 1 for items in grouped.values()),
            'rawVariants': sum(len({item['rawFingerprint'] for item in items}) for items in grouped.values()),
        },
        'repeated': {uri: items for uri, items in grouped.items() if len(items) > 1},
    }
