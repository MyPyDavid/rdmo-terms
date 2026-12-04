# Atomic Data experiment log

## Revisions and tools

All five checkouts were clean at startup. Git's global include was unreadable
in this session, so the inventory used `GIT_CONFIG_GLOBAL=/dev/null git -C
<path> rev-parse HEAD`, `branch --show-current`, `describe --tags --always`,
and `--no-optional-locks status --short`.

| Path from Terms | Branch | Commit | Version |
| --- | --- | --- | --- |
| `.` | `experiment/atomic-data` | `7dbe0cd0adb974cd3c2480ca3f85ba4d61e71a8e` | Terms 0.1.0 |
| `../rdmo` | `main` | `04be903e4f84b78a429e01b31fea97e9f7085e1d` | RDMO 2.5.2 |
| `../rdmo-catalog` | `main` | `671064056626e88998d7ac8f0a1d8686fb740009` | `1.6.0-rdmo-2.1.0-87-g6710640` |
| `../rdmo-docs` | `main` | `80f178ea50b4c96b181e06018c804da3a798380f` | Docs identify themselves as 2.2 |
| `../../ontola/atomic-server` | `develop` | `695913132899ce9667b65687dfcb137265bb7318` | Source manifests 0.41.1 |

The executed AtomicServer release and browser SDK were both **0.41.0**.
The SDK was archived locally from commit
`4b6b44ace0c6aecc04492567f46816eb244e009a`, the local v0.41.0 tag.
The Linux x86-64 musl server executable SHA-256 was
`10eca1e65bd755eec44c690edc9f1c08e319ff4abfb84bcef1ecb0a809eab64b`.
The matching served WASM SHA-256 was
`303c4b89074f41fde1183bf5bd3d36bf3154d8c6b6826f3ca65c798d44399e28`.
Other executed versions included Python 3.12.3, pytest 8.4.2, defusedxml
0.7.1, Node 22.22.3, and Vite 6.4.6. The browser package has a lockfile.
Input digests for every XML file are in each output manifest or audit.

## Milestones

| Stage | Observed result |
| --- | --- |
| M0 · Corpus audit | `rdmo-terms atomic inspect` recursively audited 24 fixture XML files, including legacy exports. It counted 947 top-level occurrences, 270 declared identities, 266 repeated URIs, and 458 distinct raw variants. `audit.json` lists individual files and identical or divergent variants by URI. |
| M1 · Typed JSON-AD | The upstream anchor appeared seven times, with three raw variants and two normalized definitions. The missing `value_type` occurrence records the `text` default. The separate intra-file fixture preserved identical occurrences, two definitions, false, integer width, and empty localized text. |
| M2 · AtomicServer | v0.41.0 imported and read back the 307-resource small graph and the 963-resource baseline through a loopback profile. Reimport kept subject count, property values, and links while creating fresh commit metadata. Live queries listed Questions and Attributes, found reverse usage, and followed ordered memberships. A disposable German translation edit survived export and HTTP readback. |
| M3 · Graph fidelity | Conversion covers eleven current fixture classes. The baseline has 267 definitions from six files, zero missing-reference diagnostics, and 963 graph resources. The overlapping fixture selection yielded 550 occurrences and 163 definitions. The derived-path fixture preserved both colliding Attribute URIs. The negative group reported one malformed file and three unsupported-root/version errors. |
| M4 · Browser | Headless Chromium loaded 307 named resources and the ontology from a static subpath. The browser displayed six Question definitions and the duplicate warning. Atomic WASM and its worker persisted a disposable German draft in OPFS while the network was offline. The draft returned after reloading the application with network access. |
| M5 · Static explorer | Playwright found the expected Attribute for `A?111` and showed the matching English wording. The explorer rendered from serialized graph artifacts with the XML fixture removed. It served relative links from `/terms/` and escaped source-derived markup. |
| M6 · RDMO compatibility | The graph-to-XML projection of the closed 267-definition bundle produced the same normalized definition IDs and imported with zero RDMO errors into in-memory SQLite. The RDMO model returned orders 0, 1, 2, 10 for the anchor membership and used `text` after import of the omitted-value-type fixture. The metadata probe ran against the same checkout. |
| M7 · Catalog evaluation | Converted and rendered the pinned official and shared trees as separate collections. Verified both full graphs against their AtomicServer exports. |

