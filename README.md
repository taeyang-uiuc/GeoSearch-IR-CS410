# GeoSearch-IR

![GeoSearch-IR pizza search showing a restaurant map, ranked results, and venue amenities](docs/images/pizza-search.png)

_Example: a pizza search near Las Vegas shows ranked restaurants, distance, and venue details such as kid friendliness and outdoor seating._

**A Hybrid Spatio-Textual Search Engine for Point-of-Interest Retrieval**  
CS 410 Term Project · Fall 2026

GeoSearch-IR finds restaurants that match both a keyword query and a location. It uses restaurant descriptions and reviews for text retrieval, then considers distance from the query location when ranking the results. The evaluation compares hybrid search with text-only and distance-only baselines.

## Team

- Taeyang Song (`taeyang4`), project coordinator
- Isaac Simms (`isimms2`)
- Suman Mookherjee (`sumanm2`)
- Swarvanu Sanyal (`ssanyal4`)

## Team work division

### Swarvanu Sanyal (`ssanyal4`) — Data, spatial indexing, and ranking direction

- Prepare the initial restaurant data for indexing.
- Implement the R-tree spatial index over restaurant coordinates.
- Define the distance-decay ranking function that reranks BM25-retrieved documents.
- Set the project's overall technical direction.

### Suman Mookherjee (`sumanm2`) — BM25 indexing and text retrieval

- Prepare the BM25 index over restaurant documents.
- Implement the method that queries documents through the BM25 index.

### Taeyang Song (`taeyang4`) — End-to-end hybrid query pipeline and evaluation contribution

- Implement the complete query mechanism.
- Apply spatial filtering first, then BM25 retrieval over the filtered restaurant documents.
- Rerank the filtered BM25 results with Swarvanu's spatial distance-decay function.
- Contributed to the evaluation by preparing 25 geo-keyword topics, pooling results, and benchmarking BM25, distance-only, and hybrid retrieval using proxy relevance grades. Independent human grading is pending.

### Isaac Simms (`isimms2`) — Evaluation data and results analysis

- Clean and prepare data for retrieval evaluation.
- Assess and analyze evaluation results to identify strengths and failure cases.
- Propose improvements based on the evaluation findings.

All teammates will fine-tune the algorithm, fix integration issues, and prepare the final report.

## Hybrid query integration

Taeyang's integration module is implemented in [`src/search/hybrid_search.py`](src/search/hybrid_search.py). It accepts a spatial candidate provider and a filtered BM25 search function, then performs the following steps.

1. Validates the query, coordinates, radius, and ranking weights.
2. Applies an exact great-circle radius check to R-tree candidates.
3. Sends eligible restaurant IDs to the shared BM25 search function, which applies a Lucene filter on the indexed `id` field.
4. Normalizes BM25 scores, applies a distance-decay score, and returns both the BM25 candidate order and deterministic top-k hybrid results, with names, addresses, distances, and component scores.

