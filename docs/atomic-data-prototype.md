# RDMO Terms Atomic Data prototype

Run the commands below from `rdmorganiser/terms` with Python 3.12 or later.
The default inputs are in the sibling `../rdmo/testing/xml/elements`
checkout. The converter needs neither Django nor AtomicServer.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'

rdmo-terms atomic inspect --output build/atomic-audit
rdmo-terms atomic convert --group small \
  --revision 04be903e4f84b78a429e01b31fea97e9f7085e1d \
  --output build/atomic-small
rdmo-terms atomic validate --input build/atomic-small
rdmo-terms atomic render --input build/atomic-small --output build/fixture-host/terms
python -m http.server 18764 --bind 127.0.0.1 --directory build/fixture-host
```

Open `http://127.0.0.1:18764/terms/`. Search for `A?111` to find the
Attribute used by the changed Question. Follow the Question link from the
Attribute to see both definitions, translations, and their source occurrences.
The explorer downloads its search index on demand from the same directory.

## Browse the maintained and shared catalog collections

The two trees in the sibling `rdmo-catalog` checkout build separate graphs.
The maintained collection opens at `/terms/` and the shared collection at
`/terms/shared/`. Use the source revision of the checkout you are
converting. These commands use the revision from the experiment.

```sh
catalog_revision=671064056626e88998d7ac8f0a1d8686fb740009
rdmo-terms atomic convert --source ../rdmo-catalog --file rdmorganiser \
  --namespace rdmorganiser/rdmo-catalog --revision "$catalog_revision" --git-provenance \
  --output build/corpus-official
rdmo-terms atomic convert --source ../rdmo-catalog --file shared \
  --namespace rdmorganiser/rdmo-catalog --revision "$catalog_revision" --output build/corpus-shared
rdmo-terms atomic render --input build/corpus-official --output build/catalog-site/terms \
  --title 'RDMO Catalog · Maintained collection' --collection-link 'Shared collection=shared/' \
  --catalog-export rdmorganiser/questions/questions-rdmo.xml
rdmo-terms atomic render --input build/corpus-shared --output build/catalog-site/terms/shared \
  --title 'RDMO Catalog · Shared collection' --collection-link 'Maintained collection=../' \
  --catalog-export shared/animaldata_v1/animaldata_v1.xml
python -m http.server 18767 --bind 127.0.0.1 --directory build/catalog-site
```

In the shared collection, identities from unsupported legacy exports
have browsable source occurrences and diagnostics. Search by Attribute
fields and Question wording uses normalized definitions.

The catalog links browse one normalized Catalog definition and its
declared relationships. Each view takes definitions from the chosen
XML file and shows unavailable references explicitly. The scope also
limits Question wording and reverse usage shown in search and detail pages.
Use **View this identity in the full collection** to compare variants
across exports. For a full graph or schema download, use the data links
on the collection page. Catalog views are derived from the serialized
graph and do not read XML or merge definitions from dependency files.

## Creator declarations and catalog history

Declare creators by adding one plain-text `<dc:creator>` tag per name
to a top-level RDMO element. An optional `terms-attribution.json` at the
repository root supplies fallback names when an occurrence has no valid
XML declaration. Keys are the repository-relative XML path, the element
kind, and the exact declared URI, in that order.

```json
{
  "rdmorganiser/questions/questions-example.xml": {
    "catalog": {
      "https://example.org/terms/questions/example": ["Alex Rivera", "Sam Patel"]
    }
  }
}
```

`--git-provenance` requires a full checkout. It resolves `--revision`
(default `HEAD`) to a commit, verifies selected XML bytes, and reads the
sidecar at that commit. It walks the first-parent history of each export,
following detected renames. Catalog history records the first observed
presence and later changes to each element's content. Git credits use
commit author and co-author names. An import can credit the person who
first recorded it in this repository separately from its declared
creators. Parse failures are reported as gaps in the available history.

Select **People** in the explorer to search creator and contributor names
across element types. Each match lists the role that matched. Open an
element's source occurrence for its XML evidence and catalog history.
A catalog view uses the credits from its selected export.

## Input selection and output artifacts

`--source` selects an XML root. Repeat `--file` for relative XML files or
directories. Named fixture groups are defined in
[`source.py`](../src/terms/content/source.py), including `baseline` for a
dependency-closed bundle and `overlap` for changed and repeated exports.
Run `--group negative --source ../rdmo/testing/xml` for the separate
unsupported/malformed input group. Set `--namespace` and `--revision`
to identify a source repository and revision. With no revision the converter
uses a digest of the selected paths and file digests. If the source root is
nested within its repository, pass `--source-prefix` to document that
repository-relative path. The default fixture root records
`testing/xml/elements`.

