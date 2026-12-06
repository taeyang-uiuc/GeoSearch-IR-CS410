# GeoSearch-IR System Evaluation Analysis

## Executive Summary

This report evaluates the retrieval behavior, ranking quality, and end-user output of GeoSearch-IR across its 25-topic 3-mile benchmark, its 3-profile evaluation suite, and a live walkthrough of the Flask search API.

Across the 25-topic 3-mile benchmark, geographic filtering combined with BM25 is the primary driver of retrieval quality. Unfiltered `bm25` (`MAP@10 = 0.0069`, `NDCG@10 = 0.0240`) and `distance` alone (`MAP@10 = 0.0588`, `NDCG@10 = 0.1333`) fail to return locally relevant venues. Combining both signals in `radius_bm25` (`MAP@10 = 0.7689`, `NDCG@10 = 0.8899`) and `hybrid` (`MAP@10 = 0.7660`, `NDCG@10 = 0.8865`) retrieves strong cuisine and amenity matches in most cities.

Across the system, key gaps appear in ranking, evaluation design, and user experience. Retrieval errors stem from overlapping Yelp cuisine labels, noisy review mentions, missing amenity fields, and single-term BM25 dominance, while offline scores are skewed by distance-blind proxy grades and single-system pooling in the 3-profile harness. In practice, 41.2% of top-10 benchmark results and 33.3% of live API walkthrough results are permanently closed venues with no closed indicator in the web interface. As a concrete improvement, replacing min-max BM25 normalization with `score / max_score` keeps topical NDCG@10 steady while cutting mean top-10 distance by 18.6% across the 25 topics and mean top-5 distance by 85.5% on a Las Vegas `pizza` search.

---

## Evaluation Overview

GeoSearch-IR currently has two complementary evaluation harnesses built on the same 25 geo-keyword topics (`evaluation/topics.tsv`) across five cities (Las Vegas, Toronto, Phoenix, Charlotte, and Pittsburgh).

The first harness (`evaluation/run.py`) compares four retrieval methods: unfiltered `bm25`, `distance`, `radius_bm25`, and `hybrid`. It fixes a 3-mile radius (4,828 m) and a 5-mile exponential distance-decay scale, with `bm25_weight = 0.75`, `spatial_weight = 0.25`, `candidate_limit = 50`, and `top_k = 10`. For each topic, the harness pools the union of all four top-10 lists (748 venue-topic pairs total, mean 29.92 per topic) and assigns proxy relevance grades: `0` if out of radius or wrong label, `1` if the label matches without the requested amenity, and `2` if both label and amenity match.

The second harness (`evaluation/run_profiles.py`) evaluates the `hybrid` ranker under three user profiles: `lazy` (10 miles, `0.25` BM25 / `0.75` spatial), `moderate` (20 miles, `0.50` / `0.50`), and `foodie` (25 miles, `0.75` / `0.25`). It sets the distance-decay scale equal to each profile's radius. Unlike the first harness, each topic's judging pool comes solely from that profile's own top-10 output (250 pairs per profile, 10 per topic).

### Aggregate Benchmark Comparison

| Harness and Method | MAP@10 | NDCG@10 | Median Latency (ms) | p95 Latency (ms) |
| --- | ---: | ---: | ---: | ---: |
| 3 mi `bm25` (unfiltered) | 0.0069 | 0.0240 | 0.31 | 1.65 |
| 3 mi `distance` | 0.0588 | 0.1333 | 0.53 | 1.61 |
| 3 mi `radius_bm25` | 0.7689 | 0.8899 | - | - |
| 3 mi `hybrid` | 0.7660 | 0.8865 | 2.79 | 8.05 |
| Profile `lazy` (10 mi) | 0.8887 | 0.9130 | 7.67 | 12.86 |
| Profile `moderate` (20 mi) | 0.9350 | 0.9614 | 11.09 | 16.26 |
| Profile `foodie` (25 mi) | 0.9435 | 0.9637 | 11.21 | 16.56 |

### All-25 Topic Coverage and Metrics

The table below lists total corpus-eligible venues matching each topic's target `label` (`lbl`) and `label + attribute` (`+attr`) at 3, 10, 20, and 25 miles. It pairs those counts with 3-mile (`RBM25` = `radius_bm25`, `Hyb` = `hybrid`) and 3-profile (`Lazy`, `Mod` = `moderate`, `Foodie`) `AP@10 / NDCG@10` scores. Where no amenity attribute is requested, the `label` and `label + attribute` counts are identical and shown as a single number.

| ID | Query | Eligible 3 mi (lbl / +attr) | Eligible 10 / 20 / 25 mi (lbl) | RBM25 (AP / NDCG) | Hyb (AP / NDCG) | Lazy (AP / NDCG) | Mod (AP / NDCG) | Foodie (AP / NDCG) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LV01 | italian restaurant | 70 | 218 / 235 / 237 | 0.714 / 1.000 | 0.714 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| LV02 | japanese restaurant | 57 | 157 / 163 / 164 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| LV03 | mexican food with outdoor seating | 98 / 34 | 421 / 464 / 466 | 0.769 / 1.000 | 0.769 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| LV04 | kid friendly american diner | 121 / 71 | 374 / 411 / 416 | 0.660 / 0.720 | 0.625 / 0.708 | 0.881 / 0.940 | 0.878 / 0.950 | 0.906 / 0.967 |
| LV05 | chinese takeout | 75 / 64 | 197 / 221 / 221 | 0.833 / 1.000 | 0.833 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| TO01 | japanese restaurant | 141 | 249 / 402 / 416 | 0.909 / 1.000 | 0.909 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| TO02 | italian dinner with reservations | 197 / 125 | 322 / 484 / 504 | 0.769 / 1.000 | 0.769 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| TO03 | mediterranean takeout | 71 / 64 | 130 / 230 / 246 | 0.909 / 0.853 | 0.909 / 0.853 | 1.000 / 0.891 | 1.000 / 0.891 | 1.000 / 0.891 |
| TO04 | asian fusion restaurant | 47 | 69 / 119 / 124 | 0.737 / 0.849 | 0.716 / 0.841 | 0.907 / 0.967 | 0.977 / 0.994 | 1.000 / 1.000 |
| TO05 | modern canadian restaurant | 106 | 173 / 241 / 255 | 0.799 / 0.931 | 0.809 / 0.934 | 0.982 / 0.995 | 1.000 / 1.000 | 0.876 / 0.950 |
| PH01 | mexican restaurant | 79 | 412 / 796 / 856 | 0.667 / 1.000 | 0.667 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| PH02 | italian delivery | 17 / 3 | 132 / 361 / 420 | 0.906 / 0.957 | 0.878 / 0.902 | 0.878 / 0.876 | 0.928 / 0.978 | 0.947 / 0.985 |
| PH03 | new american restaurant | 46 | 184 / 363 / 409 | 0.714 / 1.000 | 0.714 / 1.000 | 0.989 / 0.997 | 0.788 / 0.924 | 0.725 / 0.889 |
| PH04 | thai takeout | 4 / 4 | 22 / 57 / 65 | 1.000 / 1.000 | 1.000 / 1.000 | 0.877 / 0.958 | 1.000 / 1.000 | 1.000 / 1.000 |
| PH05 | kid friendly american restaurant | 30 / 22 | 219 / 543 / 626 | 0.025 / 0.127 | 0.086 / 0.274 | 0.000 / 0.000 | 0.375 / 0.608 | 0.365 / 0.530 |
| CH01 | american diner | 50 | 153 / 308 / 334 | 0.292 / 0.441 | 0.250 / 0.414 | 0.567 / 0.786 | 0.757 / 0.891 | 0.895 / 0.967 |
| CH02 | mediterranean takeout | 9 / 8 | 23 / 34 / 34 | 0.989 / 0.995 | 0.963 / 0.980 | 0.963 / 0.968 | 1.000 / 0.998 | 1.000 / 0.978 |
| CH03 | kid friendly italian restaurant | 19 / 10 | 53 / 137 / 148 | 0.963 / 0.947 | 0.977 / 0.939 | 0.989 / 0.926 | 1.000 / 0.947 | 1.000 / 0.985 |
| CH04 | japanese restaurant | 10 | 29 / 55 / 57 | 0.852 / 0.922 | 0.879 / 0.931 | 0.959 / 0.989 | 1.000 / 1.000 | 1.000 / 1.000 |
| CH05 | italian restaurant | 19 | 53 / 137 / 148 | 0.809 / 0.934 | 0.909 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| PI01 | new american restaurant | 58 | 130 / 163 / 163 | 0.491 / 0.788 | 0.433 / 0.695 | 0.705 / 0.854 | 0.766 / 0.892 | 0.874 / 0.949 |
| PI02 | chinese delivery | 16 / 6 | 68 / 91 / 91 | 0.970 / 0.962 | 0.970 / 0.959 | 1.000 / 0.886 | 1.000 / 0.996 | 1.000 / 1.000 |
| PI03 | thai restaurant | 3 | 21 / 24 / 24 | 1.000 / 1.000 | 1.000 / 1.000 | 0.867 / 0.947 | 1.000 / 1.000 | 1.000 / 1.000 |
| PI04 | italian restaurant with outdoor seating | 45 / 15 | 137 / 186 / 186 | 0.890 / 0.975 | 0.800 / 0.909 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| PI05 | kid friendly american diner | 61 / 27 | 197 / 271 / 271 | 0.554 / 0.848 | 0.571 / 0.824 | 0.654 / 0.845 | 0.906 / 0.967 | 1.000 / 1.000 |

