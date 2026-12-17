# Heuro land ontology and knowledge-graph representation

Files in this folder:

| file | what it is |
| --- | --- |
| `heuro_land_ontology.ttl` | OWL 2 ontology (TBox): 19 classes, 8 object properties, 77 datatype properties, with labels, domains, ranges and modelling notes (385 triples). |
| `heuro_kg.ttl` | Instance data (ABox) as RDF Turtle: 470 nodes / 469 edges, 7,507 triples. |
| `heuro_kg.jsonld` | The same RDF graph as JSON-LD (`@context` + `@graph`, 7,507 triples when parsed). JSON-LD preserves the `@en`/`@hi` language tags and `xsd:decimal`/`xsd:date` literal typing present in Turtle; Turtle remains the canonical serialization. |
| `kg_nodes.csv`, `kg_edges.csv` | Plain CSV mirrors of `heuro.kg_node` / `heuro.kg_edge` (properties as JSON strings). |

IRI scheme (opaque `urn:` because the repo has no permanent public namespace yet):

- ontology terms: `urn:heuro:ontology:{Term}` → prefix `ont:`
- entity instances: `urn:heuro:entity:{node_id}` → prefix `heuro:` (e.g. `heuro:P_118661_798`)
- reified edges: `urn:heuro:edge:{edge_id}` → prefix `edge:` (e.g. `edge:E_00004`)

## Diagram

```mermaid
classDiagram
    direction LR

    class AdministrativeUnit
    class State
    class District
    class Tehsil
    class Village
    class Parcel
    class Owner
    class Infrastructure
    class Road
    class RailwayStation
    class RailwayLine
    class WaterBody
    class PowerSubstation
    class PowerLine
    class ClimateObservation
    class ClimateSummary
    class SatelliteScene
    class DataGap
    class ProvenanceRecord

    AdministrativeUnit <|-- State
    AdministrativeUnit <|-- District
    AdministrativeUnit <|-- Tehsil
    AdministrativeUnit <|-- Village
    Infrastructure <|-- Road
    Infrastructure <|-- RailwayStation
    Infrastructure <|-- RailwayLine
    Infrastructure <|-- WaterBody
    Infrastructure <|-- PowerSubstation
    Infrastructure <|-- PowerLine

    District --> State : partOf
    Tehsil --> District : partOf
    Village --> Tehsil : partOf
    Parcel --> Village : locatedIn
    Parcel --> Owner : hasOwner [declared, 0 instances]
    Parcel --> Infrastructure : nearInfrastructure [distanceM]
    Parcel --> ClimateObservation : hasClimateObservation
    Parcel --> ClimateSummary : hasClimateSummary
    Parcel --> SatelliteScene : hasSatelliteScene
    Parcel --> DataGap : hasDataGap
    Village --> DataGap : hasDataGap
```

`ProvenanceRecord` is part of the ontology (and the relational `heuro.provenance` table) but is not materialised
as KG nodes: provenance is row-level audit metadata (`data/processed/provenance.csv`), not a graph entity.

## Classes and instance counts

| class | parent | description | instances in KG |
| --- | --- | --- | --- |
| `AdministrativeUnit` | — | abstract parent for coded administrative units | 0 |
| `State` | AdministrativeUnit | Uttar Pradesh (`09`) | 1 |
| `District` | AdministrativeUnit | Meerut (`138`) | 1 |
| `Tehsil` | AdministrativeUnit | Sardhana (`00732`) | 1 |
| `Village` | AdministrativeUnit | Mataur (`118661`, मटौर); centroid geometry; boundary unavailable | 1 |
| `Parcel` | — | khasra 798 (`P_118661_798`); anchor = village centroid; no cadastral polygon | 1 |
| `Owner` | — | right-holder from Khatauni; declared but zero instances (UP Bhulekh HTTP 503) | 0 |
| `Infrastructure` | — | abstract parent for deduplicated OSM infrastructure assets within 6 km | 0 |
| `Road` | Infrastructure | 3 named/referenced assets (NH-334, MDR-101W, Underpass) + 400 unnamed ways as individual assets | 403 |
| `RailwayStation` | Infrastructure | Daurala, New Daurala, New Sakoti | 3 |
| `RailwayLine` | Infrastructure | EDFC, unnamed broad-gauge rail, Meerut Metro, etc. | 5 |
| `WaterBody` | Infrastructure | Kali Nadi, canal, ditch, drain, stream assets | 5 |
| `PowerSubstation` | Infrastructure | Mataur 765 kV substation + two unnamed substations | 3 |
| `PowerLine` | Infrastructure | 132 / 220 / 400 / 765 / 800 kV transmission-line assets | 5 |
| `ClimateObservation` | — | daily NASA POWER record; primary window 2026-10-01..2026-10-31 only | 31 |
| `ClimateSummary` | — | aggregates over the 396-day context window 2025-10-01..2026-10-31 | 1 |
| `SatelliteScene` | — | NASA GIBS WMTS tile metadata (true colour, NDVI 8-day) | 2 |
| `DataGap` | — | evidenced missing data (source, URL, HTTP status, impact, resolution) | 7 |
| **total** | | | **470** |

