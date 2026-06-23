# Flipkart Gridlock 2.0 — PS1: Parking-Induced Congestion
## Dataset Analysis & Solution Ideation

---

## 1. Dataset Overview

| Property | Value |
|---|---|
| **Rows (demo subset)** | 940 (full: ~300k) |
| **Columns** | 24 |
| **Date range** | Nov 13 2023 → Apr 7 2024 (~5 months) |
| **Unique locations** | 379 geocoded addresses |
| **Unique lat/lon points** | 770 |
| **Unique devices (cameras)** | 286 |
| **Police stations covered** | 50 |
| **Junctions covered** | 72 named + "No Junction" |
| **Vehicle types** | 19 categories |
| **Violation types** | 31 unique combinations |

### Key Columns

| Column | Type | Description |
|---|---|---|
| `latitude`, `longitude` | float | GPS location of the violation (geocoded) |
| `location` | string | Reverse-geocoded human-readable address |
| `vehicle_type` | string | SCOOTER, CAR, MOTOR CYCLE, PASSENGER AUTO, LGV, TANKER, etc. |
| `violation_type` | JSON array | One or more of: NO PARKING, WRONG PARKING, PARKING IN A MAIN ROAD, DOUBLE PARKING, PARKING ON FOOTPATH, PARKING NEAR BUSTOP/SCHOOL/HOSPITAL, etc. |
| `offence_code` | JSON array | Numeric codes: 113 (no parking), 112 (wrong parking), 107, 111, 109, 108, 116, etc. |
| `police_station` | string | Enforcement jurisdiction (50 stations) |
| `junction_name` | string | Named BTP junction or "No Junction" |
| `device_id` | string | Camera/sensor device that captured the violation |
| `created_datetime` | datetime | When violation was detected |
| `closed_datetime` | datetime | When case was closed (NaN for 940 open cases) |
| `validation_status` | string | `approved` (666) or `rejected` (159), 115 unvalidated |
| `data_sent_to_scita` | bool | Whether forwarded to the SCITA enforcement system |

---

## 2. Key Patterns Discovered

### 🕐 Temporal Patterns — Extremely Telling

```
Hour  | Count    Interpretation
------+------    --------------------------------
0-2   | 306      Late-night violations are DOMINANT
3-4   | 103      Commercial vehicle parking overnight
5-6   | 222      Early morning / pre-rush violations
7-8   | 84       Rush hour begins
9-10  | 8        Almost zero mid-morning
11-16 | 3        DEAD ZONE — no detections at all
17-19 | 38       Evening pickup
20-23 | 176      Night builds up again
```

> [!IMPORTANT]
> **The detection is heavily skewed to nighttime/early-morning hours (midnight–6 AM accounts for ~67% of detections).** This likely means:
> 1. Cameras are more effective at night when vehicles are stationary for hours
> 2. Daytime violations are massively **under-detected** (congestion-causing violations happen primarily 8 AM–7 PM but barely show up)
> 3. There's a massive opportunity to shift detection focus to peak congestion windows

### 🚗 Vehicle Types

| Vehicle Type | Count | % |
|---|---|---|
| SCOOTER | 316 | 33.6% |
| CAR | 274 | 29.1% |
| MOTOR CYCLE | 120 | 12.8% |
| PASSENGER AUTO | 97 | 10.3% |
| MOPED | 33 | 3.5% |
| LGV | 33 | 3.5% |
| Others (TANKER, MAXI-CAB, JEEP, GOODS AUTO...) | ~67 | 7.1% |

> [!NOTE]
> Two-wheelers (SCOOTER + MOTOR CYCLE + MOPED) = **~50%** of all violations. Cars = ~29%. This matches Bengaluru's vehicle composition but **commercial vehicles (LGV, TANKER, MAXI-CAB) are disproportionately impactful** on road space despite lower counts.

### 📍 Spatial Hotspots

**Top violation zones** (by police station):
1. **Upparpet** (101) — Old city core, commercial
2. **HAL Old Airport** (79) — High-tech corridor
3. **Malleshwaram** (75) — Dense residential + commercial
4. **City Market** (66) — Market area, extreme congestion
5. **Vijayanagara** (57) — Arterial corridor

**Top junction hotspots:**
- KR Market Junction (54 violations)
- AS Char Street / Mysore Road (42)
- Sagar Theatre Junction (36)
- Safina Plaza Junction (31)
- Elite Junction (30)

> [!WARNING]
> **49% of violations (462) are tagged "No Junction"** — these are mid-block violations on carriageways, which are harder to enforce but still cause significant congestion.