Notice the wide spread in candidate density across cities. Within 3 miles, `PI03` has only 3 eligible Thai venues and `PH04` has only 4 eligible Thai takeout venues, whereas `TO02` has 197 Italian venues (125 with reservations) and `TO01` has 141 Japanese venues. That density gap directly affects how AP@10 behaves under Cranfield pooling and how sensitive each query is to noise from unrelated reviews.

---

## High-Performing Queries

When a query uses a lexically distinct cuisine term (`japanese`, `thai`, `italian`, `mexican`) and any requested amenity maps cleanly to indexed text (`takeout`, `reservations`), GeoSearch-IR retrieves accurate top-10 lists across all five cities. Below are five consistently strong queries spanning both cuisine-only and cuisine-plus-amenity intents, with live `bm25_score`, `spatial_score`, and `final_score` values from the Lucene index.

### 1. LV02: `japanese restaurant` (Las Vegas, cuisine-only)

LV02 has 57 eligible Japanese venues within 3 miles and achieves `AP@10 = 1.000` and `NDCG@10 = 1.000` for both `radius_bm25` and `hybrid`. Every venue in the top 10 carries the `japanese` label, and the term `japanese` has clean IDF separation from other cuisines in the candidate pool (BM25 range `1.184` to `2.205` across 50 candidates).

| Hyb Rank | RBM25 Rank | Venue | Dist (m) | Label | Grade | BM25 | Spatial | Final | Open |
| ---: | ---: | --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| 1 | 2 | Togoshi Ramen | 2,289 | japanese | 2 | 2.191 | 0.752 | 0.928 | No |
| 2 | 1 | Tokyo Japanese Restaurant | 3,705 | japanese | 2 | 2.205 | 0.631 | 0.908 | No |
| 3 | 3 | Okada | 850 | japanese | 2 | 2.109 | 0.900 | 0.905 | No |
| 4 | 4 | J Sake Bar | 2,882 | japanese | 2 | 2.102 | 0.699 | 0.849 | No |
| 5 | 6 | Udon Monzo | 2,060 | japanese | 2 | 2.011 | 0.774 | 0.801 | No |
| 6 | 5 | Katsuya | 2,786 | japanese | 2 | 2.011 | 0.707 | 0.784 | Yes |
| 7 | 9 | Ichiban Sushi | 642 | japanese | 2 | 1.920 | 0.923 | 0.772 | No |
| 8 | 7 | Yagyu Yakiniku | 2,591 | japanese | 2 | 1.962 | 0.725 | 0.753 | No |
| 9 | 8 | Shuseki | 3,789 | japanese | 2 | 1.941 | 0.624 | 0.712 | No |
| 10 | 10 | Shin Yakitori House | 4,441 | japanese | 2 | 1.914 | 0.576 | 0.680 | No |

`hybrid` promotes closer grade-2 options (`Togoshi Ramen` from rank 2 to rank 1, `Udon Monzo` from 6 to 5, and `Ichiban Sushi` at 642 m from 9 to 7). This topic also shows a real-world data issue: 9 of the 10 top-ranked venues are closed (`is_open == 0`), leaving `Katsuya` at rank 6 as the only open restaurant.

### 2. PH04: `thai takeout` (Phoenix, cuisine + `RestaurantsTakeOut`)

PH04 has only 4 eligible Thai takeout venues within 3 miles, and the system places all 4 in ranks 1 through 4 (`AP@10 = 1.000`, `NDCG@10 = 1.000`). A sharp BM25 drop separates the 4 true Thai venues (`2.102` to `2.671`) from non-Thai venues that only mention Thai food in reviews (`1.251` to `1.637`) and from takeout-only matches (`0.071` to `0.085`).

| Hyb Rank | RBM25 Rank | Venue | Dist (m) | Label | TakeOut | Grade | BM25 | Spatial | Final | Open |
| ---: | ---: | --- | ---: | --- | --- | ---: | ---: | ---: | ---: | --- |
| 1 | 3 | Thai Basil Signature | 505 | thai | True | 2 | 2.582 | 0.939 | 0.959 | Yes |
| 2 | 1 | Thai Hut | 1,742 | thai | True | 2 | 2.671 | 0.805 | 0.951 | No |
| 3 | 2 | Wild Thaiger | 3,121 | thai | True | 2 | 2.587 | 0.679 | 0.895 | Yes |
| 4 | 4 | Vegan House | 414 | thai | True | 2 | 2.102 | 0.950 | 0.824 | Yes |
| 5 | 5 | Harumi Sushi | 495 | japanese | True | 0 | 1.637 | 0.940 | 0.687 | Yes |
| 6 | 6 | The Duce | 900 | american (new) | True | 0 | 1.500 | 0.894 | 0.636 | Yes |
| 7 | 7 | Central Taco | 3,821 | mexican | True | 0 | 1.393 | 0.622 | 0.537 | No |
| 8 | 8 | Welcome Chicken + Donuts | 2,478 | asian fusion | True | 0 | 1.251 | 0.735 | 0.524 | Yes |
| 9 | 9 | Cafe Roma | 301 | italian | True | 0 | 0.085 | 0.963 | 0.245 | No |
| 10 | - | Majerle's Sports Grill | 207 | american (traditional) | True | 0 | 0.071 | 0.975 | 0.244 | Yes |

Notice how `hybrid` promotes `Thai Basil Signature` (505 m, open) from rank 3 to rank 1 ahead of `Thai Hut` (1,742 m, closed) and `Wild Thaiger` (3,121 m), while keeping all four grade-2 matches cleanly above every grade-0 candidate.

### 3. PI03: `thai restaurant` (Pittsburgh, cuisine-only)

PI03 behaves much like PH04 in a sparse market: only 3 Thai venues exist within 3 miles, and both `radius_bm25` and `hybrid` recover all 3 in ranks 1 to 3 (`AP@10 = 1.000`, `NDCG@10 = 1.000`). All 3 are open (`is_open == 1`), and `hybrid` puts the downtown `Nicky's Thai Kitchen` branch (467 m) ahead of the Western Ave branch (1,925 m).

| Hyb Rank | RBM25 Rank | Venue | Dist (m) | Label | Grade | BM25 | Spatial | Final | Open |
| ---: | ---: | --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| 1 | 2 | Nicky's Thai Kitchen (Penn Ave) | 467 | thai | 2 | 2.504 | 0.944 | 0.962 | Yes |
| 2 | 1 | Nicky's Thai Kitchen (Western Ave) | 1,925 | thai | 2 | 2.586 | 0.787 | 0.947 | Yes |
| 3 | 3 | Little Bangkok In the Strip | 1,802 | thai | 2 | 2.246 | 0.799 | 0.851 | Yes |
| 4 | 4 | Sesame Inn Chinese Restaurant | 980 | chinese | 0 | 2.096 | 0.885 | 0.829 | No |
| 5 | 5 | Sesame Garden | 1,231 | chinese | 0 | 2.033 | 0.858 | 0.804 | Yes |
| 6 | 6 | Blue Sparrow Food Truck | 4,256 | american (new) | 0 | 1.980 | 0.589 | 0.721 | Yes |
| 7 | 9 | Madonna's Restaurant | 82 | mexican | 0 | 1.395 | 0.990 | 0.652 | No |
| 8 | 7 | Cambod-Ican Kitchen | 1,957 | asian fusion | 0 | 1.556 | 0.784 | 0.647 | Yes |
| 9 | 8 | La Palapa | 1,593 | mexican | 0 | 1.459 | 0.820 | 0.628 | No |
| 10 | 10 | Indo: Asian Fusion | 500 | asian fusion | 0 | 1.335 | 0.940 | 0.622 | No |

