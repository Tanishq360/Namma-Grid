# Parking-Induced Congestion — Data Findings & Solution Ideation

**Flipkart Gridlock Hackathon 2.0 — Phase 2**
**Problem statement:** Poor Visibility on Parking-Induced Congestion
**Partners:** Bengaluru Traffic Police–ASTraM, MapmyIndia
**Source data:** `ps1_small_data.xlsx` — 940-row demo subset (full dataset ~300k rows)

---

## 1. What this dataset actually is

This is a **manual enforcement log**, not a parking-occupancy or traffic-flow dataset. Every row is a violation an officer chose to flag using a handheld device. The schema confirms this:

- `device_id` maps 1:1 to `created_by_id` (one handheld unit per officer)
- Each device almost always operates within a single `police_station` jurisdiction, but roams across multiple `location`s and sometimes multiple `junction_name`s within it (286 unique devices in this sample; 31 logged at >1 junction, only 12 crossed station boundaries)

This matters because it means **violation density in this data reflects where and when officers patrolled, not where and when illegal parking actually occurs.** That distinction should be front and center in the pitch — it's literally the "enforcement is patrol-based and reactive" gap named in the problem statement, visible in the data itself.

## 2. Key EDA findings

### Time-of-day skew (the "blind hours" problem)
Converting `created_datetime` (stored UTC) to IST:

| IST hour range | Share of violations |
|---|---|
| 3am – 2pm | ~87% of all records |
| 6am – 8am (peak) | 133 + 111 = 26% of all records |
| 2pm – 10pm | Near zero |
| 10pm – 11pm | Small secondary blip (~9–3 records) |

This is a patrol-shift artifact, not a true distribution of when illegal parking happens. Evening rush-hour curb-side parking near commercial strips — arguably the highest-congestion-impact window — is essentially invisible in this log.

### Spatial concentration
- Coordinates cluster tightly around specific Bengaluru corridors (Shivajinagar / Chickpete / Malleshwaram-area and a few outlying clusters), consistent with patrol routing rather than even city-wide coverage.
- **49% of violations have `junction_name = "No Junction"`** — meaning roughly half the problem is mid-block / corridor curb-side parking (outside markets, near bus stops), not intersection blocking. A model that only scores named junctions misses half the picture.

### Top recurring junctions (this sample)
| Junction | Violations |
|---|---|
| KR Market Junction | 54 |
| AS Char Street, Mysore Road | 42 |
| Sagar Theatre Junction | 36 |
| Safina Plaza Junction | 31 |
| Elite Junction | 30 |
| Modi Bridge Junction | 23 |
| Windsor Circle | 21 |
| RR Kalyana Mantapa, Dr. Rajkumar Road | 21 |

These recur enough even in a 940-row sample to be genuine hotspots rather than noise.

### Vehicle type mix
| Category | Share |
|---|---|
| 2-wheelers (scooter, motorcycle, moped) | ~50% |
| Cars/SUVs | ~30% |
| Autos / IPT (passenger auto, goods auto, maxi-cab) | ~14% |
| Commercial/heavy (LGV, HGV, tempo, buses, etc.) | ~5% |

Implication: a parked 2-wheeler and a parked LGV don't occupy the same carriageway footprint. Any "impact on traffic flow" score needs a per-vehicle-type lane-occupancy weight, not a flat violation count.

### Violation taxonomy
- Mostly single-tag: `NO PARKING` (425), `WRONG PARKING` (383)
- Compound violations exist and likely indicate higher severity: e.g. `PARKING IN A MAIN ROAD + WRONG PARKING` (44 cases), and several 5–6 tag combinations (e.g. adding `DOUBLE PARKING`, `PARKING NEAR BUSTOP/SCHOOL/HOSPITAL`)
- These proximity tags (`PARKING NEAR BUSTOP/SCHOOL/HOSPITAL ETC`, `PARKING IN A MAIN ROAD`) are a ready-made signal for severity weighting without needing external data.

