"""Experimental XML projection for an explicitly selected, dependency-closed bundle."""

from xml.etree import ElementTree as ET

from .graph import read_graph
from .schema import FIELDS, ORDERED, TARGETS, class_id, class_name
from .source import DC
from .validation import validate_links


def export_definitions(graph, selected):
    validate_links(graph)
    resources = {resource['@id']: resource for resource in read_graph(graph)}
    classes = {class_id(class_name(kind)): kind for kind in FIELDS}
    definitions = {}
    for subject in sorted(selected):
        definition = resources[subject]
        kind, = (classes[cls] for cls in definition['isA'] if cls in classes)
        identity = definition['identity']
        if identity in definitions:
            raise ValueError(f'Select a single definition for {resources[identity]["rdmoUri"]}')
        definitions[identity] = (kind, definition)

    def target_uri(field, identity):
        if identity not in definitions or definitions[identity][0] != TARGETS[field]:
            raise ValueError(f'Missing {TARGETS[field]} definition for {resources[identity]["rdmoUri"]}')
        return resources[identity]['rdmoUri']

    root = ET.Element('rdmo', version='2.5.2')
    for identity, (kind, definition) in sorted(definitions.items(), key=lambda row: resources[row[0]]['rdmoUri']):
        element = ET.SubElement(root, kind, {f'{DC}uri': resources[identity]['rdmoUri']})
        for field, datatype in FIELDS[kind].items():
            if field not in definition:
                continue
            val = definition[field]
            if datatype == 'localizedText':
                for language, text in sorted(val.items()):
                    ET.SubElement(element, field, lang=language).text = text
            elif datatype == 'resourceArray':
                group = ET.SubElement(element, field)
                for target in val:
                    if field in ORDERED:
                        link = resources[target]
                        attrs = {f'{DC}uri': target_uri(field, link['target']), 'order': str(link['order'])}
                    else:
                        attrs = {f'{DC}uri': target_uri(field, target)}
                    ET.SubElement(group, TARGETS[field], attrs)
            elif datatype == 'atomicURL':
                ET.SubElement(element, field, {f'{DC}uri': target_uri(field, val)})
            else:
                ET.SubElement(element, f'{DC}comment' if field == 'comment' else field).text = str(val)
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)