Ranks 4 through 10 only appear because the search returns a fixed depth of 10 when only 3 true Thai restaurants exist in the radius. Their reviews mention phrases such as "pad thai", "Thai curry", or "taking over Thai Me Up's old location".

### 4. TO01: `japanese restaurant` (Toronto, cuisine-only)

TO01 sits in a dense downtown market with 141 eligible Japanese venues within 3 miles. Both `radius_bm25` and `hybrid` fill all 10 top slots with grade-2 Japanese restaurants (`AP@10 = 0.909`, `NDCG@10 = 1.000`).

| Hyb Rank | RBM25 Rank | Venue | Dist (m) | Label | Grade | BM25 | Spatial | Final | Open |
| ---: | ---: | --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| 1 | 1 | Manpuku Japanese Eatery | 966 | japanese | 2 | 2.187 | 0.887 | 0.972 | Yes |
| 2 | 2 | Kaiseki-Sakura | 1,769 | japanese | 2 | 2.151 | 0.803 | 0.884 | No |
| 3 | 5 | Sakura Japanese Restaurant | 970 | japanese | 2 | 2.120 | 0.886 | 0.846 | No |
| 4 | 7 | Uncle Tetsu's Japanese Cheesecake | 522 | japanese | 2 | 2.111 | 0.937 | 0.841 | Yes |
| 5 | 6 | Gyugyuya | 765 | japanese | 2 | 2.111 | 0.909 | 0.834 | Yes |
| 6 | 3 | Ryus Noodle Bar | 3,456 | japanese | 2 | 2.138 | 0.651 | 0.822 | Yes |
| 7 | 4 | Sake Sushi Bar | 3,374 | japanese | 2 | 2.136 | 0.657 | 0.819 | No |
| 8 | 8 | Daio Japanese Restaurant | 1,295 | japanese | 2 | 2.102 | 0.851 | 0.803 | Yes |
| 9 | - | Benihana Japanese Steakhouse & Sushi Lounge | 460 | japanese | 2 | 2.057 | 0.944 | 0.742 | Yes |
| 10 | 9 | Kobo Nobu | 3,453 | japanese | 2 | 2.093 | 0.651 | 0.735 | No |

Here `hybrid` cuts mean top-10 distance by 376 m (from 2,079 m down to 1,703 m) by pulling closer venues like `Uncle Tetsu's Japanese Cheesecake` (522 m), `Gyugyuya` (765 m), and `Benihana` (460 m) ahead of venues over 3.3 km away. Proxy `NDCG@10` stays tied at `1.000`, so the standard metric does not record that improvement.

### 5. TO02: `italian dinner with reservations` (Toronto, cuisine + `RestaurantsReservations`)

TO02 has 197 Italian venues within 3 miles, 125 of which take reservations. Both `radius_bm25` and `hybrid` reach `NDCG@10 = 1.000` and `AP@10 = 0.769`, returning 10 grade-2 Italian venues with confirmed reservations.

| Hyb Rank | RBM25 Rank | Venue | Dist (m) | Label | Resv | Grade | BM25 | Spatial | Final | Open |
| ---: | ---: | --- | ---: | --- | --- | ---: | ---: | ---: | ---: | --- |
| 1 | 1 | Toni Bulloni | 2,463 | italian | True | 2 | 2.878 | 0.736 | 0.934 | No |
| 2 | 2 | Vivoli | 2,985 | italian | True | 2 | 2.864 | 0.690 | 0.906 | Yes |
| 3 | 3 | Brigantino's | 3,814 | italian | True | 2 | 2.776 | 0.622 | 0.785 | No |
| 4 | 4 | Mistura Restaurant | 3,074 | italian | True | 2 | 2.737 | 0.683 | 0.754 | Yes |
| 5 | 5 | SCADDABUSH Italian Kitchen & Bar | 1,038 | italian | True | 2 | 2.688 | 0.879 | 0.745 | Yes |
| 6 | 8 | Terroni | 359 | italian | True | 2 | 2.643 | 0.956 | 0.710 | Yes |
| 7 | 6 | Bella Vista Trattoria & Wine Bar | 2,991 | italian | True | 2 | 2.664 | 0.690 | 0.669 | Yes |
| 8 | 7 | Grappa Ristorante | 3,325 | italian | True | 2 | 2.647 | 0.662 | 0.641 | No |
| 9 | 10 | Cinquecento Trattoria | 3,494 | italian | True | 2 | 2.640 | 0.648 | 0.630 | No |
| 10 | 9 | Enoteca Sociale | 3,672 | italian | True | 2 | 2.642 | 0.634 | 0.629 | Yes |

Because the top 50 BM25 scores on TO02 sit in a narrow 22.0% band (`2.245` to `2.878`), `min-max` scaling still leaves `Terroni` (359 m away) at rank 6 behind four venues that are 2.5 to 3.8 km away. Under `score / max_score` (detailed under Proposed Improvements), `Terroni` rises to rank 2 and mean top-10 distance drops from 2,721 m to 1,771 m while keeping `NDCG@10 = 1.000`.

### Why These Queries Performed Well

These five queries succeed because they rely on lexically distinct cuisine terms (`japanese`, `thai`, `italian`) that map one-to-one onto Yelp labels, giving BM25 clean IDF separation from unrelated venues in both dense and sparse 3-mile candidate pools. Where an amenity is requested (`takeout`, `reservations`), the query aligns directly with the positive-only amenity phrases indexed in `contents`, keeping full cuisine-and-amenity matches well above review-only or single-term hits. With radius filtering removing out-of-area candidates and BM25 establishing a clean topical ranking, hybrid reranking can promote closer venues without displacing relevant results.

---

## Failure Cases

Five queries struggle across the 25-topic suite. Inspecting their top-10 rankings shows five separate IR root causes across the queries.