### Data quality notes
- `description`, `closed_datetime`, and `action_taken_timestamp` are **100% null** in this sample. Worth checking whether the full 300k dataset populates them — if challans are never marked "closed" even at scale, that's an enforcement-pipeline gap worth surfacing as its own insight.
- `validation_status`: 666 approved, 159 rejected, 115 not yet reviewed. **~17% of validated rows are rejected** (false positives in the existing manual pipeline). If using this data as ground truth for an ML model, filter to `approved` rows only — or better, use the rejection patterns to learn what *not* to flag.
- `updated_vehicle_number` / `updated_vehicle_type` differ from the original ~825 times, suggesting an upstream OCR or auto-detection step that gets corrected on review — relevant if integrating a license-plate-recognition component later.
- Repeat offenders: only 9 of 924 unique vehicles appear more than once in this sample — too small a sample to read into, but worth checking at 300k scale as a "habitual violator" feature.

## 3. The central insight

> A hotspot map built directly on raw violation counts is a map of patrol routes wearing a congestion costume.

Closing that gap — separating "where enforcement looked" from "where the problem actually is," and separating "violation occurred" from "this measurably worsened traffic flow" — is the real technical core of this problem statement. Raw counts alone answer neither "visibility" nor "impact."

## 4. Solution ideation — three layers, not one model

### Layer 1: Bias-corrected hotspot mapping
Normalize violation density by enforcement exposure instead of using raw counts. Use `device_id` × `police_station` × hour-of-day as a proxy for "how much anyone was looking here," similar to the patrol-bias correction used in crime hotspot mapping. Output: a corrected hotspot map, not a patrol-activity map. Directly answers "no heatmap of parking violations" from the problem brief.

### Layer 2: Detection layer to fill the coverage gap
Since the data shows near-zero coverage after 2pm IST, the strongest angle is augmenting manual patrol with CV-based detection on existing ASTraM traffic cameras — a lightweight stationary-vehicle detector (parked beyond a duration threshold in a no-parking zone) that auto-queues candidates into the same approve/reject validation workflow this data already shows exists. This extends coverage into the blind hours without replacing officers.

### Layer 3: Impact quantification via MapmyIndia fusion
This is the half of the problem this dataset cannot answer alone — there is no speed/flow signal in it at all. Plan:
1. Spatially join violation hotspots to road segments using MapmyIndia's road network (lane count, carriageway width).
2. Pull live/historical traffic speed or travel-time data per segment.
3. Compute a **Parking Impact Score** = f(violation density, vehicle footprint × lanes blocked, estimated dwell time, proximity to junction/conflict point, observed congestion delta vs. baseline).

This is what actually turns "violation count" into "impact on traffic flow."

### Layer 4: Enforcement prioritization engine
Combine the corrected hotspot layer (1) + impact score (3) + existing proximity flags (`PARKING NEAR BUSTOP/SCHOOL/HOSPITAL`, mid-block vs. junction split) into a ranked, periodically-refreshing list of zones for targeted patrol/dispatch. Directly answers "difficult to prioritize enforcement zones."

## 5. Suggestions for the demo (achievable with the 940-row sample)

- Raw vs. exposure-corrected hotspot comparison — visually shows *why* naive heatmaps mislead.
- The shift-gap chart (hour-of-day distribution) — sets up the case for camera-based augmentation.
- Junction vs. mid-block ("No Junction") split — motivates a corridor/segment-based spatial unit, not just point-junctions.
- Vehicle-type-weighted impact illustration — even a simple footprint multiplier on existing violation counts tells a more credible "impact" story than raw counts.

## 6. Open questions to validate

- Does the full 300k-row dataset populate `description`, `closed_datetime`, and `action_taken_timestamp`, or are these consistently unused?
- What does `data_sent_to_scita` / the SCITA integration represent — is there already an automated detection signal upstream that Layer 2 could build on rather than duplicate?
- Does MapmyIndia provide a live or historical traffic-speed/congestion API for Bengaluru road segments that the hackathon can access, or would that need to be approximated?
- At 300k rows, how significant is the repeat-offender population — large enough to support a habitual-violator risk score?
