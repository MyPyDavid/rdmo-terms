# rdmo-terms

`rdmo-terms` provides a searchable, filterable view of the RDMO catalog. This
repository currently contains the established static Terms website and an
experimental Atomic Data pipeline for inspecting and presenting RDMO XML.

## Why this work exists

RDMO catalogs are maintained as XML in
[`rdmo-catalog`](https://github.com/rdmorganiser/rdmo-catalog). The existing
website makes catalog content easier to find. The Atomic Data prototype asks
whether the same content can also be represented as a typed, portable graph
that keeps its source evidence visible. That representation makes it easier to
review repeated or conflicting definitions, follow relationships, and assess
future editing and server options without changing the catalog source files.
It is an experiment, not yet a replacement for the existing website or an
editing system.

## What the prototype does

The `rdmo-terms atomic` commands:

1. **Inspect and convert XML.** Parse selected RDMO XML safely, preserve each
   source occurrence and its location, group occurrences by their declared
   identity, and normalize supported element types into versioned definitions.
2. **Build a typed graph.** Emit JSON-AD resources, an Atomic ontology,
   portable JSON Schemas, a manifest, and diagnostics. Ordered relationships,
   source variants, and missing or unsupported data remain visible.
3. **Validate and render.** Check graph types, required values, links, and
   fingerprints, then build a static explorer from the generated artifacts.
   The explorer supports search, type and status filters, identity details,
   source evidence, and catalog views derived from an individual XML export.
4. **Probe backend options.** Optional commands project a graph for a
   disposable AtomicServer. Experiments also check server imports and exports,
   browser queries, and local draft persistence. These are evaluation tools,
   not a production service.

The maintained `rdmorganiser/` catalog tree and community `shared/` tree can be
converted as separate collections. A catalog view follows the links declared
by one selected Catalog definition and uses definitions from that XML file;
it shows references that are unavailable within that file instead of silently
combining definitions from other exports.

## Install and run

Use Python 3.12 or later. From this directory:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
```

The established website commands use `CATALOG_PATH` from a `.env` file:

```dotenv
CATALOG_PATH=../rdmo-catalog/rdmorganiser
```

```sh
rdmo-terms build
rdmo-terms serve
```

For a manual build hosted under a subpath, set `BASE_URL` to that path,
for example `BASE_URL=/rdmo-terms rdmo-terms build`. The default is `/`.
The GitHub Actions workflow gets the path from GitHub Pages automatically.
The static Atomic explorer uses relative links and assets.

The Atomic converter defaults to the fixture XML in the sibling `rdmo`
checkout. It can also convert the sibling catalog checkout. For example:

```sh
rdmo-terms atomic inspect --output build/atomic-audit
rdmo-terms atomic convert --group small --output build/atomic-small
rdmo-terms atomic validate --input build/atomic-small
rdmo-terms atomic render --input build/atomic-small --output build/fixture-host/terms
python -m http.server 18764 --bind 127.0.0.1 --directory build/fixture-host
```

Open <http://127.0.0.1:18764/terms/> to browse the fixture explorer. To build
the maintained catalog and one file-scoped catalog view:

```sh
revision=$(git -C ../rdmo-catalog rev-parse HEAD)
rdmo-terms atomic convert --source ../rdmo-catalog --file rdmorganiser \
  --namespace rdmorganiser/rdmo-catalog --revision "$revision" --output build/corpus-official
rdmo-terms atomic render --input build/corpus-official --output build/catalog-site/terms \
  --title 'RDMO Catalog · Maintained collection' \
  --catalog-export rdmorganiser/questions/questions-rdmo.xml
python -m http.server 18764 --bind 127.0.0.1 --directory build/catalog-site
```

For the full set of conversion options, shared collection commands, validation
modes, AtomicServer experiments, and current limitations, see the
[prototype guide](docs/atomic-data-prototype.md). The
[experiment log](docs/atomic-data-experiment-log.md) records measurements and
verification results. Prototype outputs are generated under `build/` and are
not committed catalog data.

## Existing website commands

```sh
rdmo-terms build     # index, elements, element, static, and assets
rdmo-terms index     # create the HTML and JSON index
rdmo-terms elements  # create one HTML and JSON file per module
rdmo-terms element   # create one HTML and JSON file per element
rdmo-terms static    # copy static files to the public directory
rdmo-terms assets    # download third-party assets
rdmo-terms clean     # remove the public directory
rdmo-terms serve     # serve the public directory at http://localhost:4000
```
