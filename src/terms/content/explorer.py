"""Queries and static views over the JSON-AD artifact."""

import json
from collections import defaultdict
from urllib.parse import quote

from jinja2 import Environment

from .attribution import COMMIT_SHA, SIDECAR
from .catalog_scope import catalog_views
from .graph import read_graph
from .schema import FIELDS, ORDERED, TARGETS, class_id, class_name
from .source import fingerprint

ENV = Environment(autoescape=True)
PAGE = ENV.from_string("""
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{{ title }}{% if title != 'RDMO Terms' %} · RDMO Terms{% endif %}</title>
  <link rel="stylesheet" href="{{ asset_root }}explorer.css">
</head>
<body>
<a class="skip" href="#content">Skip to content</a>
<header><div class="shell masthead">
  <a class="brand" href="{{ collection_home }}">RDMO Terms</a>
  {% if home %}
    <nav aria-label="Breadcrumb"><a href="{{ home }}">{{ collection_title }}</a></nav>
  {% elif collection_links %}
    <nav aria-label="Collections">
      {% for label, href in collection_links %}<a href="{{ href }}">{{ label }}</a>{% endfor %}
    </nav>
  {% endif %}
</div></header>
<main id="content" class="shell" tabindex="-1">
{% if index is defined %}
  <div class="page-header">
    <h1>{{ title }}</h1>
    {% if scope %}
      <p class="muted">Definitions and references observed in one XML export.</p>
      <p class="path">{{ scope.source }}</p>
      <p><a href="{{ scope.root_path }}">Open catalog hierarchy</a></p>
    {% endif %}
    <nav class="data-links" aria-label="Data and diagnostics">
      {% if not scope %}<a href="diagnostics.html">Diagnostics ({{ diagnostic_count }})</a>{% endif %}
      <a href="{{ asset_root }}resources.jsonad.json">Download graph</a>
      <a href="{{ asset_root }}schema/ontology.jsonad.json">Atomic ontology</a>
      <a href="{{ asset_root }}schema/rdmo-content.schema.json">RDMO schema</a>
      <a href="{{ asset_root }}schema/terms.schema.json">Terms schema</a>
    </nav>
  </div>
  <section class="panel search-panel" aria-labelledby="search-title">
    <h2 id="search-title">Search the collection</h2>
    <label for="search-mode">Search mode</label>
    <select id="search-mode">
      <option value="fields">Attributes</option><option value="people">People</option>
    </select>
    <label id="phrase-label" for="phrase">Attribute fields and Question wording</label>
    <input id="phrase" type="search" placeholder="For example, project acronym">
    <p id="search-status" class="muted" role="status" hidden></p>
    <ol id="results" class="results"></ol>
  </section>
  {% if catalogs %}
    <section aria-labelledby="catalog-heading">
      <h2 id="catalog-heading">Browse by catalog export</h2>
      <ul class="cards">{% for row in catalogs %}
        <li><a href="{{ row.path }}">{{ row.title }}</a><span class="path">{{ row.source }}</span></li>
      {% endfor %}</ul>
    </section>
  {% endif %}
  <section aria-labelledby="resource-heading">
    <div class="section-header"><h2 id="resource-heading">Resource identities</h2>
      <div class="filters">
        <label>Element type
          <select id="kind-filter"><option value="">All types</option>
            {% for kind in kinds %}<option value="{{ kind }}">{{ kind | title }}</option>{% endfor %}
            <option value="reference">Referenced identities</option>
          </select>
        </label>
        <label>Definition status
          <select id="state-filter"><option value="">Any status</option>
            <option value="resolved">One definition</option><option value="ambiguous">Competing definitions</option>
            <option value="unresolved">No definition</option>
          </select>
        </label>
      </div>
    </div>
    <p class="muted" id="identity-count" role="status">{{ index | length }} identities</p>
    <ul class="directory" id="resource-list">{% for item in index %}
      <li data-kinds="{{ item.kinds | join(' ') }}" data-state="{{ item.state }}">
        <a href="{{ item.path }}">{{ item.uri }}</a>
        <span class="tag{% if item.conflict %} caution{% endif %}">
          {{ 'Competing definitions' if item.conflict else item.kind }}
        </span>
      </li>
    {% endfor %}</ul>
  </section>
  <script src="search.js" defer></script>
{% elif detail is defined %}
  <div class="page-header">
    <p class="tag">{{ detail.kind }}</p><h1>{{ title }}</h1>
    {% if scope %}
      <p class="muted">Catalog export · {{ scope.title }}</p>
      <a href="{{ scope.global_identity }}">View this identity in the full collection</a>
    {% endif %}
    <dl class="stats">
      <div><dt>Source occurrences</dt><dd>{{ detail.source_count }}</dd></div>
      <div><dt>Source variants</dt><dd>{{ detail.raw_count }}</dd></div>
      <div><dt>Normalized definitions</dt><dd>{{ detail.variants | length }}</dd></div>
      <div><dt>Unnormalized</dt><dd>{{ detail.unnormalized_count }}</dd></div>
    </dl>
  </div>
  {% if detail.conflict %}
    <p class="warning">Competing definitions.
    {%- if detail.changed %} Changed fields: {{ detail.changed | join(', ') }}.{% endif %}</p>
  {% elif not detail.variants %}
    <p class="warning">No normalized definition in this {{ 'export' if scope else 'collection' }}.</p>
  {% endif %}
  {% if detail.attribution %}
    <section class="panel attribution"><h2>Attribution</h2>
      <dl>{% for role, credits in detail.attribution.items() %}
        <dt>{{ role }}</dt>
        <dd>{% for name, anchor in credits.items() %}
          <a href="#{{ anchor }}">{{ name }}</a>{% if not loop.last %}, {% endif %}
        {% endfor %}</dd>
      {% endfor %}</dl>
    </section>
  {% endif %}
  {% if detail.catalogs %}
    <section aria-labelledby="views-heading">
      <h2 id="views-heading">View in a catalog export</h2>
      <ul class="cards">{% for row in detail.catalogs %}
        <li><a href="{{ row.path }}">{{ row.title }}</a><span class="path">{{ row.source }}</span></li>
      {% endfor %}</ul>
    </section>
  {% endif %}
  {% for variant in detail.variants %}
    <section class="panel definition"><h2 id="{{ variant.id }}">Definition {{ loop.index }}</h2>
      {% if scope %}<p class="path">{{ scope.source }}</p>{% endif %}
      {% if variant.wording %}
        <dl class="wording">{% for lang, text in variant.wording.items() %}
          <div><dt>{{ lang }}</dt><dd lang="{{ lang }}">{{ text }}</dd></div>
        {% endfor %}</dl>
      {% endif %}
      {% if variant.links %}<h3>Declared links</h3><ul class="directory">{% for link in variant.links %}
        <li>
          <div><a href="{{ link.path }}">{{ link.uri }}</a>
          <div class="muted">{{ link.field }}{% if link.order is not none %} · order {{ link.order }}{% endif %}</div>
          </div>
          <span class="tag{% if link.state != 'resolved' %} caution{% endif %}">{{ link.status }}</span>
        </li>
      {% endfor %}</ul>{% endif %}
      {% if variant.fields %}
        <details><summary>Definition fields</summary>
          <dl class="fields">{% for field, value in variant.fields %}
            <div><dt>{{ field }}</dt><dd><pre>{{ value }}</pre></dd></div>
          {% endfor %}</dl>
        </details>
      {% endif %}
    </section>
  {% endfor %}
  {% if detail.usages %}<section><h2>Referenced by</h2>
    <ul class="usages">{% for usage in detail.usages %}
      <li><a href="{{ usage.path }}">{{ usage.uri }}</a> <span class="tag">{{ usage.field }}</span>
      {% for lang, text in usage.text.items() %}<p lang="{{ lang }}"><b>{{ lang }}</b> {{ text }}</p>{% endfor %}
      {% if usage.context %}<p class="muted">
        {% if scope %}Questionnaire context in this export{% else %}
        Observed questionnaire context across this collection{% endif %}
      </p><ul>{% for item in usage.context %}<li><a href="{{ item.path }}">{{ item.uri }}</a></li>{% endfor %}</ul>
      {% endif %}</li>
    {% endfor %}</ul>
  </section>{% endif %}
  {% if detail.diagnostics %}
    <section><h2>Diagnostics</h2>
    <ul>{% for diagnostic in detail.diagnostics %}
      <li><strong>{{ diagnostic.code }}</strong> · {{ diagnostic.message }}</li>
    {% endfor %}</ul></section>
  {% endif %}
  <section><h2>Source occurrences</h2>
  <ul class="sources">{% for item in detail.occurrences %}
    <li><details><summary>{{ item.file }} · element {{ item.ordinal }}
    {% if item.definition %} · <a href="#{{ item.definition }}">definition</a>{% endif %}</summary>
    <p>{{ item.namespace }} · {{ item.revision }} ·
    {{ 'XML version ' + item.version if item.version else 'Unversioned XML' }} · SHA-256 {{ item.digest }}</p>
    {% if item.xml_url %}<p><a href="{{ item.xml_url }}">View supporting XML at this revision</a></p>{% endif %}
    {% if item.creators or item.commits %}
    <div id="{{ item.credit_anchor }}">
      {% if item.creators %}<h3>Declared creators</h3>
        <p>{{ item.creators | join(', ') }} ·
        {% if item.creator_source == 'xml' %}<a href="#{{ item.evidence_anchor }}">dc:creator in the XML evidence</a>
        {% elif item.sidecar_url %}<a href="{{ item.sidecar_url }}">{{ item.creator_source }}</a>
        {% else %}{{ item.creator_source }}{% endif %}</p>
      {% endif %}
      {% if item.commits %}<h3>Catalog history</h3><ul>
        {% for commit in item.commits %}
        <li>{{ 'First recorded in Git' if loop.first else 'Content change' }} ·
          {% if commit.url %}<a href="{{ commit.url }}">{{ commit.sha }}</a>{% else %}{{ commit.sha }}{% endif %}
          · <time datetime="{{ commit.date }}">{{ commit.date[:10] }}</time>
          {% if commit.author %} · {{ commit.author }}{% endif %}
          {% if commit.co_authors %} · Co-authored by {{ commit.co_authors | join(', ') }}{% endif %}
        </li>
        {% endfor %}
      </ul>{% endif %}
    </div>{% endif %}
    {% if item.history_incomplete %}
      <p class="muted">Catalog history has gaps where historical XML could not be parsed.</p>
    {% endif %}
    {% if item.defaults %}<p>Applied defaults: {{ item.defaults }}</p>{% endif %}
    <pre id="{{ item.evidence_anchor }}">{{ item.evidence }}</pre></details></li>
  {% else %}<li>No declarations in this {{ 'export' if scope else 'collection' }}.</li>{% endfor %}</ul></section>
{% else %}
  <h1>{{ title }}</h1>
  <ul class="usages">{% for diagnostic in diagnostics %}
    <li><strong>{{ diagnostic.severity }} · {{ diagnostic.code }}</strong> · {{ diagnostic.message }}
      {% for item in diagnostic.links %}<br><a href="{{ item.path }}">{{ item.uri }}</a>{% endfor %}</li>
  {% endfor %}</ul>
{% endif %}
</main>
</body></html>
""")
STYLE = """
:root { color-scheme: light; --paper: #f5f7f6; --ink: #172828; --quiet: #465e5d;
  --line: #d7e2df; --accent: #14584f; --surface: #fff; --warn: #7d4b0d; }
* { box-sizing: border-box }
body { margin: 0; background: var(--paper); color: var(--ink); font: 1rem/1.55 system-ui, sans-serif }
a { color: var(--accent); text-underline-offset: .17em }
h1, h2, h3, p, a, dt, dd, summary { overflow-wrap: anywhere }
h1, h2, h3 { line-height: 1.18 }
h1 { margin: 0 0 .45rem; font-size: clamp(1.7rem, 3.8vw, 2.85rem); letter-spacing: -.035em }
h2 { margin: 0 0 .85rem; font-size: 1.35rem; letter-spacing: -.018em }
h3 { font-size: 1.02rem }
.shell { width: min(74rem, calc(100% - 2.25rem)); margin: auto }
header { background: #e4efeb; border-bottom: 1px solid var(--line) }
.masthead, nav, .section-header, .filters { display: flex; flex-wrap: wrap; align-items: center; gap: .75rem 1.3rem }
.masthead { min-height: 4.2rem; justify-content: space-between; padding-block: .65rem }
.brand { color: var(--ink); font-weight: 750; text-decoration: none; font-size: 1.2rem }
main { padding-block: clamp(1.6rem, 5vw, 3.75rem) 2rem }
section { margin-block: 0 1.8rem }
.page-header { margin-bottom: 1.6rem }
.panel, .cards li { padding: clamp(1rem, 3vw, 1.5rem); background: var(--surface);
  border: 1px solid var(--line); border-radius: .8rem }
.search-panel { background: #edf5f2 }
#search-mode { width: auto; margin-bottom: .65rem }
.attribution dt { font-weight: 650 }
.attribution dd + dt { margin-top: .65rem }
input, select { font: inherit; padding: .55rem .7rem; color: var(--ink); background: var(--surface);
  border: 1px solid #879f9a; border-radius: .4rem; display: block }
input { width: min(100%, 39rem); margin-top: .35rem }
select { width: 100%; margin-top: .2rem }
:focus-visible { outline: 3px solid #296d95; outline-offset: 3px }
.muted, .path { color: var(--quiet) }
.path { font-family: ui-monospace, monospace; font-size: .82rem; overflow-wrap: anywhere }
.cards, .directory, .results, .usages, .sources { padding: 0; margin: 0; list-style: none }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 19rem), 1fr)); gap: .65rem }
.cards li .path { display: block; margin-top: .35rem }
.cards a, .results a { font-weight: 650 }
.directory li { display: flex; align-items: center; justify-content: space-between; gap: .65rem 1rem;
  padding: .62rem 0; border-top: 1px solid var(--line) }
.directory li > :first-child { min-width: 0 }
.directory li[hidden] { display: none }
.tag { display: inline-block; flex-shrink: 0; max-width: 45%; font-size: .79rem; padding: .18rem .53rem;
  background: #e4efeb; color: #234541; border-radius: .3rem }
.caution, .warning { background: #fff0d6; color: var(--warn) }
.warning { padding: .75rem 1rem; border-inline-start: .22rem solid var(--warn); border-radius: .3rem }
.results li, .usages > li, .sources > li { margin: .6rem 0; padding: .65rem .85rem; border-radius: .4rem;
  background: var(--surface); border: 1px solid var(--line); overflow-wrap: anywhere }
.results li span { display: block; margin-top: .2rem; color: var(--quiet) }
.stats, .wording { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 9rem), 1fr)); gap: .65rem }
.stats div, .wording div { padding: .65rem; border: 1px solid var(--line); border-radius: .45rem }
.stats dd { font-size: 1.5rem; font-weight: 680 }
dd { margin: .25rem 0 0 }
.wording dt { font-weight: 650; color: var(--quiet) }
.fields div { margin-block: .75rem }
details { margin-block: .6rem }
summary { cursor: pointer; font-weight: 600 }
pre { white-space: pre-wrap; overflow-wrap: anywhere; padding: .75rem; background: var(--paper); border-radius: .3rem }
.section-header { justify-content: space-between }
.section-header h2 { margin-bottom: 0 }
.skip { position: absolute; transform: translateY(-150%); padding: .5rem; background: white }
.skip:focus { transform: none }
.data-links { margin-block: .9rem 0; font-size: .9rem }
@media (max-width: 38rem) { .directory li { align-items: flex-start; flex-direction: column }
  .tag { max-width: 100% } .masthead { align-items: flex-start; flex-direction: column } }
"""
SEARCH = """
const input = document.querySelector('#phrase');
const mode = document.querySelector('#search-mode');
const phraseLabel = document.querySelector('#phrase-label');
const results = document.querySelector('#results');
const searchStatus = document.querySelector('#search-status');
const kind = document.querySelector('#kind-filter');
const state = document.querySelector('#state-filter');
const count = document.querySelector('#identity-count');
const identities = [...document.querySelector('#resource-list').children];

function filterIdentities() {
  let matches = 0;
  for (const row of identities) {
    const kinds = row.dataset.kinds.split(' ').filter(Boolean);
    const kindMatches = !kind.value || (kind.value === 'reference' ? !kinds.length : kinds.includes(kind.value));
    const stateMatches = !state.value || state.value === row.dataset.state;
    row.hidden = !(kindMatches && stateMatches);
    if (!row.hidden) matches++;
  }
  count.textContent = matches ? matches + ' of ' + identities.length + ' identities' : 'No matching identities.';
}
kind.addEventListener('change', filterIdentities);
state.addEventListener('change', filterIdentities);

let loading;
async function search() {
  const selectedMode = mode.value;
  const people = selectedMode === 'people';
  const tokens = input.value.toLowerCase().trim().split(/\\s+/).filter(Boolean);
  if (!tokens.length) {
    results.replaceChildren();
    searchStatus.hidden = true;
    return;
  }
  const value = input.value;
  try {
    loading ??= fetch('search.json').then(response => {
      if (!response.ok) throw new Error('Search index unavailable');
      return response.json();
    });
    const data = await loading;
    if (value !== input.value || selectedMode !== mode.value) return;
    const matches = data.map(item => {
      const reasons = (item[selectedMode] ?? []).filter(field => {
        const text = field.text.toLowerCase();
        return people ? tokens.every(token => text.includes(token)) : tokens.some(token => text.includes(token));
      });
      const score = tokens.filter(token => reasons.some(field => field.text.toLowerCase().includes(token))).length;
      return { item, reasons, score };
    }).filter(match => match.score).sort((a, b) => {
      if (a.score !== b.score) return b.score - a.score;
      if (a.item.uri === b.item.uri) return 0;
      return a.item.uri < b.item.uri ? -1 : 1;
    });
    results.replaceChildren(...matches.slice(0, 30).map(({ item, reasons }) => {
      const row = document.createElement('li');
      const link = document.createElement('a');
      link.href = item.path;
      link.textContent = item.uri;
      const evidence = document.createElement('span');
      evidence.textContent = reasons.map(reason => reason.field + ': ' + reason.text).join(' · ');
      row.append(link, evidence);
      return row;
    }));
    searchStatus.hidden = false;
    searchStatus.textContent = matches.length
      ? 'Showing ' + Math.min(matches.length, 30) + ' of ' + matches.length + ' matches'
      : people ? 'No matching people.' : 'No matching Attributes.';
  } catch {
    loading = undefined;
    if (value === input.value && selectedMode === mode.value) {
      results.replaceChildren();
      searchStatus.hidden = false;
      searchStatus.textContent = 'Search index unavailable.';
    }
  }
}
input.addEventListener('input', search);
mode.addEventListener('change', () => {
  const people = mode.value === 'people';
  phraseLabel.textContent = people
    ? 'Declared creator or Git contributor name' : 'Attribute fields and Question wording';
  input.placeholder = people ? '' : 'For example, project acronym';
  search();
});
"""