The full test run with both opt-in integrations passed **16 tests** in 36.98 s.
The default run passed **14 tests** and skipped the two opt-in integrations.
Ruff and `git diff --check` passed. The existing `rdmo-terms build` completed
against the official corpus and a disposable public directory. The baseline
parser had an existing dictionary-reference lookup through a stale list
variable. This branch corrects that lookup.

## Atomic interoperability details

The first schema import rejected the camel-case shortname `appliedDefaults`.
Using lowercase hyphenated shortnames fixed the import. The ontology retains
its HTTP subjects, supplies Atomic datatype IDs and uses actual Property
and Class resources. This smoke test used AtomicServer's `import --file`
and `export -p` commands, with a disposable config and data directory. It
queried that exported database snapshot by class, identity, and Attribute
property. The first smoke test used static HTTP subjects and covered two
Questions and two Attributes. The wider test uses an independent runtime
profile. The JSON Schema CLI translator remains untested.

The first import attempt on the 307-resource graph timed out at 60 seconds
after it printed `Importing...`. The named import path in the v0.41.0 parser
checks the store for a subject before applying a commit. An absent external
HTTP subject can trigger an HTTP request. A follow-up against a second,
disposable HTTP origin confirmed that a single incoming resource triggered
a GET for its external subject. The corresponding server-local subject
produced zero requests to the observer.
To reproduce the wider attempt, generate `build/atomic-small` as shown in the
prototype setup, then run the following against a fresh data directory.

```sh
server=build/atomic-runtime/atomic-server
"$server" --config-dir build/wide-import/config --data-dir build/wide-import/data \
  --domain localhost --port 19883 import --file build/atomic-small/schema/ontology.jsonad.json
timeout 60s "$server" --config-dir build/wide-import/config --data-dir build/wide-import/data \
  --domain localhost --port 19883 import --file build/atomic-small/resources.jsonad.json
```

Replacing the content subjects with explicit loopback names imported
the 307 data resources in 2.70 s. The separate `project-runtime` profile
imports the ontology at server-local subjects and assigns a stable
`localId` to each data resource. The content import took 5.32 s for
307 resources during the first projection run and 14.89 s for 963
baseline resources. AtomicServer export contained all 963 expected data
subjects. The static graph and XML URI values retain their original
identities. The mapping artifact supplies HTTP aliases, while database
exports spell the corresponding subjects as `internal:` paths.

The default importer has no publicly readable parent in a fresh store.
The loopback preview test imports a read-only folder for public fixtures.
The projection uses internal subjects for instance `isA` values so
the HTTP query's normalized class filters match the index. The test read
back six Question definitions and 86 Attributes, retrieved two uses of
the same Attribute, retrieved the anchor Question's named ordered link in
a reverse query, and followed membership orders 0, 1, 2 and 10. Identical
reimports keep subjects and values and change `lastCommit`. Signed editing
and snapshot replacement still need an explicit policy about history.

The published npm registry did not provide `@tomic/lib@0.41.0`.
Building the matching local source avoided SDK/server version skew. The
SDK's Loro dependency needed its `/web` entry for Vite. Initial graph load
took about 25–32 ms over loopback. The main JS bundle was about 338 kB
(94 kB gzip). The optional OPFS path fetched a 7.8 kB worker, 93 kB WASM
loader, and 8.79 MB Atomic WASM. The bundle also contains a separate Loro
module and 3.17 MB WASM for features beyond this draft path. The tested
initial and repeated asset loads ran on loopback with ordinary static
hosting and no extra cross-origin headers.

The SDK's `getResource` attempted an external HTTP fetch when the draft was
absent from its database. The browser now checks the local subject index
before calling it. A cold browser context then requested only same-origin
static assets while opening the database. Opening the persistent draft took
around 1–2.3 s.
The OPFS database is plaintext and disposable. The app saved an unsigned
draft with the SDK's client database API and checked readback after flush.
This establishes local persistence for the draft, with signed edits and
synchronization still open. Offline editing worked after the app loaded.
Offline reload failed as expected without a service worker, while the
returned online page could restore the saved draft.

RDMO's `ElementImportHelper` exposes nullable links, language fields,
relationships and several defaults. The metadata report shows that
Attribute path and URI depend on callbacks. Question `verbose_name_plural`
is present in older fixture XML and absent from the current Question
importer's language-field list. Keeping that field helps source comparison.
Metadata can seed portions of the portable schema. Callbacks, version
conversion, source variant semantics and the comparison policy still need
explicit review.

## Catalog measurements

