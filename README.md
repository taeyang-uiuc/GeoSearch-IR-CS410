# GeoSearch-IR

![GeoSearch-IR pizza search showing the Moderate profile, map radius, and Hybrid Ranking and BM25 Only tabs](docs/images/pizza-search.png)

_A pizza search near Las Vegas using the Moderate (20 mi) profile. The map shows the search radius, and the results include distance, ranking scores, and venue amenities._

**A Hybrid Spatio-Textual Search Engine for Point-of-Interest Retrieval**  
CS 410 Term Project · Fall 2026

GeoSearch-IR finds restaurants that match both a keyword query and a location. It uses restaurant descriptions and reviews for text retrieval, then considers distance from the query location when ranking the results. The evaluation measures how well the hybrid ranker adapts to three real-world user profiles — Lazy, Moderate, and Foodie — that differ in how far they will drive and how much they value food quality over proximity.

## Team

- Taeyang Song (`taeyang4`), project coordinator
- Isaac Simms (`isimms2`)
- Suman Mookherjee (`sumanm2`)
- Swarvanu Sanyal (`ssanyal4`)

## Team work division

### Swarvanu Sanyal (`ssanyal4`) — Data, spatial indexing, and ranking direction

- Prepare the initial restaurant data for indexing.
- Implement the R-tree spatial index over restaurant coordinates.
- Create a UI to manually verify the restaurant recommendations which takes user'r current location, renders the entire restaurant db on leaflet map and then also highlights the recommendation restaurants on the same map. 
- Set the project's overall technical direction.

### Suman Mookherjee (`sumanm2`) — BM25 indexing and text retrieval

- Prepare the BM25 index over restaurant documents.
- Implement the method that queries documents through the BM25 index.
- Enhance restaurant finder webapp for supporting profile based restaurant search

### Taeyang Song (`taeyang4`) — End-to-end hybrid query pipeline and evaluation contribution

- Implement the complete query mechanism.
- Apply spatial filtering first, then BM25 retrieval over the filtered restaurant documents.
- Rerank the filtered BM25 results with Swarvanu's spatial distance-decay function.
- Contributed to the evaluation by preparing 25 geo-keyword topics, pooling results, and benchmarking BM25, distance-only, and hybrid retrieval using proxy relevance grades. 

### Isaac Simms (`isimms2`) — Evaluation data and results analysis

- Clean and prepare data for retrieval evaluation.
- Assess and analyze evaluation results to identify strengths and failure cases.
- Propose improvements based on the evaluation findings.
- Performed independent human grading.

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

When you pass `--profile lazy`, `--profile moderate`, or `--profile foodie`, the hybrid CLI uses the effective search radius as the default distance decay scale, matching the web app and profile benchmark. A manual `--radius-miles` changes that default. Use `--decay-scale-miles` to override the scale independently. Without a profile, the default scale is 5 miles.

The build writes `geosearch_work/index`. Use `--rebuild` on the build command after changing the corpus. For a custom index, pass `--lucene-index` to the query command and provide the matching `--jsonl` and `--csv` files. Run `python -m src.text.bm25_search` for interactive text-only search using the same index.

The hybrid CLI prints both rankings and a hybrid JSON array by default. Add `--json` to emit one JSON object with `bm25_ranking` and `hybrid_ranking` for scripts. Each result includes the restaurant ID, name, address, distance in meters, raw BM25 score, spatial score, and final score. The array order gives the rank. For evaluation runs, set `--top-k` and `--candidate-limit` to the desired return and candidate depths, with the candidate depth at least as large as the return depth. In JSON mode, a query with no eligible results returns two empty arrays.

To compare the two ranking orders without changing the geographic filter, run with `--spatial-weight 0` and a positive `--bm25-weight`. In this mode, the hybrid output follows the radius-filtered BM25 order exactly, including ties. The default weights remain 0.75 for BM25 and 0.25 for distance decay.

Run the integration tests with:

```bash
python -m unittest discover -s tests -v
```

## Dataset

