"""Report which parts of the portable projection RDMO exposes as model metadata."""

import json

import django

from terms.content.schema import FIELDS


def main():
    django.setup()
    from rdmo.domain.imports import import_helper_attribute
    from rdmo.questions.imports import import_helper_question

    report = {}
    for kind, helper in (('attribute', import_helper_attribute), ('question', import_helper_question)):
        model = helper.model
        fields = {field.name: field for field in model._meta.get_fields()}
        report[kind] = {
            'portable_fields': {
                name: {'atomic': dtype, 'django': fields[name].get_internal_type() if name in fields else None}
                for name, dtype in FIELDS[kind].items()
            },
            'language_fields': helper.lang_fields,
            'foreign_fields': helper.foreign_fields,
            'extra_fields': {field.field_name: field.value for field in helper.extra_fields},
            'many_to_many': helper.m2m_instance_fields,
            'through_fields': [field.field_name for field in helper.m2m_through_instance_fields],
        }
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