`convert` writes `manifest.json`, `resources.jsonad.json`,
`diagnostics.json`, `report.md`, and the schemas under `schema/`.
`validate` checks graph subjects, required fields, typed links, and
definition fingerprints. Use `--strict` when you also require a normalized
definition for every source occurrence and want errors in the diagnostics
to fail validation. This permits browsing source-only legacy records in
regular mode. RDMO import compatibility is a separate integration test.
Render reads those artifacts independently of the XML. Use a fresh output
directory to publish a snapshot with fewer identities than an earlier snapshot.

## Content contract

Every top-level XML element occupies one numbered position in its source file.
Source evidence includes its parsed XML structure and the file pointer
(namespace, revision, repository-relative source root, relative file path,
SHA-256). The source fingerprint captures XML element order, tag names, parsed
attributes and text. It omits whitespace-only layout between child elements.
Use the digest and source pointer to recover exact file bytes. A URI-bearing
relationship child remains part of its declaration.

Identities hash the exact declared URI, including a trailing slash if supplied.
The versioned normalized fingerprint hashes the declared URI, element kind,
normalizer version and typed values. Reference fields link to identities.
RDMO would derive some Attribute paths from parent keys, so a separate
diagnostic records any derived URI that differs or collides. Named ordered
links retain integer order and relationship kind. Combined QuestionSet and
Question lists are stably sorted, with QuestionSets first at equal order as
in RDMO. Ties within one relationship are reported because the corresponding
RDMO through model supplies no further sort key.

The current normalization keeps an explicit empty translation and distinguishes
it from an absent translation. Optional blank scalar values are omitted unless
the mapping applies a documented default. Unordered arrays have set semantics
and ordered arrays retain membership and tied source order. The source record
preserves the original lexical representation and any applied defaults.
Unknown fields or invalid structures keep their source record and receive a
diagnostic. These occurrences have no normalized definition. View templates
are stored as text. External source URIs are never fetched in conversion or
static rendering.

The graph describes one selected bundle per conversion. Reference diagnostics
describe the definitions available in that bundle. Resolving across multiple
bundles and distinguishing global absence from absence in one bundle require
a future graph extension. Legacy conversion and complete RDMO model
validation are outside the current normalizer. The two portable JSON Schema
files describe the normalized fields and Terms enrichment. The separate
Atomic ontology gives them stable HTTP property and class IDs. AtomicServer
can load the supplied ontology directly. Field and schema IDs come from the
checked-in mapping in [`schema.py`](../src/terms/content/schema.py).

## Optional integration experiments

Run `pytest -q --basetemp build/pytest` for the core suite. The `rdmo` marker
includes the upstream fixture tests and optional import test.
`RDMO_CHECKOUT` can override the fixture checkout for the occurrence and
ordering tests.

Obtain the Linux x86-64 musl binary from the AtomicServer v0.41.0 release,
if applicable to your platform. The experiment log records its expected
SHA-256. Place it in `build/atomic-runtime/atomic-server` and make it executable.

```sh
ATOMIC_SERVER_BIN=build/atomic-runtime/atomic-server \
  pytest -q --basetemp build/pytest-server -m atomic_server
```

The test creates a fresh store, imports the 307-resource fixture graph,
reads the database export, then reimports and edits a translation. It
starts a loopback server and checks class queries, reverse Attribute usage,
and ordered QuestionSet memberships through its HTTP API.

The same runtime profile can be generated without running the test.
`project-runtime` derives it from the serialized graph. It gives the
ontology loopback subjects and the content deterministic `localId` values
under AtomicServer's default `/import` parent. `subjects.json` maps each
original graph or ontology subject to its HTTP alias. Store exports use
the corresponding `internal:` subject. For example, an HTTP alias ending
in `/import/terms-…` appears as `internal:/import/terms-…` in an export.

```sh
rdmo-terms atomic project-runtime --input build/atomic-small \
  --output build/atomic-runtime-import --public-read
server=build/atomic-runtime/atomic-server
"$server" --config-dir build/runtime-demo/config --data-dir build/runtime-demo/data \
  --domain localhost --port 19883 import --file build/atomic-runtime-import/preview-importer.jsonad.json
"$server" --config-dir build/runtime-demo/config --data-dir build/runtime-demo/data \
  --domain localhost --port 19883 import --file build/atomic-runtime-import/ontology.jsonad.json
"$server" --config-dir build/runtime-demo/config --data-dir build/runtime-demo/data \
  --domain localhost --port 19883 import --file build/atomic-runtime-import/resources.jsonad.json
"$server" --config-dir build/runtime-demo/config --data-dir build/runtime-demo/data \
  --domain localhost --port 19883 --ip 127.0.0.1
```

