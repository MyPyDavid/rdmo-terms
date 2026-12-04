"""Reviewed portable fields and stable HTTP identifiers for the static ontology."""

import re

CORE = 'https://atomicdata.dev/'
IS_A = CORE + 'properties/isA'
SCHEMA = 'https://rdmorganiser.github.io/terms/atomic/schema/v1/'
NORMALIZER = 'rdmo-xml-v1'
DEFAULT_BASE = 'https://rdmorganiser.github.io/terms/atomic/'

# Field names follow the XML. Atomic shortnames are generated from these keys.
COMMON = {'uri_prefix': 'uri', 'uri_path': 'string', 'comment': 'string'}
CONTAINER = {
    'attribute': 'atomicURL', 'is_collection': 'boolean', 'title': 'localizedText',
    'help': 'localizedText', 'verbose_name': 'localizedText', 'verbose_name_plural': 'localizedText',
    'questionsets': 'resourceArray', 'questions': 'resourceArray', 'conditions': 'resourceArray',
}
FIELDS = {
    'attribute': {
        'uri_prefix': 'uri', 'comment': 'string', 'key': 'string', 'path': 'string', 'parent': 'atomicURL',
    },
    'question': COMMON | {
        'attribute': 'atomicURL', 'is_collection': 'boolean', 'is_optional': 'boolean',
        'help': 'localizedText', 'text': 'localizedText', 'default_text': 'localizedText',
        'verbose_name': 'localizedText', 'verbose_name_plural': 'localizedText',
        'default_option': 'atomicURL', 'default_external_id': 'string', 'widget_type': 'string',
        'value_type': 'string', 'minimum': 'float', 'maximum': 'float', 'step': 'float', 'unit': 'string',
        'width': 'integer', 'optionsets': 'resourceArray', 'conditions': 'resourceArray',
    },
    'questionset': COMMON | CONTAINER,
    'page': COMMON | CONTAINER | {'short_title': 'localizedText'},
    'catalog': COMMON | {
        'order': 'integer', 'title': 'localizedText', 'help': 'localizedText', 'sections': 'resourceArray',
    },
    'section': COMMON | {'title': 'localizedText', 'short_title': 'localizedText', 'pages': 'resourceArray'},
    'optionset': COMMON | {
        'provider_key': 'string', 'options': 'resourceArray', 'conditions': 'resourceArray',
    },
    'option': COMMON | {
        'text': 'localizedText', 'help': 'localizedText', 'additional_input': 'string',
        'default_text': 'localizedText', 'view_text': 'localizedText',
    },
    'condition': COMMON | {
        'source': 'atomicURL', 'relation': 'string', 'target_text': 'string', 'target_option': 'atomicURL',
    },
    'task': COMMON | {
        'title': 'localizedText', 'text': 'localizedText', 'start_attribute': 'atomicURL',
        'end_attribute': 'atomicURL', 'days_before': 'integer', 'days_after': 'integer',
        'conditions': 'resourceArray', 'catalogs': 'resourceArray', 'order': 'integer',
    },
    'view': COMMON | {
        'title': 'localizedText', 'help': 'localizedText', 'catalogs': 'resourceArray',
        'template': 'string', 'order': 'integer',
    },
}
TARGETS = {
    'parent': 'attribute', 'attribute': 'attribute', 'default_option': 'option',
    'optionsets': 'optionset', 'conditions': 'condition', 'questionsets': 'questionset', 'questions': 'question',
    'sections': 'section', 'pages': 'page', 'options': 'option', 'source': 'attribute',
    'target_option': 'option', 'start_attribute': 'attribute', 'end_attribute': 'attribute', 'catalogs': 'catalog',
}
ORDERED = {'sections', 'pages', 'questions', 'questionsets', 'options'}
REQUIRED = {'attribute': ('uri_prefix', 'key'), 'question': ('value_type',)}