## Object properties and edge counts

| property | domain → range | edges | comment |
| --- | --- | --- | --- |
| `partOf` | AdministrativeUnit → AdministrativeUnit | 3 | child → parent; declared `owl:TransitiveProperty`. Village→Tehsil, Tehsil→District, District→State. |
| `locatedIn` | Parcel → Village | 1 | parcel → revenue village. |
| `nearInfrastructure` | Parcel → Infrastructure | 424 | every deduplicated asset within 6 km; edge property `distanceM` (metres). |
| `hasClimateObservation` | Parcel → ClimateObservation | 31 | daily primary-window records; edge property `series`. |
| `hasClimateSummary` | Parcel → ClimateSummary | 1 | context-window aggregate; edge property `series`. |
| `hasSatelliteScene` | Parcel → SatelliteScene | 2 | edge property `observationDate`. |
| `hasDataGap` | Parcel / Village → DataGap | 7 | edge property `dataset`. Parcel-linked: GAP_001 (Bhulekh), GAP_003 (BhuNaksha 798), GAP_006 (AppEEARS). Village-linked: GAP_002 (GeoDashboard), GAP_004/GAP_005 (candidate khasras 800/1361), GAP_007 (OSM boundary). |
| `hasOwner` | Parcel → Owner | 0 | declared for completeness; **no assertion** because ownership is unknown. |
| `ownsParcel`? | — | — | inverse of `hasOwner` is not asserted either; add when ownership data exists. |

## Datatype properties (summary)

All datatype properties are declared in `ontology/heuro_land_ontology.ttl` with `rdfs:domain`, `rdfs:range` and comments.
Groups:

- **Identifiers and admin**: `stateCode`, `districtCode`, `tehsilCode`, `villageCode` (`xsd:string`, leading zeros preserved),
  `villageNameHi`, `blockName`, `censusAreaHa`, `centroidLat`, `centroidLon`, `boundaryStatus`, `nameStatus`, `geometryStatus`.
- **Parcel**: `parcelId`, `khasraNo`, `khataNo`, `khataStatus`, `areaValue`, `areaUnit`, `areaHa`, `areaStatus`,
  `anchorLat`, `anchorLon`, `dataStatus`.
- **Owner (unused so far)**: `ownerName`, `ownerNameHi`, `retrievalStatus`, `share`.
- **Infrastructure**: `assetType`, `assetClass`, `nameHi`, `ref`, `canonicalRef`, `aliasRef`, `nSourceFeatures`,
  `geometryType`, `distanceM`, `attributes` (JSON string of selected OSM tags). Alternate names are exported as
  `skos:altLabel` (one per value; `@hi` for Devanagari, `@en` otherwise).
- **Climate**: `observationDate` (`xsd:date`), `tempC`, `precipMm`, `solarMjM2Day`, `solarKwhM2`, `hadMissing`,
  `source`, `series`, `firstDate`, `lastDate`, `nDays`, `avgTempC`, `minTempC`, `maxTempC`, `totalPrecipMm`,
  `avgDailyPrecipMm`, `avgSolarMjM2Day`, `avgSolarKwhM2Day`, `daysWithMissingValues`.
- **Earth observation**: `layer`, `product`, `observationDate`, `tileMatrixSet`, `zoom`, `tileRow`, `tileCol`,
  `imagePath`, `sourceUrl`, `accessedDate`, `sha256`, `notes`.
- **Data gaps**: `dataset`, `entity`, `field`, `httpStatus` (`xsd:integer`), `observed`, `impact`, `resolution`,
  `attemptedUrl`.