| Topic | Query | RBM25 NDCG | Hyb NDCG | Primary Root Causes |
| --- | --- | ---: | ---: | --- |
| PH05 | kid friendly american restaurant | 0.127 | 0.274 | Label taxonomy split (`american (new)` vs. `american (traditional)`), non-restaurant venues with cuisine labels, cross-cuisine review noise |
| CH01 | american diner | 0.441 | 0.414 | High-IDF term (`diner` / `diners`) matching non-diner reviews, `american (new)` taxonomy spillover |
| PI01 | new american restaurant | 0.788 | 0.695 | Cross-cuisine review mention promoted to #1 by proximity, `american (traditional)` spillover |
| LV04 | kid friendly american diner | 0.720 | 0.708 | `american (new)` spillover, missing `GoodForKids` metadata (`None`), heavy closed-venue concentration |
| TO03 | mediterranean takeout | 0.853 | 0.853 | Disjunctive BM25 single-term dominance (`mediterranean` without `takeout` holds rank #1) |

### 1. PH05: `kid friendly american restaurant` (Phoenix)

PH05 is the weakest topic in the benchmark (`radius_bm25` AP `0.025`, NDCG `0.127`; `hybrid` AP `0.086`, NDCG `0.274`). Thirty `american (traditional)` venues exist within 3 miles (22 with `GoodForKids = True`), yet `radius_bm25` surfaces only one in its top 10 (`Paradise Valley Burger Chase Field` at rank 10) and `hybrid` surfaces two (ranks 7 and 10).

| Hyb Rank | RBM25 Rank | Venue | Dist (m) | Label | Kids | Grade | BM25 | Spatial | Final | Open | Evidence |
| ---: | ---: | --- | ---: | --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| 1 | 1 | Golden Moon Palace Restaurant | 1,915 | chinese | True | 0 | 1.366 | 0.788 | 0.947 | No | Review mentions `american` and `friendly`; has `good for kids` |
| 2 | 3 | Detroit Coney Grill | 396 | american (new) | True | 0 | 1.283 | 0.952 | 0.891 | Yes | Labeled `american (new)` instead of `american (traditional)` |
| 3 | 2 | Arts All American Cafe | 2,492 | american (new) | True | 0 | 1.327 | 0.734 | 0.888 | Yes | Name contains `American`; labeled `american (new)` |
| 4 | 6 | Renaissance Phoenix Downtown Hotel | 300 | american (new) | True | 0 | 1.158 | 0.963 | 0.750 | Yes | Hotel carrying `american (new)` label and `good for kids` |
| 5 | 4 | Duza's Kitchen | 2,834 | american (new) | True | 0 | 1.209 | 0.703 | 0.743 | Yes | Labeled `american (new)` |
| 6 | 9 | Gypsy Bar | 510 | american (new) | False | 0 | 1.128 | 0.939 | 0.708 | Yes | Bar (`GoodForKids = False`) matching `american` and review text |
| 7 | 10 | Paradise Valley Burger Chase Field | 619 | american (traditional) | True | 2 | 1.125 | 0.926 | 0.702 | Yes | Exact label and amenity match |
| 8 | 7 | Phoenix Art Museum | 1,882 | american (new) | True | 0 | 1.153 | 0.791 | 0.701 | Yes | Art museum carrying `american (new)` label and `good for kids` |
| 9 | 5 | O to Go Coffee Bar | 3,938 | american (new) | True | 0 | 1.191 | 0.613 | 0.700 | No | Coffee bar carrying `american (new)` label |
| 10 | - | Cheba Hut Toasted Subs | 943 | american (traditional) | True | 2 | 1.124 | 0.889 | 0.691 | Yes | Exact label and amenity match |

Three separate issues collide on PH05. First, the query asks for `american restaurant`, so Lucene scores `american (new)` and `american (traditional)` identically, while the proxy rubric grades `american (new)` as `0`. Second, Yelp's raw dataset assigns the `american (new)` label to non-restaurant entities such as `Renaissance Phoenix Downtown Hotel` and `Phoenix Art Museum`. Third, `Golden Moon Palace Restaurant` (a closed Chinese venue) outranks every American restaurant because its text matches `kid`, `friendly`, and `american` in a shorter document.

### 2. CH01: `american diner` (Charlotte)

CH01 scores `AP@10 = 0.292`, `NDCG@10 = 0.441` under `radius_bm25` and `AP@10 = 0.250`, `NDCG@10 = 0.414` under `hybrid`, despite 50 eligible `american (traditional)` venues in the 3-mile radius. Only 2 of the top 10 venues match the target label.

| Hyb Rank | RBM25 Rank | Venue | Dist (m) | Label | Grade | BM25 | Spatial | Final | Open | Evidence |
| ---: | ---: | --- | ---: | --- | ---: | ---: | ---: | ---: | --- | --- |
| 1 | 1 | Bardo | 2,242 | american (new) | 0 | 2.486 | 0.757 | 0.939 | Yes | High-end restaurant labeled `american (new)`; review mentions `diner` |
| 2 | 2 | Curio City Kitchen | 107 | american (traditional) | 2 | 2.210 | 0.987 | 0.888 | Yes | Exact label match (Children's Museum cafe, 2.5 stars) |
| 3 | 4 | Zink American Kitchen | 218 | american (new) | 0 | 2.053 | 0.973 | 0.823 | No | Labeled `american (new)`; promoted by 218 m proximity |
| 4 | 3 | The Roasting Company | 2,473 | american (traditional) | 2 | 2.075 | 0.735 | 0.773 | Yes | Exact label match; dropped from #3 to #4 by `hybrid` |
| 5 | 5 | Ratcliffe On The Green | 888 | american (new) | 0 | 1.912 | 0.895 | 0.749 | No | Labeled `american (new)` |
| 6 | 6 | Zada Jane's Corner Cafe | 2,767 | american (new) | 0 | 1.731 | 0.709 | 0.631 | Yes | Labeled `american (new)` |
| 7 | 7 | Sabor Latin Street Grill | 2,262 | mexican | 0 | 1.634 | 0.755 | 0.604 | Yes | Review states "Despite the diner look..." |
| 8 | 8 | Monsoon | 4,191 | thai | 0 | 1.489 | 0.594 | 0.507 | No | Review states "It's almost like a diner, but with Thai food." |
| 9 | 9 | Three Amigos Mexican Restaurant and Cantina | 4,299 | mexican | 0 | 1.489 | 0.586 | 0.505 | Yes | Review mentions a "group of diners" (stemmed to `diner`) |
| 10 | - | 3 Trade Food & Wine | 539 | american (new) | 0 | 0.694 | 0.935 | 0.280 | No | Labeled `american (new)`; replaces `Showmars` (mediterranean) |

The word `diner` is rare in the corpus and carries much higher IDF than `american`. Because Lucene stems `diners` (meaning restaurant customers) to `diner`, and because reviewers use `diner` figuratively ("like a diner", "diner look"), Mexican and Thai restaurants outrank 48 true `american (traditional)` venues. Proximity reranking also swaps `Zink American Kitchen` (`american (new)`, 218 m) ahead of `The Roasting Company` (`american (traditional)`, 2,473 m), which lowers `hybrid` NDCG@10 from `0.441` to `0.414`.

### 3. PI01: `new american restaurant` (Pittsburgh)

PI01 shows the largest persistent NDCG@10 drop from `radius_bm25` (`0.788`) to `hybrid` (`0.695`, delta `-0.093`). Fifty-eight `american (new)` venues sit within 3 miles, and `radius_bm25` puts 8 of them in its top 10.

| Hyb Rank | RBM25 Rank | Venue | Dist (m) | Label | Grade | BM25 | Spatial | Final | Open | Evidence |
| ---: | ---: | --- | ---: | --- | ---: | ---: | ---: | ---: | --- | --- |
| 1 | 2 | Crystal On Penn | 945 | mediterranean | 0 | 1.280 | 0.889 | 0.930 | Yes | Review mentions "traditional American dishes" plus `new` |
| 2 | 1 | Blue Sparrow Food Truck | 4,256 | american (new) | 2 | 1.293 | 0.589 | 0.897 | Yes | Exact label match, farthest in top 10 |
| 3 | 3 | Cavo Nightclub | 1,805 | american (new) | 2 | 1.273 | 0.799 | 0.887 | Yes | Nightclub labeled `american (new)` |
| 4 | 4 | The Iron Gate Inn | 414 | american (new) | 2 | 1.254 | 0.950 | 0.868 | No | Exact label match |
| 5 | 7 | Rivers Club | 256 | american (traditional) | 0 | 1.240 | 0.969 | 0.827 | Yes | Labeled `american (traditional)`; promoted by 256 m proximity |
| 6 | 5 | Siempre Algo | 1,519 | american (new) | 2 | 1.251 | 0.828 | 0.827 | Yes | Exact label match |
| 7 | 9 | Grand View Buffet | 2,064 | american (new) | 2 | 1.232 | 0.774 | 0.756 | Yes | Exact label match |
| 8 | 6 | The Great American Grill | 3,436 | american (new) | 2 | 1.242 | 0.652 | 0.755 | Yes | Exact label match |
| 9 | - | Arby's | 302 | american (new) | 2 | 1.217 | 0.963 | 0.755 | Yes | Fast food chain labeled `american (new)` |
| 10 | 8 | Eliza Hot Metal Bistro | 3,551 | american (new) | 2 | 1.237 | 0.643 | 0.740 | Yes | Exact label match |

In `radius_bm25`, `Blue Sparrow Food Truck` (`american (new)`, 4,256 m) holds rank 1. `Crystal On Penn` (`mediterranean`, 945 m) earns a nearly identical BM25 score (`1.280` vs. `1.293`) from incidental mentions of `new` and `American` in its review. Because of its proximity, `hybrid` boosts `Crystal On Penn` into rank 1 (`0.930` vs. `0.897`) and promotes `Rivers Club` (`american (traditional)`, 256 m) from rank 7 to rank 5. Putting a grade-0 match at rank 1 causes a sharp DCG penalty. Even inside the grade-2 set, Yelp labels remain coarse: both `Cavo Nightclub` and `Arby's` carry the `american (new)` label.

### 4. LV04: `kid friendly american diner` (Las Vegas)

LV04 scores `NDCG@10 = 0.720` on `radius_bm25` and `0.708` on `hybrid` despite 121 `american (traditional)` venues (71 with `GoodForKids = True`) within 3 miles.

| Hyb Rank | RBM25 Rank | Venue | Dist (m) | Label | Kids | Grade | BM25 | Spatial | Final | Open |
| ---: | ---: | --- | ---: | --- | --- | ---: | ---: | ---: | ---: | --- |
| 1 | 1 | Badger Cafe | 4,449 | american (new) | True | 0 | 3.609 | 0.575 | 0.894 | Yes |
| 2 | 2 | The Caravan Cafe | 2,178 | american (traditional) | True | 2 | 3.452 | 0.763 | 0.893 | No |
| 3 | 4 | Johnny Rockets | 867 | american (traditional) | True | 2 | 3.192 | 0.898 | 0.848 | Yes |
| 4 | 3 | Mr. Mamas | 4,828 | american (traditional) | True | 2 | 3.288 | 0.549 | 0.790 | No |
| 5 | 5 | Kady's Coffee Shop | 1,900 | american (traditional) | None | 1 | 2.986 | 0.790 | 0.759 | No |
| 6 | 6 | Augustus Cafe | 588 | american (traditional) | True | 2 | 2.703 | 0.930 | 0.708 | No |
| 7 | 10 | Max Brenner | 659 | american (new) | True | 0 | 2.578 | 0.921 | 0.668 | No |
| 8 | 8 | The Griddle Café | 2,755 | american (traditional) | True | 2 | 2.647 | 0.710 | 0.636 | No |
| 9 | 9 | Quark's Bar & Restaurant | 2,444 | american (new) | True | 0 | 2.618 | 0.738 | 0.634 | No |
| 10 | 7 | Tiffany's Cafe | 3,738 | american (traditional) | True | 2 | 2.686 | 0.628 | 0.627 | No |

Three issues lower LV04's score and real-world utility:

- `american (new)` venues take ranks 1, 7, and 9. `Badger Cafe` holds rank 1 despite being 4,449 m away because `min-max` assigns it `norm_bm25 = 1.0`. Under `score / max_score`, the closer grade-2 venue `The Caravan Cafe` moves to rank 1, raising LV04 shared-pool NDCG@10 from `0.654` to `0.742`.
- `Kady's Coffee Shop` at rank 5 drops to grade 1 because its `GoodForKids` attribute is missing (`None`).
- 8 of the 10 returned venues are closed (`is_open == 0`).

### 5. TO03: `mediterranean takeout` (Toronto)

TO03 has 71 Mediterranean venues (64 with `RestaurantsTakeOut = True`) within 3 miles, and 9 of the top 10 returned venues are grade-2 matches. Yet both `radius_bm25` and `hybrid` stall at `NDCG@10 = 0.853` (`AP@10 = 0.909`).

| Hyb Rank | RBM25 Rank | Venue | Dist (m) | Label | TakeOut | Grade | BM25 | Spatial | Final | Open |
| ---: | ---: | --- | ---: | --- | --- | ---: | ---: | ---: | ---: | --- |
| 1 | 1 | Byblos | 708 | mediterranean | False | 1 | 2.449 | 0.916 | 0.979 | Yes |
| 2 | 2 | Crowded House | 3,977 | mediterranean | True | 2 | 2.408 | 0.610 | 0.869 | Yes |
| 3 | 3 | Taste of Mediterranean (Front St) | 747 | mediterranean | True | 2 | 2.252 | 0.911 | 0.816 | No |
| 4 | 6 | 650 Cafe Bistro | 866 | mediterranean | True | 2 | 2.083 | 0.898 | 0.673 | No |
| 5 | 4 | Taste of Mediterranean (Yonge St) | 1,163 | mediterranean | True | 2 | 2.083 | 0.865 | 0.665 | No |
| 6 | 5 | Bar Sybanne | 3,264 | mediterranean | True | 2 | 2.083 | 0.667 | 0.615 | Yes |
| 7 | - | Freshii | 411 | mediterranean | True | 2 | 1.975 | 0.950 | 0.598 | No |
| 8 | 10 | Big Pita | 747 | mediterranean | True | 2 | 1.975 | 0.911 | 0.588 | Yes |
| 9 | 7 | Albion's Pizza Shawarma | 4,314 | mediterranean | True | 2 | 2.060 | 0.585 | 0.577 | No |
| 10 | 9 | Baba's Doner House | 3,570 | mediterranean | True | 2 | 2.038 | 0.642 | 0.573 | No |

`Byblos` is an upscale sit-down restaurant with `RestaurantsTakeOut = False` and zero occurrences of `takeout` in its indexed text. It still holds rank 1 because Lucene evaluates multi-term queries disjunctively (`OR`), and `mediterranean` has much higher IDF than `takeout` (which appears in most restaurants). A short document matching `mediterranean` can outscore longer documents that match both `mediterranean` and `takeout`. Without structured amenity filtering or a conjunction boost, the top slot goes to a venue that does not offer takeout.

### Why These Queries Underperformed

These five queries break down because GeoSearch-IR flattens venue names, cuisine labels, boolean amenities, and raw reviews into a single unstructured BM25 field evaluated with disjunctive (`OR`) matching. As a result, incidental review mentions, high-IDF stems (`diners` matching `diner`), or a single high-IDF cuisine term without the requested amenity (`mediterranean` without `takeout`) can outscore venues that satisfy every constraint—especially once proximity reranking boosts a nearby false positive to the top. The errors are compounded by dataset and taxonomy noise, including Yelp's split between `american (new)` and `american (traditional)`, non-restaurant venues carrying cuisine labels, and missing amenity attributes (`None`) that penalize otherwise relevant matches.

---

## Live End-User Walkthrough

To check how the system behaves for real queries beyond `evaluation/topics.tsv`, six realistic requests were sent to the Flask test client (`GET /api/search` in `src/webapp/app.py`, `candidate_limit = 50`, `top_k = 10`). The current web API exposes a fixed `profile` selector (`lazy` = 10 miles, `moderate` = 20 miles default, `foodie` = 25 miles) instead of a freeform `radius` input, so a user cannot pick a walking-distance radius such as 0.25 or 1 mile. In addition, `src/webapp/app.py` currently passes `top_k=candidate_limit` to `search_restaurants`, returning all 50 candidates in JSON and relying on the browser to cap highlighted map markers.

### Walkthrough Scenarios

| ID | Scenario and Query | Coordinates | Profile (Radius) | HTTP | Returned Count | Top-3 Hybrid Results (Name, Distance, Status) | Top-10 Closed | Top-10 Unknown Card Badges (Kids / Outdoor) |
| --- | --- | --- | --- | ---: | ---: | --- | ---: | --- |
| UX1 | Single-word cuisine: `pizza` | 36.12, -115.17 (Las Vegas) | `moderate` (20 mi) | 200 | 50 | 1. Social Life Pizza (300 m, open); 2. Bistro Pizza (16,026 m, open); 3. Tower Pizzeria (3,272 m, open) | 3 / 10 | 0 / 0 |
| UX2 | Dish and vibe: `patio brunch` | 36.12, -115.17 (Las Vegas) | `moderate` (20 mi) | 200 | 50 | 1. Border Grill (3,387 m, open); 2. Dos Caminos (15,200 m, closed); 3. Flowing Tide Pub 6 (3,781 m, open) | 3 / 10 | 0 / 0 |
| UX3 | Accented UTF-8 query: `café` | 45.50, -73.57 (Montreal) | `moderate` (20 mi) | 200 | 40 | 1. Parma Café (625 m, open); 2. Café International (4,868 m, closed); 3. Clarke (2,305 m, open) | 4 / 10 | 1 / 4 |
| UX4 | Multi-constraint: `outdoor patio pizza good for kids` | 33.45, -112.07 (Phoenix) | `moderate` (20 mi) | 200 | 50 | 1. Federal Pizza (7,073 m, open); 2. Grazie (13,756 m, open); 3. Forno 301 (1,840 m, open) | 4 / 10 | 0 / 0 |
| UX5 | Sparse small market: `thai` | 40.11, -88.24 (Urbana-Champaign) | `lazy` (10 mi) | 200 | 8 | 1. The Y Eatery (991 m, closed); 2. Sticky Rice (1,098 m, open); 3. Siam Terrace (2,616 m, open) | 2 / 8 | 1 / 2 |
| UX6 | Out-of-coverage location: `pizza` | 41.88, -87.63 (Chicago) | `foodie` (25 mi) | 200 | 0 | Empty list (clean HTTP 200 response) | 0 / 0 | 0 / 0 |

### User-Visible Quality Gaps Missed by Offline Metrics

Checking the live walkthrough alongside the 25-topic benchmark exposes three practical UX gaps:

| Result Set | Evaluated Top-10 Slots | Closed (`is_open == 0`) | Unknown `GoodForKids` | Unknown `OutdoorSeating` | Either UI Card Badge Unknown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Corpus baseline (all venues) | 13,144 | 3,726 (28.35%) | 896 (6.82%) | 1,299 (9.88%) | - |
| 25-topic `radius_bm25` | 250 | 105 (42.00%) | 13 (5.20%) | 18 (7.20%) | 23 (9.20%) |
| 25-topic `hybrid` (min-max) | 250 | 103 (41.20%) | 14 (5.60%) | 20 (8.00%) | 25 (10.00%) |
| 25-topic `hybrid` (score / max) | 250 | 102 (40.80%) | 16 (6.40%) | 21 (8.40%) | 26 (10.40%) |
| Live `/api/search` walkthrough (UX1 to UX5) | 48 | 16 (33.33%) | 2 (4.17%) | 6 (12.50%) | - |

First, closed restaurants are overrepresented in top-10 search results relative to the corpus (41.2% in benchmark `hybrid` top-10 lists and 33.3% in the live walkthrough, compared to 28.35% across the corpus). Neither the sidebar result cards nor the map popups in `src/webapp/templates/index.html` show an open/closed badge, so users receive closed venues at rank 1 (`The Y Eatery` in UX5) or rank 2 (`Dos Caminos` in UX2, `Café International` in UX3) with no warning.

Second, long-distance jumps still occur under the default `moderate` (20-mile) profile. In UX1 (`pizza`), `Bistro Pizza` (16.0 km away) ranks #2 ahead of `Tower Pizzeria` (3.3 km away). In UX2 (`patio brunch`), `Dos Caminos` (15.2 km away, closed) ranks #2 ahead of `Flowing Tide Pub 6` (3.8 km, open). In UX4 (`outdoor patio pizza good for kids`), `Joey & Gina's Restaurant` (25.4 km away, closed) lands at rank 5, and `Miami Cafe` (`GoodForKids = False`, closed) lands at rank 4.

Third, sidebar cards render only `Kid friendly` and `Outdoor seating` badges, leaving 10.0% of benchmark top-10 cards with at least one `unknown` badge.

Two walkthrough scenarios confirm expected baseline behavior: `UX3` (`café` in Montreal) retrieves accented venues accurately (`Parma Café`, `Café International`, `Café Ricardo`), and `UX6` (Chicago) returns an empty list (HTTP 200) outside Yelp's covered cities.

---

## Data Cleaning Context

Prior to this evaluation analysis, two deterministic preprocessing updates were applied to the derived corpus without modifying `src/resources/restaurant_reviews.csv` (all 13,144 `business_id`s were preserved).

The updates covered two areas:

- Text and format cleanup across `data/restaurants.jsonl`, `src/resources/restaurant_reviews.geojson`, and `src/resources/restaurant_reviews.kml` removed 2,534 byte-literal `b"..."` names, 27 byte-literal street addresses, 43 `"nan, ..."` addresses, all raw `\x..` UTF-8 hex escapes (such as `Montr\xc3\xa9al` and `caf\xc3\xa9`), and 11,785 literal `\n` sequences in indexed review contents.
- Document representation cleanup in `build_contents()` (`src/scripts/prepare_lucene_docs.py`) added cleaned venue names, included `RestaurantsDelivery` when true, emitted positive-only amenity phrases instead of `"<amenity>: no."` boilerplate, and preserved missing attributes as `None` rather than coercing them to `"no"`.

Each version's own pooled scores are not directly comparable, because the two versions produce different judging pools. The `distance` rankings are identical across all 25 topics, yet their scores changed between the separately pooled runs. The table below therefore scores both versions against a shared pool: the union of the before and after pools (860 venue-topic pairs, with no proxy-grade conflicts). On this shared pool, the unchanged `distance` ranking scores identically.

| Method (3-mile 25-topic eval, shared pool) | Before Cleaning MAP@10 | After Cleaning MAP@10 | Delta MAP@10 | Before Cleaning NDCG@10 | After Cleaning NDCG@10 | Delta NDCG@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `hybrid` | 0.6666 | 0.7120 | +0.0454 | 0.7930 | 0.8848 | +0.0918 |
| `radius_bm25` | 0.6696 | 0.7131 | +0.0435 | 0.7997 | 0.8882 | +0.0885 |
| `bm25` (unfiltered) | 0.0075 | 0.0067 | -0.0008 | 0.0194 | 0.0240 | +0.0046 |
| `distance` | 0.0552 | 0.0552 | +0.0000 | 0.1332 | 0.1332 | +0.0000 |

These shared-pool scores are lower than the after-cleaning scores reported elsewhere in this analysis (for example, `hybrid` `NDCG@10 = 0.8865`), because the larger pool adds relevant venues to the relevance denominator for `MAP@10` and, where a topic had fewer than 10 top-grade venues, raises the ideal DCG for `NDCG@10`.

On `hybrid`, these cleaning updates produced 13 wins, 11 ties, and 1 loss on shared-pool NDCG@10 (`PI01` `-0.007`), with the largest gains on amenity queries (`PI04` `+0.481`, `PI02` `+0.445`, `LV03` `+0.438`, `PH05` `+0.274`, `CH03` `+0.227`). This confirms that cleaning index representation resolved amenity-term IDF collapse, while the failure modes documented above stem from deeper taxonomy, lexical-matching, and ranking design issues.

---

## Evaluation Methodology Limitations

Analyzing both evaluation scripts reveals three measurement biases that should be kept in mind when interpreting reported scores and designing the next evaluation pass.

### 1. Distance-Blind Proxy Grading Inside the Search Radius

In both `evaluation/run.py` and `evaluation/run_profiles.py`, `grade()` treats distance strictly as a binary radius cutoff (`distance > RADIUS` yields `0`). Inside the radius, a restaurant 100 m away and an equally labeled restaurant 4,800 m away receive the exact same proxy grade (`2` or `1`).

| `radius_bm25` Mean Top-10 Dist | `hybrid` Mean Top-10 Dist | Mean Dist Reduction | Median Slot Dist (RBM25 vs. Hyb) | Topics Where Hyb Is Closer | Closer Topics With `<= 0` Proxy NDCG Delta | Equal-Grade Pair Inversions (Closer / Farther) |
| ---: | ---: | ---: | --- | ---: | ---: | --- |
| 2,099 m | 1,891 m | -209 m (-9.9%) | 2,039 m vs. 1,802 m | 15 / 25 | 12 / 15 (8 ties, 4 losses) | 82 closer / 0 farther |

Across the 25 topics, `hybrid` promotes a closer venue above a farther venue of the exact same proxy grade 82 times and never does the reverse (0 farther promotions). On `PH01` (`mexican restaurant`), `hybrid` cuts mean top-10 distance by 628 m (from 3,015 m to 2,387 m), and on `LV03` by 740 m (from 3,251 m to 2,511 m), yet proxy NDCG@10 records a delta of `0.000` on both topics. As a result, a distance-blind rubric favors `radius_bm25` over `hybrid` by design: reranking can only keep proxy NDCG flat when swapping equal-grade venues closer, or lower it when a closer lower-grade venue moves up.

### 2. Single-System Top-10 Pooling Inflation in `evaluation/run_profiles.py`

In `evaluation/run.py`, pooling combines four distinct retrieval methods, creating 748 judged pairs across the 25 topics (mean 29.92 pairs per topic, min 26, max 31). In `evaluation/run_profiles.py`, each profile pools only its own top-10 output (`pool = sorted(set(ranked_ids))`), creating exactly 10 judged pairs per topic (250 per profile).

When the judging pool contains only the 10 documents a system returned, the `AP@10` denominator (`relevant = sum(v > 0 for v in grades.values())`) is capped at the relevant count inside that top 10. Any ranking that places its relevant hits ahead of its irrelevant hits receives `AP@10 = 1.000`, even if it retrieved 10 out of 400+ eligible venues inside a 20-mile or 25-mile radius. Similarly, `NDCG@10` computes its ideal DCG from only those 10 returned items rather than from all grade-2 venues available in the radius.

| Profile (Radius) | Pool Size / Topic | Reported MAP@10 | Full-Corpus In-Radius MAP@10 | MAP Inflation | Reported NDCG@10 | Full-Corpus In-Radius NDCG@10 | NDCG Inflation | Topics Reported `AP = 1.0` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `lazy` (10 mi) | 10 | 0.8887 | 0.0902 | +0.7984 | 0.9130 | 0.7884 | +0.1246 | 11 / 25 |
| `moderate` (20 mi) | 10 | 0.9350 | 0.0759 | +0.8590 | 0.9614 | 0.8950 | +0.0664 | 17 / 25 |
| `foodie` (25 mi) | 10 | 0.9435 | 0.0744 | +0.8691 | 0.9637 | 0.9093 | +0.0544 | 18 / 25 |

Concrete examples show how large this effect is:

- On `PH01` (`mexican restaurant`) under `foodie` (25 mi), 856 eligible Mexican restaurants exist inside the radius, yet single-system pooling caps the relevance denominator at 10 and reports `AP@10 = 1.000`.
- On `PH05` (`kid friendly american restaurant`) under `moderate` (20 mi), only 2 of the 10 returned restaurants are relevant out of 543 eligible venues in the corpus, yet single-system pooling reports `AP@10 = 0.375` and `NDCG@10 = 0.608` (compared to full-corpus `NDCG@10 = 0.162`).
- On `PI03` (`thai restaurant`) under `lazy` (10 mi), only 3 of the 10 returned venues are Thai out of 21 eligible Thai restaurants within 10 miles, yet single-system pooling reports `AP@10 = 0.867` and `NDCG@10 = 0.947` (compared to full-corpus `NDCG@10 = 0.444`).

Because `lazy`, `moderate`, and `foodie` each use different radii and separate 10-doc self-pools, their reported `MAP@10` and `NDCG@10` scores measure precision and internal ordering within each system's own top 10 rather than recall across a shared Cranfield pool. Extending `run_profiles.py` to pool all three profiles plus a `radius_bm25` baseline per radius (or scoring against the full in-radius proxy qrels) would make cross-profile comparisons much more reliable.

### 3. Radius-Coupled Distance Decay in Profiles and Web App

Both `evaluation/run_profiles.py` and `src/webapp/app.py` set `exponential_distance_decay(radius_meters)` so the decay scale equals the search radius (10, 20, or 25 miles), whereas `evaluation/run.py` fixes the decay scale at 5 miles.

| Decay Scale | Score at 1 mi | Score at 3 mi | Score at 5 mi | Score at 10 mi | Gap (1 mi to 5 mi) | Gap (1 mi to 10 mi) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 miles (`run.py`) | 0.8187 | 0.5488 | 0.3679 | 0.1353 | 0.4508 | 0.6834 |
| 10 miles (`lazy`) | 0.9048 | 0.7408 | 0.6065 | 0.3679 | 0.2983 | 0.5369 |
| 20 miles (`moderate`) | 0.9512 | 0.8607 | 0.7788 | 0.6065 | 0.1724 | 0.3447 |
| 25 miles (`foodie`) | 0.9608 | 0.8869 | 0.8187 | 0.6703 | 0.1421 | 0.2905 |

Under `moderate` (20 mi) and `foodie` (25 mi), a restaurant 5 miles away keeps `0.78` to `0.82` of the spatial score of a restaurant 1 mile away, leaving only a `0.14` to `0.17` spatial difference. Combined with `min-max` BM25 normalization stretching tiny text gaps across `[0, 1]`, wide-radius profiles barely penalize 5-to-10-mile drives.

---

## Proposed Improvements

### 1. Replace Min-Max BM25 Normalization with `score / max_score` (Benchmarked)

In `src/search/hybrid_search.py` (lines 235 to 244), `_normalize_bm25_scores()` scales candidate BM25 scores using `(score - min) / (max - min)`. When all 50 candidates match a common single-word query, raw BM25 scores cluster closely together, so stretching that narrow band across `[0, 1]` lets small text differences override large distance gaps. Dividing by the maximum candidate score (`score / max_score`) keeps scores in `(0, 1]` while preserving their true relative magnitude.

We compared `min-max` versus `score / max_score` against the Lucene index (keeping `bm25_weight = 0.75`, `spatial_weight = 0.25`, `candidate_limit = 50`, `top_k = 10`, and `decay_scale = 5 mi`).

#### Experiment A: Las Vegas `pizza` Case Study (`36.12, -115.17`, 25-mile CLI default)

Across the 1,967 venues within 25 miles, the top 50 BM25 scores for `pizza` span only 4.47% (`1.7017` to `1.7813`).

| Rank | `min-max` Venue (Dist, Raw BM25, Norm, Spatial, Final, Open) | `score / max_score` Venue (Dist, Raw BM25, Norm, Spatial, Final, Open) |
| ---: | --- | --- |
| 1 | Bistro Pizza (16,026 m, 1.781, 1.000, 0.136, 0.784, open) | Social Life Pizza (300 m, 1.751, 0.983, 0.963, 0.978, open) |
| 2 | Social Life Pizza (300 m, 1.751, 0.622, 0.963, 0.707, open) | Di Fara Pizza (623 m, 1.740, 0.977, 0.925, 0.964, open) |
| 3 | Tower Pizzeria (3,272 m, 1.754, 0.660, 0.666, 0.661, open) | Luciano's (847 m, 1.716, 0.963, 0.900, 0.947, open) |
| 4 | Beach St. Pizza (11,303 m, 1.765, 0.789, 0.245, 0.653, closed) | Pizza Forte (1,705 m, 1.703, 0.956, 0.809, 0.919, open) |
| 5 | Palm Pizza (7,543 m, 1.760, 0.734, 0.392, 0.648, open) | Joe's New York Pizza (2,087 m, 1.723, 0.967, 0.772, 0.918, open) |

Under `min-max`, `Bistro Pizza` (16.0 km away in Henderson) beats `Social Life Pizza` (300 m away) because a 1.7% raw BM25 advantage (`1.781` vs. `1.751`) becomes a `0.378` normalized gap (`1.000` vs. `0.622`). Switching to `score / max_score` drops mean top-5 distance by 85.5% (from 7,689 m to 1,112 m) and mean top-10 distance by 73.2% (from 7,763 m to 2,082 m). Every restaurant in the `score / max_score` top 10 is also open, compared to 4 closed venues in the `min-max` top 10.

#### Experiment B: Full 25-Topic 3-Mile Suite (Shared Union Pool)

To evaluate all three methods fairly, we formed a shared union pool combining the 4-system pool with `hybrid (score / max_score)` top-10 results. Adding `score / max_score` contributed 23 additional venues not present in the 4-system pool, which lowers the pooled `MAP@10` denominator equally across all three methods. On the original 4-system pool, `min-max` matched the 4-system evaluation exactly (`MAP@10 = 0.7660`, `NDCG@10 = 0.8865`). Alongside standard `MAP@10` and `NDCG@10`, we report **distance-weighted NDCG@10** (`dw-NDCG@10`), where each relevant venue's gain `(2^grade - 1)` is scaled by `exp(-distance_m / RADIUS)` so closer relevant venues within 3 miles earn higher utility.

| Method (3-mile shared pool) | MAP@10 | NDCG@10 | dw-NDCG@10 | Mean Top-10 Dist (m) | Median Slot Dist (m) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `radius_bm25` | 0.7217 | 0.8868 | 0.7345 | 2,099 | 2,039 |
| `hybrid (min-max)` | 0.7192 | 0.8834 | 0.7769 | 1,891 | 1,802 |
| `hybrid (score / max_score)` | 0.7199 | 0.8856 | 0.8343 | 1,538 | 1,091 |

Per-topic Win / Tie / Loss comparisons confirm that `score / max_score` delivers consistent proximity gains without sacrificing topical relevance:

| Comparison | AP@10 (W / T / L) | NDCG@10 (W / T / L) | dw-NDCG@10 (W / T / L) | Mean Dist Lower (W / T / L) |
| --- | --- | --- | --- | --- |
| `score / max_score` vs. `min-max` | 3 / 18 / 4 | 3 / 16 / 6 | 15 / 7 / 3 | 15 / 10 / 0 |
| `score / max_score` vs. `radius_bm25` | 6 / 12 / 7 | 4 / 11 / 10 | 22 / 0 / 3 | 21 / 4 / 0 |
| `min-max` vs. `radius_bm25` | 6 / 12 / 7 | 4 / 11 / 10 | 21 / 0 / 4 | 15 / 10 / 0 |

Replacing `min-max` with `score / max_score` increases `dw-NDCG@10` by `+0.0574` over `min-max` (`+0.0998` over `radius_bm25`). It cuts mean top-10 distance by 352 m (`-18.6%` vs. `min-max`, `-26.7%` vs. `radius_bm25`) with zero distance regressions across all 25 topics, and cuts median slot distance nearly in half (from 2,039 m to 1,091 m). It also recovers `PH05` NDCG@10 from `0.274` to `0.436` and `LV04` shared-pool NDCG@10 from `0.654` to `0.742`.

### 2. Targeted System and Evaluation Recommendations

Beyond switching `_normalize_bm25_scores()` to `score / max_score`, four focused changes directly address the failure modes and UX gaps identified in this analysis:

- Expose `is_open` in the web UI and add an optional "Open only" filter. Because 41.2% of benchmark top-10 results and 33.3% of live walkthrough results are closed venues, showing an explicit closed badge (or filtering closed businesses by default in the web app while keeping all 13,144 rows for historical offline benchmarks) would immediately improve user utility.
- Restore a custom or short-distance radius option in the web app and decouple decay scale from search radius. Adding a walking-distance preset (such as 1 to 3 miles) or restoring a numeric radius input alongside profiles, and capping the distance-decay scale (for example at 3 to 5 miles rather than 20 to 25 miles), would keep nearby matches clearly differentiated from distant venues.
- Separate structured cuisine/amenity metadata from unstructured review text. Indexing `label` and boolean amenities in dedicated Lucene fields (or applying query-time field boosts and soft conjunction bonuses when all query constraints match) would address `PH05`, `CH01`, `PI01`, and `TO03`, where incidental review mentions or single high-IDF terms currently override exact cuisine and amenity matches.
- Upgrade the offline evaluation harnesses with distance-aware metrics and multi-system Cranfield pooling. Adding `dw-NDCG@10` alongside standard `NDCG@10` in `evaluation/run.py` measures proximity improvements honestly inside the search radius, and pooling all three profiles plus a `radius_bm25` baseline (or evaluating against full in-radius proxy qrels) in `evaluation/run_profiles.py` eliminates single-system top-10 pooling inflation.

---

## Human Grading Sample

To check the proxy grades against human judgment, one team member graded a sample of the 3-mile judging pool by hand. The sample covers 5 of the 25 topics, one per city, mixing strong and failing queries: `LV02` (`japanese restaurant`), `TO03` (`mediterranean takeout`), `PH05` (`kid friendly american restaurant`), `CH01` (`american diner`), and `PI03` (`thai restaurant`).

Grading rules:

- The pool for each topic is the union of all four methods' top-10 lists (148 venue-topic pairs).
- The 100 venues inside the 3-mile radius were graded by hand on a 0 / 1 / 2 scale. The grader saw the venue name, address, cuisine label, stars, distance, amenities, open/closed status, and a short review excerpt. The proxy grade and the system rank were hidden, and venues were shown in shuffled order.
- The 48 venues outside the radius, all from unfiltered `bm25`, were graded `0` by rule, because the task defines relevance within 3 miles.
- Closed venues were graded on cuisine and amenity fit only, so open/closed status does not affect these grades. Closed status is analyzed separately in the walkthrough section.
- After a consistency review, the grader revised 7 grades: two non-restaurants (`Phoenix Art Museum`, `Renaissance Phoenix Downtown Hotel`) from `2` to `0`, four wrong-cuisine venues from `2` to `1`, and `Byblos` (no takeout) from `2` to `1`.

The grades are in `evaluation/results/human_sample/judging_pool.tsv`, with a `grade_source` column (`human` or `rule:outside_3mi_radius`) and the matching `proxy_grade` beside each human grade.

### Human vs. Proxy Scores on the 5 Sampled Topics

| Method | Proxy MAP@10 | Human MAP@10 | Proxy NDCG@10 | Human NDCG@10 |
| --- | ---: | ---: | ---: | ---: |
| `bm25` (unfiltered) | 0.0055 | 0.0045 | 0.0191 | 0.0191 |
| `distance` | 0.0983 | 0.2521 | 0.1529 | 0.2531 |
| `radius_bm25` | 0.6452 | 0.6481 | 0.6844 | 0.8354 |
| `hybrid` | 0.6490 | 0.6495 | 0.7083 | 0.8500 |

| Topic | Exact Agreement | `radius_bm25` NDCG@10 (Proxy → Human) | `hybrid` NDCG@10 (Proxy → Human) |
| --- | ---: | --- | --- |
| LV02 | 85% | 1.000 → 1.000 | 1.000 → 1.000 |
| TO03 | 90% | 0.853 → 0.853 | 0.853 → 0.853 |
| PH05 | 43% | 0.127 → 0.679 | 0.274 → 0.704 |
| CH01 | 32% | 0.441 → 0.712 | 0.414 → 0.765 |
| PI03 | 74% | 1.000 → 0.933 | 1.000 → 0.927 |

Across the 100 hand-graded venues, human and proxy grades agree exactly on 65% (Cohen's kappa `0.454`, moderate agreement), and on 66% when reduced to relevant vs. not relevant.

Three findings stand out:

- Agreement is high where the cuisine label is unambiguous (`LV02`, `TO03`) and low on the two `american` queries. On `PH05` and `CH01` the proxy rubric gives `0` to every `american (new)` venue, but the grader judged venues such as `Arts All American Cafe` and `Detroit Coney Grill` in Phoenix and `Bardo` and `Zada Jane's Corner Cafe` in Charlotte highly relevant. Much of the weakness reported for `PH05` and `CH01` in the failure cases therefore comes from the proxy label taxonomy rather than from the retrieval itself.
- The two failure topics remain the weakest under human grades (`hybrid` NDCG@10 `0.704` on `PH05` and `0.765` on `CH01`), so the cross-cuisine review noise described in the failure cases is still real.
- `hybrid` scores slightly above `radius_bm25` under human grades (NDCG@10 `0.8500` vs. `0.8354`), consistent with the proxy result. With only 5 topics and one grader, this sample supports the direction of the comparison but cannot establish a significant difference.

---

## Limitations and Future Work

Automated proxy grading cannot replace independent human relevance judgments. As shown in the failure-case breakdowns, Yelp's category taxonomy splits `american (new)` and `american (traditional)` arbitrarily and leaves 6.2% to 9.9% of evaluated amenity attributes missing (`None`). It also assigns restaurant cuisine labels to hotels (`Renaissance Phoenix Downtown Hotel`), museums (`Phoenix Art Museum`), nightclubs (`Cavo Nightclub`), and fast-food chains (`Arby's`). A real diner searching for `kid friendly american restaurant` in Phoenix might judge `Arts All American Cafe` (`american (new)`, `GoodForKids = True`) as relevant, whereas proxy grading scores it `0`. Conversely, proxy grading awards `2` to permanently closed venues (`is_open == 0`) that a real user cannot visit.

The human grading sample above covers only 5 of 25 topics with a single grader, so it cannot measure agreement between graders. Extending human grading to all 25 topics, with a second grader and explicit guidelines for cuisine match, amenity match, distance utility, and open/closed status, is the main next step for validating whether `score / max_score` and structured field boosting improve perceived search quality.

About 5,300 indexed documents still contain backslash-escaped apostrophes (`\'`) in review text. Fixing them would slightly change tokenization, so it was deferred to avoid regenerating every reported result.

Finally, this corpus is a static historical Yelp snapshot covering selected North American metro areas (such as Las Vegas, Toronto, Phoenix, Charlotte, Pittsburgh, Montreal, and Urbana-Champaign). Latency figures also reflect single-machine macOS arm64 runs with Java 21 and a warm JVM, so they measure relative overhead across methods rather than production server throughput.

---

## Reproduction Commands

All benchmark runs can be reproduced from the repository root using Python 3.12 and Java 21 (see `README.md` for environment setup).

```bash
# 1. Regenerate derived corpus files and rebuild the Lucene BM25 index
python -m src.scripts.prepare_lucene_docs --input src/resources --output data
python src/geo/create_geojson_from_pose.py
python src/geo/create_kml_from_geojson.py
python -m src.text.bm25_search --rebuild --build-only

# 2. Run the unit test suite (34 tests)
python -m unittest discover -s tests -v

# 3. Run the 25-topic 3-mile benchmark into a temporary output directory
python -m evaluation.run --output /tmp/geosearch_eval

# 3b. Score the saved 3-mile runs against the human grading sample
python -m evaluation.score_human evaluation/results/human_sample/judging_pool.tsv --allow-subset

# 4. Run the 3-profile benchmark (10 / 20 / 25 miles)
python -m evaluation.run_profiles --output /tmp/geosearch_profile_eval

# 5. Run the Las Vegas pizza CLI check (25-mile default radius)
python -m src.scripts.run_hybrid_query --query 'pizza' --latitude 36.12 --longitude -115.17 --candidate-limit 50 --top-k 10
```