The source is the [Hugging Face `yav1327/restaurant_reviews` dataset](https://huggingface.co/datasets/yav1327/restaurant_reviews). The [data preparation notebook](src/notebooks/restaurant_data_analysis.ipynb) reads `hf://datasets/yav1327/restaurant_reviews/data/train-00000-of-00001.parquet` and exports the restaurant-review CSV.

The checked-in [CSV](src/resources/restaurant_reviews.csv), [Lucene JSONL collection](data/restaurants.jsonl), and [map GeoJSON](src/resources/restaurant_reviews.geojson) contain the same **13,144 unique restaurant IDs**. The CSV’s `business_id` is used as the Lucene `id` and joins the map features to ranked results. The JSONL `contents` field combines reviews and venue attributes. The checked-in files let you run the project without downloading the source dataset again.

Preparation cleans the raw text with [`src/text_cleaning.py`](src/text_cleaning.py): it decodes byte-literal names and addresses, fixes escaped UTF-8 characters, drops `nan` address parts, and removes literal `\n` sequences from reviews. Each document's `contents` starts with the venue name and lists only the amenities a venue has (outdoor seating, groups, kids, takeout, reservations, delivery, valet). Amenities that are false or missing are left out. The same name and address cleaning applies to the GeoJSON and KML files built by the geo pipeline.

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
    end

    subgraph Online["Query-time retrieval"]
        A --> S["In-memory R-tree built from coordinates"]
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

### Evaluation strategy

Text-only and distance-only retrieval are not meaningful baselines for this problem — a real user always cares about both food quality and proximity, just in different proportions. The evaluation therefore models three user profiles that reflect genuine trade-offs:

| Profile | Max radius | BM25 weight | Spatial weight | Interpretation |
| --- | ---: | ---: | ---: | --- |
| **Lazy** | 10 miles | 0.25 | 0.75 | Prefers nearby venues; will compromise on cuisine quality to avoid a long drive |
| **Moderate** | 20 miles | 0.50 | 0.50 | Balanced trade-off between food quality and driving distance |
| **Foodie** | 25 miles | 0.75 | 0.25 | Will drive further for the best match; text relevance dominates ranking |

Two things change between profiles: the maximum radius the user is willing to drive, and the relative weight given to text relevance versus proximity within that radius. Each profile generates its own relevance judgments (qrels) because a venue just outside the Lazy radius is irrelevant to that user but may be relevant to a Foodie.

### Benchmark results

The [25 evaluation topics](evaluation/topics.tsv) span five cities (Las Vegas, Toronto, Phoenix, Charlotte, Pittsburgh) and cover cuisine and amenity requests.

| Profile | MAP@10 ↑ | NDCG@10 ↑ | Median latency ↓ | p95 latency ↓ |
| --- | ---: | ---: | ---: | ---: |
| Lazy (10 mi, spatial-heavy) | 0.889 | 0.913 | 7.7 ms | 12.9 ms |
| Moderate (20 mi, balanced) | 0.935 | 0.961 | 11.1 ms | 16.3 ms |
| Foodie (25 mi, text-heavy) | 0.944 | 0.964 | 11.2 ms | 16.6 ms |

Foodie has the highest reported MAP@10 and NDCG@10, each measured under its own settings. The profiles differ in radius, ranking weights, and judging pool, and each pool contains only that profile's own top 10. This comparison therefore cannot isolate which of these factors drove the difference, and it does not show that one profile retrieves better than another. Latency scales with radius as more R-tree candidates enter the pipeline.

The full per-topic breakdown and a PDF report are in [`evaluation/results/profiles/`](evaluation/results/profiles/) and [`output/pdf/GeoSearch-IR_Profile_Report.pdf`](output/pdf/GeoSearch-IR_Profile_Report.pdf).

[`docs/evaluation_analysis.md`](docs/evaluation_analysis.md) analyzes these results in depth. It covers strong and failing queries, a live walkthrough of the web app, limits of the proxy grading and pooling, and a benchmarked change to BM25 normalization.

### Method and reproduction

The [25 evaluation topics](evaluation/topics.tsv) include cuisine and amenity requests. Each profile runs the hybrid pipeline with its own radius, BM25 weight, and spatial weight. Up to 50 radius-filtered BM25 candidates enter reranking and the top 10 are returned.

Run from the repository root after building the Lucene index as described above:

```bash
python -m evaluation.run_profiles
```

Results are written to `evaluation/results/profiles/{lazy,moderate,foodie}/` — each containing `runs.json`, `qrels.json`, `metrics.json`, and a `judging_pool.tsv`. The aggregate `all_profiles.json` is written to `evaluation/results/profiles/`.

To regenerate the PDF report from saved results:

```bash
python -m evaluation.report
```

MAP@10 treats grades 1 and 2 as relevant and uses the full pool for the relevance denominator. NDCG@10 uses graded gains. Median and p95 latency summarize three warmed retrieval calls per topic, excluding index setup, HTTP, and rendering. Timings are from one macOS arm64 run with Java 21.

### Relevance judgments

Proxy grades use the dataset's cuisine label, distance from the query point, and the requested amenity. A venue outside the profile's radius or with a mismatched cuisine label scores 0. A matching in-radius venue scores 1 if the requested amenity is absent or unconfirmed, and 2 if all requested criteria are met. Because each profile uses a different radius, the same venue can be relevant under Foodie but irrelevant under Lazy — so qrels are generated separately per profile.

Cuisine labels can be coarse and missing amenities may be unknown. A human-graded sample of 5 topics is in [`evaluation/results/human_sample/judging_pool.tsv`](evaluation/results/human_sample/judging_pool.tsv); its 148 pooled venues include 100 inside the 3-mile radius, which were graded by hand, and 48 outside it, which were graded 0 by rule. Human and proxy grades agree exactly on 65% of the 100 hand-graded venues, and [`docs/evaluation_analysis.md`](docs/evaluation_analysis.md#human-grading-sample) compares the scores. Score it against the 3-mile runs with `python -m evaluation.score_human evaluation/results/human_sample/judging_pool.tsv --allow-subset`. Grading all 25 topics is still pending.

For human grading, copy a judging pool (such as `evaluation/results/judging_pool.tsv`, or a profile pool like `evaluation/results/profiles/foodie/judging_pool.tsv` with an added `human_grade` column). Assign 0 (irrelevant), 1 (partially relevant), or 2 (highly relevant) in the `human_grade` column, then score the saved runs. By default, the scorer requires a grade for every pooled venue in every topic. To score a partial sheet, pass `--allow-subset`. The scorer then skips topics with no grades, still requires every venue in each graded topic, and reports how many topics it scored.

```bash
python -m evaluation.score_human path/to/graded_foodie_pool.tsv \
  --runs evaluation/results/profiles/foodie/runs.json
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

**1. Set up the environment**

Use the Python 3.12 and Java 21 environment and install all dependencies listed in [Hybrid query integration](#hybrid-query-integration).

**2. Build the BM25 index**

On a fresh checkout, run the command below. If you already have an index built from an earlier corpus, add `--rebuild`.

```bash
python -m src.text.bm25_search --build-only
```

**3. Start the server**

```bash
python -m src.webapp.app
```

Then open `http://localhost:5000` in your browser.

Use the same Python 3.12 / Java 21 environment as the hybrid CLI. The first search initializes Pyserini and loads the spatial data. Later searches reuse the R-tree and restaurant metadata. Restart the server after regenerating data or rebuilding the index.

An invalid query parameter returns a JSON error with HTTP 400. Candidate Limit accepts integers from 1 through 500 and controls how many BM25 matches enter reranking. Top K accepts integers from 1 through 50 and controls how many results each tab highlights on the map. If the Lucene index is missing, the app returns HTTP 503 with the build command. Other search failures return a JSON error while the server log records the underlying exception. If port 5000 is occupied, run `python -m flask --app src.webapp.app run --port 5001` and open `http://localhost:5001`.

**Features**

- All restaurants appear as grey dots on load (canvas-rendered for performance)
- Click anywhere on the map to set that position as your query location
- Use **My Location** to fill lat/lon from the browser's geolocation API
- Search form accepts: query text, latitude, longitude, profile (Lazy, Moderate, or Foodie), Top K, and Candidate Limit
- The sidebar compares **Hybrid Ranking** with **BM25 Only**. Both tabs use the same radius-filtered candidate pool. The BM25 tab shows the original text score order, and the hybrid tab shows the order after distance reranking.
- Clicking a sidebar card zooms the map to that restaurant and opens its popup
- Map popups prioritize the restaurant name and address. Search-result popups show distance and BM25/spatial/final scores; other restaurant popups show rating and review count. Expand **Venue amenities** to inspect available attributes such as takeout, outdoor seating, Wi-Fi, alcohol, and noise level.
- Ranked result cards show kid friendliness and outdoor seating as **Yes**, **No**, or **unknown**, based on the dataset.
- **Save State** captures the last completed query, coordinates, parameters, and both rankings to `localStorage` for later reload
- Saved states capture the last completed search. Searches and saved-state loading wait for restaurant markers to load, and older search responses are ignored after a newer search starts.
- Enter an optional saved-search name in the sidebar, then click Save State. Saving uses the page controls and works in browsers that disable JavaScript prompt dialogs.

---

## AI assistance disclosure

The project team originated the idea and developed the project design. During implementation, the team used AI coding assistants, including Claude Sonnet, Claude Opus, and OpenAI Codex (GPT), to help write and refine the code.

## Course submissions

- **Progress report** — [PDF](output/pdf/GeoSearch-IR_Progress_Report.pdf)
- **Profile evaluation report** — [PDF](output/pdf/GeoSearch-IR_Profile_Report.pdf)
- **Project proposal and submission page** — [TextData](https://textdata.org/submissions/6ac71f5ca8567d79c2f6f107)
- **Software tutorial and presentation** — [Illinois Media Space](https://mediaspace.illinois.edu/media/t/1_p8fi1taj)

`#SpatioTextualSearch` `#GeoAwareRanking` `#SpatialIndexing` `#POIRetrieval` `#HybridSearch`