### ✅ Validation & Enforcement Gap

- **80.7% approved** (666 out of 825 validated)
- **19.3% rejected** — nearly 1 in 5 detections are false positives
- **City Market has only 55.4% approval rate** vs **HAL Old Airport at 94.9%**
- This suggests camera placement and AI detection quality varies significantly by zone

---

## 3. What's Missing from the Dataset (and what to augment)

> [!IMPORTANT]
> The dataset gives us **parking violation detections**. But the problem statement asks about **congestion impact**. We need to bridge this gap.

| Missing Signal | Why It Matters | How to Get It |
|---|---|---|
| **Real-time traffic speed/flow data** | To quantify "did this parking violation slow traffic?" | MapmyIndia API (you have them as partner!), Google Maps API |
| **Road geometry** | Lane count, road width — a car parked on a 2-lane road vs. 6-lane road has very different impact | OpenStreetMap, MapmyIndia |
| **Proximity to metro/bus stops** | The problem statement mentions metro spillover | BMTC/BMRCL station coordinates |
| **Event calendar** | "Events choke intersections" — need to correlate | Publicly available or synthetic |
| **Historical traffic baselines** | To measure deviation when parking violations cluster | MapmyIndia historical data |
| **Parking infrastructure data** | Where are legal parking lots? Distance to nearest lot? | BBMP data / OpenStreetMap |

---

## 4. Solution Architecture — "ParkImpact" 🅿️🔥

### Core Thesis
> Don't just detect illegal parking. **Score every violation by how much congestion it causes**, and use that to prioritize enforcement deployment.

### Architecture Overview

```mermaid
graph TB
    subgraph Data Ingestion
        A[BTP Camera Feed<br>Parking Violations] --> D[Data Lake]
        B[MapmyIndia API<br>Live Traffic Speed] --> D
        C[OSM / Map Data<br>Road Geometry] --> D
        E[BMRCL/BMTC<br>Metro & Bus Stops] --> D
    end

    subgraph AI Engine
        D --> F[Spatial Clustering<br>DBSCAN / H3 Hexagons]
        D --> G[Congestion Impact Model<br>ΔSpeed before/after violation]
        D --> H[Temporal Pattern Mining<br>Peak hours × Hotspot severity]
        F --> I[Hotspot Scoring Engine]
        G --> I
        H --> I
    end

    subgraph Output Layer
        I --> J[🗺️ Real-time Heatmap<br>Violation × Congestion Impact]
        I --> K[📊 Enforcement Priority<br>Ranked zone list]
        I --> L[🔮 Predictive Alerts<br>Tomorrow's worst zones]
        I --> M[📈 KPI Dashboard<br>Impact metrics for BTP]
    end
```

### Feature Engineering Ideas

#### A. Congestion Impact Score (CIS) — The Star Feature ⭐

For each violation, compute:

$$CIS_i = w_1 \cdot R_i + w_2 \cdot V_i + w_3 \cdot T_i + w_4 \cdot D_i + w_5 \cdot P_i$$

Where:
- $R_i$ = **Road criticality** (inverse of lane count × road width; a violation on a 2-lane road scores higher)
- $V_i$ = **Vehicle footprint** (TANKER >> CAR >> SCOOTER in road space consumed)
- $T_i$ = **Time penalty** (peak hour violations score much higher than 2 AM violations)
- $D_i$ = **Duration proxy** (time between `created_datetime` and `closed_datetime`)
- $P_i$ = **Proximity multiplier** (near junction/metro/bus stop → much higher impact)

#### B. Spatial Features
- H3 hexagonal grid (resolution 9, ~175m) for consistent spatial binning
- Violations per hex per hour (density)
- Distance to nearest junction, metro station, bus stop
- Road type (arterial vs. collector vs. local)
- Nearby POI density (commercial zone indicator)

#### C. Temporal Features
- Hour of day, day of week
- Is peak hour (8–10 AM, 5–8 PM)?
- Rolling 7-day violation count for zone
- Trend: is this zone getting worse?

#### D. Recurrence Features
- Same vehicle caught multiple times at same location (repeat offender)
- Same location, same hour → systematic problem vs. one-off

---

## 5. Three Killer Deliverables for the Hackathon

### Deliverable 1: **Interactive Congestion Impact Heatmap** 🗺️

A web-based map (Leaflet/Mapbox + MapmyIndia tiles) showing:
- **Color-coded hexagonal grid** — red for high CIS, green for low
- **Time slider** — scrub through hours/days to see how hotspots evolve
- **Click on hex** → drill-down: violation count, vehicle types, avg CIS, trend
- **Toggle layers**: violations only, traffic speed, combined impact