def catalog_github_url(namespace, route, sha):
    if namespace == 'rdmorganiser/rdmo-catalog' and COMMIT_SHA.fullmatch(sha):
        return f'https://github.com/rdmorganiser/rdmo-catalog/{route}/{sha}'
    return None


def occurrence_attribution(occurrence, file, path, resources):
    namespace = file['sourceNamespace']
    revision = catalog_github_url(namespace, 'blob', file['revision'])
    commits = []
    first = occurrence.get('firstRecorded')
    for identifier in ([first] if first else []) + occurrence.get('gitChanges', []):
        record = resources[identifier]
        sha = record['commitSha']
        commits.append({
            'sha': sha, 'date': record['commitDate'], 'author': record.get('gitAuthor'),
            'co_authors': record['gitCoAuthors'], 'url': catalog_github_url(record['sourceNamespace'], 'commit', sha),
        })
    anchor = 'source-' + fingerprint(occurrence['@id'])
    return {
        'creators': occurrence.get('declaredCreators', []), 'creator_source': occurrence.get('creatorSource'),
        'commits': commits, 'history_incomplete': file.get('gitHistoryIncomplete'),
        'xml_url': f'{revision}/{quote(path)}' if revision else None,
        'sidecar_url': f'{revision}/{SIDECAR}' if revision else None,
        'credit_anchor': anchor + '-credits', 'evidence_anchor': anchor + '-xml',
    }


