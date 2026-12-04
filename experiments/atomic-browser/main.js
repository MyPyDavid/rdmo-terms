import { ClientDbWorker, JSONADParser, Store } from './sdk/lib/src/index.ts';
import workerUrl from './sdk/lib/src/client-db.worker.ts?worker&url';

const status = document.querySelector('#status');
const select = document.querySelector('#attribute');
const detail = document.querySelector('#detail');
const list = document.querySelector('#questions');
const schemaBase = 'https://rdmorganiser.github.io/terms/atomic/schema/v1/';
const prop = name => schemaBase + 'properties/' + name;
const cls = name => schemaBase + 'classes/' + name;
const isA = 'https://atomicdata.dev/properties/isA';

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

async function start() {
  const load = async filename => {
    const response = await fetch(new URL(filename, document.baseURI));
    if (!response.ok) throw new Error('Unable to load ' + filename);
    return response.json();
  };
  const started = performance.now();
  const [ontology, graph] = await Promise.all([load('ontology.jsonad.json'), load('resources.jsonad.json')]);
  const store = new Store();
  const parser = new JSONADParser();
  for (const resource of parser.parse(ontology)) store.addResource(resource);
  const resources = parser.parse(graph);
  for (const resource of resources) store.addResource(resource);
  if (resources.length !== graph.length) throw new Error('Unexpected resource count');
  const get = async subject => store.getResource(subject);
  const type = (resource, name) => resource.get(isA)?.includes(cls(name));
  const attributes = resources.filter(resource => type(resource, 'Attribute'));
  const questions = resources.filter(resource => type(resource, 'Question'));
  const wording = question => Object.entries(question.get(prop('text')) ?? {})
    .map(([lang, text]) => lang + ': ' + text).join(' · ');
  const usages = new Map();
  for (const question of questions) {
    const attribute = question.get(prop('attribute'));
    if (!usages.has(attribute)) usages.set(attribute, []);
    usages.get(attribute).push(question);
    const identity = await get(question.get(prop('identity')));
    const count = identity.get(prop('definitions')).length;
    list.append(element('li', wording(question) + (count > 1 ? ' · Competing definitions' : '')));
  }
  for (const attribute of attributes) {
    const identity = await get(attribute.get(prop('identity')));
    const option = element('option', identity.get(prop('rdmoUri')));
    option.value = attribute.subject;
    select.append(option);
  }
  async function inspect() {
    if (!select.value) return;
    const attribute = await get(select.value);
    const identity = await get(attribute.get(prop('identity')));
    const items = usages.get(identity.subject) ?? [];
    const key = attribute.get(prop('key'));
    const references = element('ul', '');
    references.append(...items.map(question => element('li', wording(question))));
    detail.replaceChildren(element('h2', key), element('p', items.length + ' Question definitions use this Attribute'),
      references);
  }
  select.addEventListener('change', () => inspect().catch(error => { status.textContent = error.message; }));
  await inspect();
  const demo = graph.find(row => row[prop('text')]?.en === 'A?111');
  if (demo) setupDraft(demo, ontology, parser);
  status.textContent = resources.length + ' resources loaded into Atomic Store in '
    + Math.round(performance.now() - started) + ' ms. ' + questions.length + ' Question definitions.';
}

function setupDraft(baseline, ontology, parser) {
  const form = document.querySelector('#draft');
  const open = document.querySelector('#open-db');
  const save = document.querySelector('#save');
  const german = document.querySelector('#german');
  const message = document.querySelector('#draft-status');
  let database;
  form.hidden = false;
  open.addEventListener('click', async () => {
    open.disabled = true;
    try {
      const start = performance.now();
      const wasm = new URL('wasm/atomic_wasm.js', document.baseURI);
      database = new ClientDbWorker(wasm.href, workerUrl, { dbName: 'terms-atomic-experiment.redb' });
      await database.init();
      await database.putResources(ontology.map(row => JSON.stringify(row)));
      // The SDK can fetch an HTTP subject on a cache miss. Check the local
      // index before reading so a first visit only requests static assets.
      const subjects = await database.allSubjects();
      const saved = subjects.includes(baseline['@id']) ? await database.getResource(baseline['@id']) : null;
      german.value = parser.parse(saved ? JSON.parse(saved) : baseline)[0].get(prop('text')).de;
      german.disabled = save.disabled = false;
      message.textContent = (saved ? 'Restored draft. ' : 'Opened draft store. ')
        + Math.round(performance.now() - start) + ' ms.';
    } catch (error) {
      message.textContent = 'Local draft unavailable: ' + error.message;
      open.disabled = false;
    }
  });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    save.disabled = true;
    try {
      const draft = { ...baseline, [prop('text')]: { ...baseline[prop('text')], de: german.value } };
      await database.putResources([JSON.stringify(draft)]);
      await database.flush();
      const saved = await database.getResource(baseline['@id']);
      if (!saved || JSON.parse(saved)[prop('text')]?.de !== german.value) throw new Error('Readback differs');
      message.textContent = 'Draft saved in the Atomic client database.';
    } catch (error) {
      message.textContent = 'Draft save failed: ' + error.message;
    } finally {
      save.disabled = false;
    }
  });
}

start().catch(error => { status.textContent = error.message; });