The example's `--public-read` option emits an importer folder whose
children can be read anonymously. Use that option with public fixtures in
a disposable store. The origin passed to `project-runtime` must match the
server's scheme, host, and port. The following query returns the six
Question definitions.

```sh
question_class=$(jq -r '.["https://rdmorganiser.github.io/terms/atomic/schema/v1/classes/Question"]' \
  build/atomic-runtime-import/subjects.json)
curl -fsSG http://localhost:19883/query -H 'Accept: application/ad+json' \
  --data-urlencode 'property=https://atomicdata.dev/properties/isA' \
  --data-urlencode "value=$question_class" |
  jq '.["https://atomicdata.dev/properties/collection/members"]'
```

Stop the server before running the CLI export. The verifier compares
content values and links after translating the original subjects with
`subjects.json`.

```sh
"$server" --config-dir build/runtime-demo/config --data-dir build/runtime-demo/data \
  --domain localhost --port 19883 export -p build/runtime-demo/export.json
python experiments/verify_atomic_export.py build/atomic-small \
  build/atomic-runtime-import/subjects.json build/runtime-demo/export.json
```

For the full shared graph, use a separate store and import in batches
to bound the memory used by each signed import.

```bash
rdmo-terms atomic project-runtime --input build/corpus-shared \
  --output build/corpus-shared-runtime --origin http://localhost:19889
python - <<'PY'
import json
from pathlib import Path

output = Path('build/corpus-shared-runtime')
batches = output / 'batches'
batches.mkdir()
resources = json.loads((output / 'resources.jsonad.json').read_text())
size = 2800
for offset in range(0, len(resources), size):
    path = batches / f'{offset // size + 1:02}.json'
    path.write_text(json.dumps(resources[offset:offset + size], ensure_ascii=False))
PY
atomic=(build/atomic-runtime/atomic-server --config-dir build/wide-shared/config \
  --data-dir build/wide-shared/data --domain localhost --port 19889)
"${atomic[@]}" import --file build/corpus-shared-runtime/ontology.jsonad.json
for batch in build/corpus-shared-runtime/batches/*.json; do
  "${atomic[@]}" import --file "$batch" || break
done
"${atomic[@]}" export -p build/wide-shared/export.json
python experiments/verify_atomic_export.py build/corpus-shared \
  build/corpus-shared-runtime/subjects.json build/wide-shared/export.json
```

The browser spike needs Node 22 and the v0.41.0 source commit available in the
local AtomicServer checkout. It builds the source SDK in a disposable copy
and provides a read-only demo with no AtomicServer connection.

```sh
bash experiments/atomic-browser/build.sh build/atomic-small
mkdir -p build/browser-host/terms
cp -a build/browser-src/dist/. build/browser-host/terms/
python -m http.server 18766 --bind 127.0.0.1 --directory build/browser-host
```

Open `http://127.0.0.1:18766/terms/`. To try browser persistence, copy the
matching `atomic_wasm.js` and `atomic_wasm_bg.wasm` into a disposable
directory and set `ATOMIC_WASM_DIR` when running the build script. These
assets can be downloaded from the loopback instance of the v0.41.0 release
server at `/wasm/atomic_wasm.js` and `/wasm/atomic_wasm_bg.wasm`.
Use a fresh server data and config directory when starting that service.
Toggle the browser offline after **Open local draft** finishes, change the
German wording, and save. Restore network access to reload the static assets,
then open the local draft again. This spike stores an unsigned draft in the
Atomic client database. The source and graph files continue to represent the
original snapshot. No service worker is provided.

To verify semantic XML compatibility using RDMO's Django importer, install
the optional package in a separate environment. The commands below run the
checked-out RDMO source using the runtime dependencies from the matching
release. Tests set up an in-memory SQLite database.

```sh
python3 -m venv build/venv-rdmo
build/venv-rdmo/bin/pip install -e '.[dev]' 'rdmo[allauth,openapi]==2.5.2'
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=../rdmo:../rdmo/testing \
  DJANGO_SETTINGS_MODULE=config.settings TERMS_TEST_RDMO_IMPORT=1 \
  build/venv-rdmo/bin/pytest -q --basetemp build/pytest-rdmo tests/test_rdmo_roundtrip.py
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=../rdmo:../rdmo/testing \
  DJANGO_SETTINGS_MODULE=config.settings \
  build/venv-rdmo/bin/python experiments/rdmo_metadata.py > build/rdmo-metadata.json
```

See the [experiment log](atomic-data-experiment-log.md) for counts, tested
versions, and the evaluation.