- **Edge properties**: `distanceM`, `distanceBasis`, `parcelGeometryStatus`, `series`, `observationDate`, `dataset`.

The relational columns use `snake_case` (`solar_kwh_m2`); exports map them mechanically to camelCase
(`ont:solarKwhM2`). Unknown/absent values are simply omitted from the RDF (open-world), while the relational tables
keep explicit `NULL` + `*_status` columns and the `DataGap` nodes make the absence queryable.

## Edge properties: RDF reification

RDF triples cannot carry properties directly, so every edge that has properties (`distanceM`, `series`,
`observationDate`, `dataset`) is exported **twice**:

1. as a direct triple: `heuro:P_118661_798 ont:nearInfrastructure heuro:INF_SUBSTATION_MATAUR .`
2. as an `rdf:Statement` reification carrying the properties:

```turtle
edge:E_00004 a rdf:Statement ;
    rdf:subject heuro:P_118661_798 ;
    rdf:predicate ont:nearInfrastructure ;
    rdf:object heuro:INF_SUBSTATION_MATAUR ;
    ont:distanceM "65.9"^^xsd:decimal ;
    ont:distanceBasis "straight_line_geodesic_from_village_centroid_anchor" ;
    ont:parcelGeometryStatus "approximate_centroid_anchor" .
```

Property-less edges (`partOf`, `locatedIn`) are asserted as plain triples only. JSON-LD uses the same pattern
(`@id: "edge:E_00004", "@type": "rdf:Statement", rdf:subject/predicate/object, ont:distanceM`).

## Why a materialised property graph in PostgreSQL (and not Neo4j)?

- The brief asks for PostgreSQL/PostGIS modelling and allows "Postgres graph tables, RDF or NetworkX". Keeping the KG
  in the same PostGIS database means one transaction/connection, one dump, and **no second service to install**.
- The relational tables stay normalised (one table per entity: `parcel`, `owner`, `village`, `infrastructure`,
  `climate_observation`, …) and are the source of truth; `kg_node` / `kg_edge` are derived, rebuild-only tables
  (step 06 truncates and rebuilds them), so graph and relational views can never drift.
- Graph-shaped answers (Q6) are simple joins over `kg_edge` + `kg_node`; recursive hierarchy traversal is a
  `WITH RECURSIVE` query or the `partOf` transitive property in the ontology.
- RDF/OWL exports (`heuro_kg.ttl`, `heuro_kg.jsonld`, `heuro_land_ontology.ttl`) make the result portable to any
  triple store or OWL reasoner without changing the source-of-truth design. OWL RL-style inference could add
  `Village partOf District`, `Village partOf State`, `Parcel locatedIn Tehsil` from the transitive `partOf` and
  `locatedIn` composition; these implied edges are **not** stored, to keep asserted vs inferred facts separate.

## Node-selection rules for the KG

- Administration: the full 4-level chain for Mataur + the selected parcel.
- Infrastructure: **all 424 deduplicated assets** (403 roads incl. unnamed local ways, 21 non-road assets) are nodes
  with a `nearInfrastructure` edge carrying the PostGIS geodesic distance. The PNG and Mermaid diagram show only a
  readable subset (rule documented in the caption and in `scripts/07_export_graph.py`).
- Climate: the 31 daily observations of the brief's primary window are individual `ClimateObservation` nodes; the
  396-day context series is aggregated in the database view `v_climate_series_summary` and linked as one
  `ClimateSummary` node (avoids 396 near-duplicate leaf nodes while keeping every daily value in
  `heuro.climate_observation` and `data/processed/climate_observations.csv`).
- Earth observation: 2 `SatelliteScene` nodes (true colour, NDVI 8-day) — metadata only.
- Gaps: all 7 `DataGap` rows become nodes attached to the affected parcel or village.

## Validation

- `rdflib 7.6.0` parses `heuro_land_ontology.ttl` (385 triples), `heuro_kg.ttl` (7,507 triples) and
  `heuro_kg.jsonld` (7,507 triples — identical count to the Turtle serialisation).
- Every `ont:` class used as an `rdf:type` of an instance and every `ont:` predicate used in the instance graph is
  declared in the ontology (the only undeclared type is the built-in `rdf:Statement`).
- Instance counts equal the relational row counts (`outputs/load_summary.json`).