def graph_views(graph, *, scoped=False):
    resources = {row['@id']: row for row in read_graph(graph)}
    identities = {
        identifier: row for identifier, row in resources.items() if class_id('ElementIdentity') in row['isA']
    }
    paths = {identifier: f'{fingerprint(identifier)}.html' for identifier in identities}
    occurrences = defaultdict(list)
    diagnostics = []
    outgoing = {}
    incoming = defaultdict(list)

    def label(identifier, prefix=''):
        entry = identities[identifier]
        count = len(entry['definitions'])
        return {
            'path': prefix + paths[identifier], 'uri': entry['rdmoUri'],
            'kind': ', '.join(entry['observedKinds']) or 'Referenced identity',
            'kinds': entry['observedKinds'],
            'state': 'unresolved' if count == 0 else 'ambiguous' if count > 1 else 'resolved',
            'status': (
                'No definition in this export' if scoped and count == 0
                else 'Unresolved' if count == 0
                else 'Competing definitions' if count > 1 else 'Resolved'
            ),
            'conflict': count > 1,
        }

    for row in resources.values():
        classes = row['isA']
        if class_id('SourceOccurrence') in classes and 'identity' in row:
            occurrences[row['identity']].append(row)
        elif class_id('Diagnostic') in classes:
            diagnostics.append(row)
        elif any(class_id(class_name(kind)) in classes for kind in FIELDS):
            links = []
            for field in sorted(TARGETS.keys() & row.keys()):
                for target in row[field] if isinstance(row[field], list) else [row[field]]:
                    order = None
                    if field in ORDERED:
                        order, target = resources[target]['order'], resources[target]['target']
                    item = label(target)
                    expected = TARGETS[field]
                    observed = set(identities[target]['observedKinds'])
                    if observed and observed != {expected}:
                        item['status'] += f' · expected {expected}'
                    links.append(item | {'field': field, 'order': order})
                    incoming[target].append((row, field))
            # RDMO concatenates QuestionSets before Questions, then stably sorts on order.
            outgoing[row['@id']] = sorted(
                links, key=lambda link: (
                    link['order'] is None, link['order'] or 0, link['field'] != 'questionsets',
                ),
            )

    def context(identifier):
        visited = {identifier}
        pending = [identifier]
        while pending:
            for origin, field in incoming[pending.pop()]:
                parent = origin['identity']
                if field in ORDERED and parent not in visited:
                    visited.add(parent)
                    if not scoped or len(identities[parent]['definitions']) == 1:
                        pending.append(parent)
        return sorted((label(item) for item in visited - {identifier}), key=lambda item: item['uri'])

    index, search, details = [], [], {}
    for identifier, identity in sorted(identities.items(), key=lambda item: item[1]['rdmoUri']):
        heading = label(identifier)
        index.append(label(identifier, 'identity/'))
        source_occurrences = occurrences[identifier]
        detail = heading | {
            'variants': [], 'occurrences': [], 'usages': [], 'changed': [], 'diagnostics': [], 'catalogs': [],
            'source_count': len(source_occurrences),
            'raw_count': len({row['rawFingerprint'] for row in source_occurrences}),
            'unnormalized_count': sum('definition' not in row for row in source_occurrences),
        }
        fields = [{'field': 'URI', 'text': heading['uri']}]
        for definition_id in identity['definitions']:
            row = resources[definition_id]
            wording_field = 'text' if row.get('text') else 'title'
            display_fields = [(name, json.dumps(row[name], ensure_ascii=False))
                              for name in sorted(row.keys() & FIELDS_BY_NAME - TARGETS.keys() - {wording_field})]
            detail['variants'].append({
                'id': fingerprint(definition_id), 'fields': display_fields, 'links': outgoing[definition_id],
                'wording': row.get(wording_field),
            })
            if class_id('Attribute') in row['isA']:
                fields.extend({'field': name, 'text': row[name]} for name in ('key', 'path', 'comment') if name in row)
        for origin, field in incoming[identifier]:
            source = origin['identity']
            text = origin.get('text', {}) if class_id('Question') in origin['isA'] else {}
            detail['usages'].append(label(source) | {'field': field, 'text': text, 'context': context(source)})
            if field == 'attribute':
                fields.extend({'field': f'Question wording ({lang})', 'text': value}
                              for lang, value in text.items() if value)
        for occurrence in source_occurrences:
            file = resources[occurrence['sourceFile']]
            definition = occurrence.get('definition')
            root = file['sourceRoot']
            path = file['relativePath'] if root == '.' else f'{root}/{file["relativePath"]}'
            detail['occurrences'].append({
                'file': path,
                'ordinal': occurrence['ordinal'], 'revision': file['revision'], 'namespace': file['sourceNamespace'],
                'version': file.get('xmlVersion'),
                'digest': file.get('sha256'), 'definition': fingerprint(definition) if definition else None,
                'evidence': json.dumps(occurrence['sourceTree'], indent=2, ensure_ascii=False),
                'defaults': occurrence['appliedDefaults'],
            } | occurrence_attribution(occurrence, file, path, resources))
        detail['occurrences'].sort(key=lambda row: (row['file'], row['ordinal']))
        attribution = {'Declared creators': {}, 'First recorded in Git': {}, 'Git contributors': {}}
        people = {}
        for item in detail['occurrences']:
            anchor = item['credit_anchor']
            for name in item['creators']:
                attribution['Declared creators'].setdefault(name, anchor)
                people['Declared creator', name] = None
            for index_in_history, commit in enumerate(item['commits']):
                author = commit['author']
                names = ([author] if author else []) + commit['co_authors']
                if index_in_history == 0:
                    for name in names or [commit['sha'][:12]]:
                        attribution['First recorded in Git'].setdefault(name, anchor)
                for name in names:
                    attribution['Git contributors'].setdefault(name, anchor)
                if author:
                    role = 'First recorded in Git' if index_in_history == 0 else 'Git contributor'
                    people[role, author] = None
                for name in commit['co_authors']:
                    people['Git co-author', name] = None
        detail['attribution'] = {role: names for role, names in attribution.items() if names}
        details[identifier] = detail
        search_entry = label(identifier, 'identity/')
        if 'attribute' in identity['observedKinds'] or any(field == 'attribute' for _, field in incoming[identifier]):
            search_entry['fields'] = fields
        if people:
            search_entry['people'] = [{'field': role, 'text': name} for role, name in people]
        if 'fields' in search_entry or 'people' in search_entry:
            search.append(search_entry)

    for diagnostic in diagnostics:
        anchors = [item for item in diagnostic['related'] if item in identities]
        diagnostic['links'] = [label(item, 'identity/') for item in anchors]
        if diagnostic['code'] == 'conflicting-definition':
            for item in anchors:
                details[item]['changed'] = diagnostic['details']['changedFields']
        else:
            for item in anchors:
                details[item]['diagnostics'].append(diagnostic)
    return index, search, details, diagnostics