DEFINITION = {'identity': 'atomicURL', 'semanticFingerprint': 'string', 'normalizer': 'string'}
TERMS = {
    'ElementIdentity': {'rdmoUri': 'uri', 'observedKinds': 'json', 'definitions': 'resourceArray'},
    'SourceFile': {
        'sourceNamespace': 'string', 'revision': 'string', 'sourceRoot': 'string',
        'relativePath': 'string', 'sha256': 'string',
        'xmlVersion': 'string', 'requiredVersion': 'string', 'gitHistoryIncomplete': 'boolean',
    },
    'SourceOccurrence': {
        'sourceFile': 'atomicURL', 'identity': 'atomicURL', 'ordinal': 'integer', 'kind': 'string',
        'rawFingerprint': 'string', 'sourceTree': 'json', 'definition': 'atomicURL', 'appliedDefaults': 'json',
        'declaredCreators': 'json', 'creatorSource': 'string',
        'firstRecorded': 'atomicURL', 'gitChanges': 'resourceArray',
    },
    'GitAttribution': {
        'sourceNamespace': 'string', 'commitSha': 'string', 'commitDate': 'string',
        'gitAuthor': 'string', 'gitCoAuthors': 'json',
    },
    'Diagnostic': {
        'code': 'string', 'severity': 'string', 'message': 'string', 'related': 'resourceArray', 'details': 'json',
    },
    'ContentBundle': {'bundleName': 'string', 'sourceFiles': 'resourceArray'},
    'OrderedReference': {'target': 'atomicURL', 'relationship': 'string', 'order': 'integer'},
}
TERMS_REQUIRED = {
    'ElementIdentity': ('rdmoUri', 'observedKinds', 'definitions'),
    'SourceFile': ('sourceNamespace', 'revision', 'sourceRoot', 'relativePath'),
    'SourceOccurrence': ('sourceFile', 'ordinal', 'kind', 'rawFingerprint', 'sourceTree', 'appliedDefaults'),
    'GitAttribution': ('sourceNamespace', 'commitSha', 'commitDate', 'gitCoAuthors'),
    'Diagnostic': ('code', 'severity', 'message', 'related', 'details'),
    'ContentBundle': ('bundleName', 'sourceFiles'),
    'OrderedReference': ('target', 'relationship', 'order'),
}


def property_id(name):
    parts = name.split('_')
    return SCHEMA + 'properties/' + parts[0] + ''.join(part.title() for part in parts[1:])


def class_name(kind):
    return {'questionset': 'QuestionSet', 'optionset': 'OptionSet'}.get(kind, kind.title())


def class_id(name):
    return SCHEMA + 'classes/' + name


def shortname(name):
    return re.sub(r'(?<=[a-z0-9])(?=[A-Z])', '-', name).replace('_', '-').lower()


def resource(subject, class_shortname, **values):
    return {'@id': subject, IS_A: [class_id(class_shortname)]} | {
        property_id(field): value for field, value in values.items() if value is not None
    }


def ontology():
    core_property = CORE + 'properties/'
    class_fields = TERMS | {class_name(kind): DEFINITION | fields for kind, fields in FIELDS.items()}
    properties = {name: datatype for fields in class_fields.values() for name, datatype in fields.items()}
    prop_resources = [{
        '@id': property_id(name), IS_A: [CORE + 'classes/Property'],
        core_property + 'shortname': shortname(name),
        core_property + 'description': f'RDMO Terms field {name}.',
        core_property + 'datatype': CORE + 'datatypes/' + datatype,
    } for name, datatype in sorted(properties.items())]
    class_resources = []
    for name, fields in sorted(class_fields.items()):
        required = (
            set(TERMS_REQUIRED[name]) if name in TERMS else DEFINITION.keys() | set(REQUIRED.get(name.lower(), ()))
        )
        class_resources.append({
            '@id': class_id(name), IS_A: [CORE + 'classes/Class'],
            core_property + 'shortname': shortname(name),
            core_property + 'description': f'RDMO Terms {name}.',
            core_property + 'requires': [property_id(field) for field in sorted(required)],
            core_property + 'recommends': [property_id(field) for field in sorted(fields.keys() - required)],
        })
    return prop_resources + class_resources


def portable_schema(definitions, required=None):
    types = {
        'uri': {'type': 'string', 'format': 'uri'},
        'atomicURL': {'type': 'string', 'format': 'uri'},
        'resourceArray': {'type': 'array', 'items': {'type': 'string', 'format': 'uri'}},
        'integer': {'type': 'integer'}, 'float': {'type': 'number'},
        'localizedText': {'type': 'object', 'additionalProperties': {'type': 'string'}},
        'boolean': {'type': 'boolean'}, 'string': {'type': 'string'}, 'json': {},
    }
    return {
        '$schema': 'https://json-schema.org/draft/2020-12/schema',
        '$defs': {
            name: {
                'type': 'object', 'additionalProperties': False,
                'properties': {
                    key: {
                        'type': 'array', 'items': {
                            'type': 'object', 'additionalProperties': False, 'required': ['target', 'order'],
                            'properties': {'target': types['uri'], 'order': types['integer']},
                        },
                    } if key in ORDERED else types[datatype]
                    for key, datatype in fields.items()
                },
                'required': list((required or {}).get(name, ())),
            }
            for name, fields in definitions.items()
        },
    }