> This directly answers: *"No heatmap of parking violations vs. congestion impact"*

### Deliverable 2: **Enforcement Priority Engine** 🎯

A ranked list of zones/junctions that answers: *"Where should we deploy our limited patrol vehicles RIGHT NOW?"*

Algorithm:
1. For each zone, compute **aggregate CIS** (sum of individual violation CIS)
2. Weight by **current hour** (is it peak hour? → multiply)
3. Weight by **recurrence** (chronic hotspots > one-off)
4. Weight by **enforcement gap** (zones with low `data_sent_to_scita` rate)
5. Output: Top 10 zones ranked by priority, with patrol route suggestion

> This directly answers: *"Difficult to prioritize enforcement zones"*

### Deliverable 3: **Predictive Alert System** 🔮

Using the temporal patterns in the data:
- **Time-series model** (Prophet / LSTM / XGBoost) trained on historical violations
- Predict: *"Tomorrow between 5–7 PM, KR Market Junction will have ~15 violations with estimated CIS of 87 (HIGH)"*
- **Proactive enforcement**: deploy patrols BEFORE the violations happen
- Alert via dashboard + push notification to BTP patrol commanders

> This directly answers: *"Enforcement is patrol-based and reactive"*

---

## 6. Tech Stack Recommendation

| Layer | Technology | Why |
|---|---|---|
| **Frontend** | React + Deck.gl / Kepler.gl | GPU-accelerated map visualization, hex layers native |
| **Maps** | MapmyIndia SDK | Required partner, Indian road data |
| **Backend** | FastAPI (Python) | Quick to build, great for ML model serving |
| **ML / Analytics** | scikit-learn, XGBoost, Prophet | CIS model, predictions, clustering |
| **Spatial** | H3 (Uber's hex grid), GeoPandas | Consistent spatial binning |
| **Database** | PostgreSQL + PostGIS | Spatial queries |
| **Real-time** | WebSockets / Server-Sent Events | Live dashboard updates |

---

## 7. Hackathon Strategy & Differentiators

### What makes this stand out from other teams:

1. **Not just detection — IMPACT QUANTIFICATION**. Most teams will build a violation detector. You're building a **congestion impact scorer** that tells police "this violation is costing Bengaluru X minutes of delay."

2. **Partner Integration**. MapmyIndia provides live traffic speeds. Use this to show ACTUAL speed drops near violation hotspots. The before/after visualization is incredibly compelling.

3. **Actionable Output**. BTP doesn't want dashboards they have to interpret. They want: "Go HERE, at THIS time, for THIS reason." Deliver that.

4. **The "19% False Positive" Insight**. Your data shows 19.3% rejection rate. If you can show that your system improves this (e.g., by filtering low-confidence detections before they reach SCITA), that's a real operational win.

5. **Night vs. Day Gap**. The data screams that daytime violations are under-detected. Calling this out and proposing how to fix it (better camera placement, different detection thresholds during day) shows deep understanding.

### Demo Flow for Judges:
1. **Open with the pain**: "Bengaluru loses ₹X crore/year to parking-induced congestion"
2. **Show the data gap**: "Current detection is 67% nighttime — but congestion is a daytime problem"
3. **Live demo**: Interactive heatmap with time slider → watch hotspots pulse
4. **Priority engine**: "Right now, here are the top 5 zones BTP should deploy to"
5. **Prediction**: "Tomorrow at 5 PM, these zones will be worst. Here's the pre-emptive plan"
6. **Impact metric**: "Deploying to our top 5 zones covers 40% of congestion impact with only 10% of patrol resources"

---

## 8. Quick Wins for Phase 2

Things you can build with **just this dataset** (no external data needed):

- [x] Spatial clustering of violations → hotspot map
- [x] Temporal pattern analysis → when do violations peak by zone?
- [x] Vehicle type impact weighting → which vehicle types cause most congestion?
- [x] Repeat offender detection → which vehicles/locations are chronic?
- [x] Enforcement efficiency analysis → approval rates by station, device quality
- [x] Junction vs. mid-block analysis → where are violations most dangerous?

---

## 9. Open Questions

1. **Do you have access to MapmyIndia's traffic flow API?** This would be the single biggest multiplier for the congestion impact model.
2. **Is the full 300k dataset the same schema?** Any additional columns?
3. **Are there any other datasets from the organizers** (e.g., road network, metro station locations)?
4. **What's the demo format?** Web app? Presentation? Jupyter notebook?
5. **Phase 2 deadline?** This determines how much we can build vs. simulate.