From the repository root, use Python 3.12 and Java 21. Set `JAVA_HOME` for your JDK if your environment does not already expose it. [Pyserini installation guide](https://github.com/castorini/pyserini#-installation)

```bash
python -m pip install 'pyserini==1.2.0' pandas rtree geopy flask
python -m src.text.bm25_search --build-only
python -m src.scripts.run_hybrid_query \
  --query 'pizza' --latitude 36.12 --longitude -115.17
```

The build writes `geosearch_work/index`. Use `--rebuild` on the build command after changing the corpus. For a custom index, pass `--lucene-index` to the query command and provide the matching `--jsonl` and `--csv` files. Run `python -m src.text.bm25_search` for interactive text-only search using the same index.

The hybrid CLI prints both rankings and a hybrid JSON array by default. Add `--json` to emit one JSON object with `bm25_ranking` and `hybrid_ranking` for scripts. Each result includes the restaurant ID, name, address, distance in meters, raw BM25 score, spatial score, and final score. The array order gives the rank. For evaluation runs, set `--top-k` and `--candidate-limit` to the desired return and candidate depths, with the candidate depth at least as large as the return depth. In JSON mode, a query with no eligible results returns two empty arrays.

To compare the two ranking orders without changing the geographic filter, run with `--spatial-weight 0` and a positive `--bm25-weight`. In this mode, the hybrid output follows the radius-filtered BM25 order exactly, including ties. The default weights remain 0.75 for BM25 and 0.25 for distance decay.

Run the integration tests with:

```bash
python -m unittest discover -s tests -v
```

## Dataset

The current implementation uses the restaurant-review CSV at [`src/resources/restaurant_reviews.csv`](src/resources/restaurant_reviews.csv) and the prepared collection at [`data/restaurants.jsonl`](data/restaurants.jsonl). The prepared collection contains 13,144 restaurant IDs. It uses the CSV's `business_id` as the Lucene `id`, and combines reviews and restaurant attributes in `contents`.

To regenerate the prepared collection from the checked-in CSV, run:

```bash
python -m src.scripts.prepare_lucene_docs --input src/resources --output data
```

## Search workflow

```mermaid
flowchart TD
    subgraph Offline["Offline indexing"]
        A["Restaurant review CSV"] --> B["Prepare Lucene JSONL"]
        B --> T["Lucene BM25 text index"]
        A --> S["R-tree spatial index"]
    end

    subgraph Online["Query-time retrieval"]
        Q["Keywords and query coordinates"] --> C["Find R-tree candidates and check radius"]
        S --> C
        C --> R["Run BM25 with eligible restaurant IDs"]
        T --> R
        Q --> R
        R --> H["Combine normalized BM25 and distance decay"]
        H --> O["Return top-k ranked venues"]
    end
```

The R-tree narrows the spatial search, then the pipeline applies a great-circle distance check. Lucene restricts BM25 results to the eligible IDs before returning the top text candidates. The hybrid ranker combines normalized BM25 with exponential distance decay.

## Retrieval evaluation

### Benchmark results

The [25 evaluation topics](evaluation/topics.tsv) span five cities. The pool contains 753 unique query–restaurant pairs.

| Retrieval method | MAP@10 ↑ | NDCG@10 ↑ | Median latency ↓ | p95 latency ↓ |
| --- | ---: | ---: | ---: | ---: |
| BM25 only | 0.008 | 0.020 | **0.65 ms** | **1.92 ms** |
| Distance only | 0.063 | 0.144 | 0.79 ms | 2.10 ms |
| Radius-filtered BM25 | 0.7384 | **0.840** | — | — |
| Hybrid | **0.7385** | 0.835 | 4.72 ms | 12.22 ms |

**The radius filter accounted for most of the gain over corpus-wide BM25.** With the same eligible venues and text candidates, distance reranking changed MAP@10 by less than 0.0001 and reduced NDCG@10 by 0.005. Across 25 topics, hybrid improved NDCG@10 on 8, tied on 9, and scored lower on 8.

The proxy rubric gives venues outside three miles a grade of 0. This favors methods that enforce the radius over corpus-wide BM25. Independent human grading is pending.

### Method and reproduction

The [25 evaluation topics](evaluation/topics.tsv) include cuisine and amenity requests. Each topic uses a three-mile radius for judging. The benchmark pools and deduplicates the top 10 results from four rankings:

- **BM25 only** searches the entire text index.
- **Distance only** returns the nearest venues within the radius.
- **Radius-filtered BM25** takes the first 10 candidates in BM25 order from the same search used for hybrid reranking. The runner extracts this order from the hybrid call, so there is no separate latency measurement.
- **Hybrid** reranks up to 50 radius-filtered BM25 candidates with the project's default weights and distance decay.

Run from the repository root after building the Lucene index as described above:

```bash
python -m evaluation.run
```

The runner also verifies on all 25 topics that zero spatial weight reproduces the top 10 radius-filtered BM25 results in order. This check runs outside latency measurements.

The [results directory](evaluation/results) contains each ranking, pooled proxy grades, per-topic scores, and aggregate metrics. MAP@10 treats grades 1 and 2 as relevant and uses the full pool for the relevance denominator. NDCG@10 uses graded gains. Median and p95 latency summarize three warmed retrieval calls per topic per system, excluding index setup, HTTP, and rendering. Timings are from one macOS arm64 run with Java 21.

### Relevance judgments

Proxy grades use the dataset's cuisine label, distance, and requested amenity. An out-of-radius venue or cuisine mismatch scores 0. A matching venue within the radius scores 1 if the requested amenity is absent or unconfirmed, and 2 if all requested criteria are met. These grades measure agreement with the dataset fields. Cuisine labels can be coarse, missing amenities can be unknown, and indexing similar attributes can favor text retrieval. Independent human grading is still pending.

For human grading, copy the [judging sheet](evaluation/results/judging_pool.tsv), which omits system names and ranks. Use the topic, distance, venue evidence, and applicable review evidence to assign 0 (irrelevant), 1 (partially relevant), or 2 (highly relevant). Fill every `human_grade` cell, then score the saved runs:

```bash
python -m evaluation.score_human path/to/completed-judgments.tsv
```

During judging, use `--check` to report overall and per-topic coverage. Blank grades are allowed for this check. The scorer requires a valid grade for every pair before computing metrics.

```bash
python -m evaluation.score_human path/to/in-progress-judgments.tsv --check
```

## Setup

### Dependencies

For the geographic utilities, install:

```bash
python -m pip install pandas rtree geopy simplekml
```

### Geo pipeline

All scripts are run from the repo root.

**1. Build the RTree spatial index**

Reads `src/resources/restaurant_reviews.csv`, indexes all venues with valid coordinates, and runs a sample nearby query to verify the index.

```bash
python src/geo/create_geo_index.py
```

**2. Create GeoJSON from CSV**

Reads lat/lon and metadata from the CSV and writes a GeoJSON FeatureCollection.

```bash
python src/geo/create_geojson_from_pose.py
```

Output: `src/resources/restaurant_reviews.geojson`

**3. Create KML from GeoJSON**

Reads the GeoJSON and writes a KML file with floating pins at 10 m above ground and vertical extrusion lines to the surface.

```bash
python src/geo/create_kml_from_geojson.py
```

Output: `src/resources/restaurant_reviews.kml`

---

## Web app

The validation webapp plots all 13,144 restaurants on an interactive Leaflet map and lets you run hybrid searches visually.

**1. Install Flask**

```bash
python -m pip install flask
```

**2. Build the BM25 index** (skip if `geosearch_work/index` already exists)

```bash
python -m src.text.bm25_search --build-only
```

**3. Start the server**

```bash
conda activate pyserini
python -m src.webapp.app
```

Then open `http://localhost:5000` in your browser.

Use the same Python 3.12 / Java 21 environment as the hybrid CLI. The first search initializes Pyserini and loads the spatial data. Later searches reuse the R-tree and restaurant metadata. Restart the server after regenerating data or rebuilding the index.

An invalid query parameter returns a JSON error with HTTP 400. Candidate Limit accepts integers from 1 through 500 and controls how many BM25 matches enter reranking. Top K accepts integers from 1 through 50 and controls how many results each tab highlights on the map. If the Lucene index is missing, the app returns HTTP 503 with the build command. Other search failures return a JSON error while the server log records the underlying exception. If port 5000 is occupied, run `python -m flask --app src.webapp.app run --port 5001` and open `http://localhost:5001`.

**Features**

- All restaurants appear as grey dots on load (canvas-rendered for performance)
- Click anywhere on the map to set that position as your query location
- Use **My Location** to fill lat/lon from the browser's geolocation API
- Search form accepts: query text, latitude, longitude, radius (miles), Top K, and Candidate Limit
- The sidebar compares **Hybrid Ranking** with **BM25 Only**. Both tabs use the same radius-filtered candidate pool. The BM25 tab shows the original text score order, and the hybrid tab shows the order after distance reranking.
- Clicking a sidebar card zooms the map to that restaurant and opens its popup
- Map popups prioritize the restaurant name and address. Search-result popups show distance and BM25/spatial/final scores; other restaurant popups show rating and review count. Expand **Venue amenities** to inspect available attributes such as takeout, outdoor seating, Wi-Fi, alcohol, and noise level.
- Ranked result cards show kid friendliness and outdoor seating as **Yes**, **No**, or **unknown**, based on the dataset.
- **Save State** captures the last completed query, coordinates, parameters, and both rankings to `localStorage` for later reload
- Saved states capture the last completed search. Searches and saved-state loading wait for restaurant markers to load, and older search responses are ignored after a newer search starts.
- Enter an optional saved-search name in the sidebar, then click Save State. Saving uses the page controls and works in browsers that disable JavaScript prompt dialogs.

---

## Course submissions

- **Progress report** — [PDF](output/pdf/GeoSearch-IR_Progress_Report.pdf)
- **Project code and documentation** — submission link pending
- **Project presentation** — submission link pending

`#SpatioTextualSearch` `#GeoAwareRanking` `#SpatialIndexing` `#POIRetrieval` `#HybridSearch`