The official scope is the whole `rdmorganiser/` directory, which includes
`questions/questions-rdmo.xml` and its shared reference material. The
community selection is `shared/animaldata_v1/animaldata_v1.xml`. These scopes
were converted separately. Times and peak RSS are one measured run using
`/usr/bin/time`, including CLI startup and artifact writing.

| Scope | Files | Declared identities | Occurrences | Raw variants | Definitions | Conflict identities | Missing references | Parse errors | Time | Peak RSS | Graph bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Official `rdmorganiser/` | 28 | 1,727 | 2,061 | 1,888 | 1,888 | 161 | 0 | 0 | 1.59 s | 215,416 KiB | 22,203,844 |
| Shared `animaldata_v1` | 1 | 194 | 194 | 194 | 194 | 0 | 0 | 0 | 0.33 s | 51,176 KiB | 1,511,081 |
| Entire `shared/` | 56 | 5,441 | 6,917 | 5,849 | 4,561 | 131 | 198 | 0 | 3.39 s | 483,716 KiB | 57,389,955 |

The official selection yielded 201 ambiguous-reference diagnostics and ten
within-relationship order ties. It combines independent exports and gives
each observed definition equal standing. A single importable catalog
selection can have fewer ambiguous references.

The whole shared tree produced 24,156 graph resources. It retains 1,286
unsupported declarations from unversioned exports and two declarations with
unsupported help markup as source evidence. The preview renders 5,543
identity pages, including 102 for referenced URIs absent from the source
selection. Playwright followed the collection switcher and verified the
maintained Attribute search for `Projektakronym` and the shared search for
`GArequirements`. The requests stayed on the local static origin.

The signed AtomicServer content imports ran with the same loopback profile
against separate local stores. Timing includes index creation during
`import`; ontology import and export use separate commands. The export
verifier checked all content fields and links after translating subjects.

| Scope | Data resources | Import time | Peak RSS | Export bytes | Content differences |
| --- | ---: | ---: | ---: | ---: | ---: |
| Closed baseline fixture bundle | 963 | 14.89 s | 168,756 KiB | 9,242,072 | 0 |
| Shared `animaldata_v1` | 698 | 13.85 s | 131,356 KiB | 6,622,341 | 0 |
| Official `rdmorganiser/` | 7,641 | 129.28 s | 1,222,192 KiB | 81,390,087 | 0 |
| Entire `shared/` | 24,156 | 444.08 s | 1,123,088 KiB | 224,298,376 | 0 |

The whole shared import used nine signed batches of at most 2,800 resources
in the same disposable store. Peak RSS is the largest measured per-batch
peak. The export held all 24,156 projected resources, including provenance
and diagnostics for records with no normalized definition.

The first review prompted explicit required fields for Terms enrichment
classes, relationship class and ownership checks, source and definition
fingerprint checks, and a completeness check in strict mode. The explorer
shows counts for source occurrences, variants, and normalized definitions
alongside the identity's diagnostics. Questionnaire context is labeled as
observed usage across the collection. Definition mutation now fails
portable validation. A separate signed draft and finalization workflow
and multi-export dependency resolution remain open.

The refreshed explorer adds element-type and definition-status filters,
visible question wording, and catalog views derived from single XML exports.
The RDMO catalog view reaches 359 identities, with 188 definitions available
in the chosen export and 171 references unavailable there. The Animaldata
catalog view reaches 194 identities, all defined in its export. Playwright
checked scoped search in both, followed the RDMO catalog hierarchy, verified
type and status filters, and checked a shared detail page at 390 px.

## Evaluation

Use the graph as a portable representation for the static Terms explorer
first. Provenance, conflict detection, ordered membership, and lexical
search already work with reproducible builds and plain static hosting.
Bundle-specific defaults and dependency closure should remain visible to
editors before publishing a curated catalog selection. The generated full
official graph is about 22 MB, so larger public datasets would benefit from
smaller downloadable bundles and separate browser search indexes.

The experiments support continuing with AtomicServer and the browser SDK as
workbench candidates. The runtime can consume the catalog and query the
fixture bundle. A browser can read that graph and hold an Atomic draft
locally. The full catalog's commit import size and memory use point to
testing incremental imports before using the server as an editor's
refresh path. Multi-export resolution and a signed edit that generates a
new normalized definition with a verified XML round trip remain open.
General legacy migration,
automatic schema generation, custom query endpoints, and synchronization
remain open. A production workbench decision would need those findings and
additional browser portability testing.