FIELDS_BY_NAME = {name for fields in FIELDS.values() for name in fields}


def page_directory(output, name):
    directory = output / name
    if directory.is_symlink():
        raise ValueError(f'The {name} output directory cannot be a symbolic link')
    directory.mkdir(exist_ok=True)
    return directory


def render_views(views, output, write_text, write_json, *, title, collection_links=(), catalogs=(), scope=None):
    index, search, details, diagnostics = views
    asset_root = '../../' if scope else './'
    kinds = sorted({kind for item in index for kind in item['kinds']})
    pages = page_directory(output, 'identity')
    for detail in details.values():
        local_scope = scope | {'global_identity': f'../../../identity/{detail["path"]}'} if scope else None
        write_text(pages / detail['path'], PAGE.render(
            title=detail['uri'], home='../', collection_title=title, detail=detail, scope=local_scope,
            collection_home='../' + asset_root, asset_root='../' + asset_root,
        ))
    write_text(output / 'index.html', PAGE.render(
        title=title, index=index, kinds=kinds, diagnostic_count=len(diagnostics), collection_links=collection_links,
        catalogs=catalogs, scope=scope, collection_home=asset_root, asset_root=asset_root,
    ))
    if not scope:
        write_text(output / 'diagnostics.html', PAGE.render(
            title='Diagnostics', home='./', collection_title=title, diagnostics=diagnostics,
            collection_home='./', asset_root='./',
        ))
    write_text(output / 'search.js', SEARCH)
    write_json(output / 'search.json', search)


def render_site(graph, output, write_text, write_json, *, title='RDMO Terms', collection_links=(), catalog_exports=()):
    views = graph_views(graph)
    catalogs = list(catalog_views(graph, catalog_exports))
    for catalog in catalogs:
        scoped_views = graph_views(catalog['graph'], scoped=True)
        details = scoped_views[2]
        catalog['path'] = f'catalogs/{catalog["id"]}/'
        catalog['root_path'] = 'identity/' + details[catalog['root']]['path']
        for identity, detail in details.items():
            views[2][identity]['catalogs'].append({
                'title': catalog['title'], 'source': catalog['source'],
                'path': f'../{catalog["path"]}identity/{detail["path"]}',
            })
        directory = page_directory(page_directory(output, 'catalogs'), catalog['id'])
        render_views(
            scoped_views, directory, write_text, write_json, title=catalog['title'], scope=catalog,
            collection_links=[('Full collection', '../../')],
        )
    write_text(output / 'explorer.css', STYLE)
    render_views(
        views, output, write_text, write_json, title=title, collection_links=collection_links, catalogs=catalogs,
    )
