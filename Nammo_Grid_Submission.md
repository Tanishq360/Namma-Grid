# Nammo Grid — Bengaluru Parking Congestion Intelligence Console

**Hackathon Submission Category**: Smart Cities & Infrastructure, AI/ML for Governance, Intelligent Traffic Systems

---

## 📸 Console Preview

![Nammo Grid Dashboard Overview](images/initial_dashboard.png)
*Figure 1: Rebranded Nammo Grid Dashboard featuring a clean, grayscale map and floating glassmorphic KPIs.*

---

## 1. Executive Summary

**Nammo Grid** is a state-of-the-art spatial intelligence console designed for the **Bengaluru Traffic Police (BTP)**. While current smart-city solutions rely on simple, reactive violation counts, **Nammo Grid** implements a predictive, bias-corrected architecture. 

By analyzing **298,450 historical enforcement logs**, the platform calculates the **True Congestion Impact Score (CIS)** by eliminating **patrol schedule exposure bias** (the tendency to only log violations where and when officers are patrolling). The console equips commanders with an actionable dispatch queue, dynamic localized patrol loops, 7-day predictive analytics, and an AI-driven camera pre-screening filter to save hundreds of reviewer hours per month.

---

## 2. The Core Problem Statement

Bengaluru's traffic gridlock is a major economic drain. Choke points are heavily worsened by illegal and wrong parking (e.g. double parking, footpath encroachment, parking on main arterial roads). BTP logs thousands of offenses daily, but the dataset is heavily skewed:
1. **Patrol Schedule Exposure Bias**: Police officers patrol in fixed shifts and routes. The raw data indicates *where officers were*, not necessarily where the most severe congestion occurs. Under-patrolled areas are under-represented, leading to confirmation bias.
2. **Shift Change Blind Spots**: Violations logged drop to near-zero during afternoon and evening police shift changes (e.g., 5 PM to 7 PM)—exactly during evening peak rush hour.
3. **Review Overhead**: ASTraM smart camera feeds suffer from high rates of false positives (e.g., autos waiting 2 minutes for a fare logged as "wrong parking"), creating a bottleneck for manual reviews.

---

## 3. The Nammo Grid Architecture & Math Engines

Nammo Grid corrects these gaps using a four-tier data processing pipeline.

### A. The Congestion Impact Score (CIS)
To evaluate the true severity of a violation, we calculate a multi-variable **Congestion Impact Score (CIS)**:
$$\text{CIS} = V_{\text{footprint}} \times S_{\text{severity}} \times T_{\text{time}} \times P_{\text{proximity}}$$

* **Vehicle Footprint ($V$)**: Area footprint multiplier (e.g., Lorry/Bus = $5.0$, SUV/Car = $2.0$, Auto = $1.5$, Scooter = $1.0$).
* **Severity Multiplier ($S$)**: Impact of the violation type (Double Parking = $4.0$, Parking on Main Road = $3.0$, Near Bus Stop = $2.0$, Footpath = $1.5$).
* **Time Penalty ($T$)**: Congestion weight during hours (Peak office hours [8-10 AM, 5-7 PM] = $3.0$, Daytime [6 AM-9 PM] = $2.0$, Night = $1.0$).
* **Proximity Penalty ($P$)**: Multiplier if offense is near a major junction ($2.0$ vs $1.0$ otherwise).

### B. Patrol Schedule Exposure Bias Correction
To expose hidden choke points, we calculate the BTP **Exposure Weight** ($\text{EW}$) for each police station jurisdiction ($J$) at each hour ($H$), defined as the number of unique active device IDs logging violations.
We then compute the **Bias-Corrected CIS**:
$$\text{CIS}_{\text{corrected}} = \frac{\text{CIS}}{\text{EW}(J, H)}$$
Switching the **Bias Lens** toggle on the console recalculates density coordinates, shifting the heatmap from raw officer logs to under-patrolled areas that require immediate dispatch.

### C. 7-Day Prophet Congestion Forecasting
We train a **Meta Prophet time-series model** on daily violation counts. The model incorporates weekly seasonality and holiday calendars, providing BTP commanders with predictive metrics for the next 7 days, bounded by confidence intervals.

### D. AI False-Positive Pre-Filter
To save BTP manual review time, we trained a **RandomForest Classifier** on historical verification statuses (`approved` vs `rejected`). The model pre-screens incoming camera feeds, predicting whether a flag is a false positive with **85.3% accuracy**, saving BTP an estimated **540 reviewer hours/month**.

### E. K-Means Camera Placement
To solve the shift-change blind spot, we run **K-Means clustering** over peak-hour, high-impact coordinates to identify the **50 optimal locations** to install new ASTraM smart cameras, maximizing coverage yield.

---

## 4. Key Console Features (User Interface Redesign)

Nammo Grid features a redesigned UI optimized for split-second decisions:

* **Left Sidebar vertical navigation**: A narrow menu toolbar housing SVG vector icon selectors (Layers, Dispatch, Offenders, Forecasts, Stations, AI). Replaces bottom drawers and removes emojis entirely.
* **Collapsible Details Drawer**: A slide-out panel next to the sidebar displaying list metrics. Toggling the drawer slides it out of view, automatically resizing the map workspace.
* **Positron Grayscale Cartography**: Switches map tiles to CartoDB Positron. The light, low-contrast grayscale base makes violations heatmaps and markers highly readable.
* **KPI HUD Capsules**: Floating widgets over the map that track Total Violations, Congestion Cost (calculated as $\text{CIS} \times \text{INR 200}$ value-of-time delay), and High Impact Zones. Includes educational `ⓘ` hover modals.
* **Dynamic Localized Routing Loops**: Clicking "Deploy Patrol Route" on a station's card uses a Traveling Salesperson (TSP) heuristic to draw a closed patrol loop connecting the station's HQ base to its top 3 local hotspots on the map, centering the viewport.

---

## 5. Visual Feature Walkthrough

### Feature A: Command Console & Grayscale Positron Map
The dashboard initializes on the **Layers & Filters** tab. Floating KPI badges are visible over the grayscale map. The **Bias Lens** floats in the top-right corner to toggle raw vs true impact heatmaps.

![Nammo Grid Dashboard Overview](images/initial_dashboard.png)
*Figure 2: The default layout with left sidebar menus, floating KPIs, and grayscale POSITRON map rendering.*

### Feature B: Enriched Station Scorecards & Sector Insights
Clicking a station jurisdiction marker opens the floating **Zone Details Card** on the right, showcasing Sector Insights (peak hour interval, primary violation type) and a list of the top 3 hotspots with scaling progress bars.

![Sleek Station Scorecard Details Card](images/station_scorecard.png)
*Figure 3: Details Card displaying sector metrics, peak hours, and primary hotspots with proportional progress bars.*

### Feature C: Localised Patrol Routing Loops
Clicking the "Deploy Patrol Route" action on the scorecard draws an animated patrol loop connecting the station HQ (marked `HQ`) to the top three hotspots (marked `1`, `2`, and `3`), allowing local teams to plan congestion clearing routes.

![Dynamic Local TSP Routing Loop](images/patrol_route.png)
*Figure 4: Active patrol loop optimized for local station enforcement.*

### Feature D: Collapsible Map Panels
To focus on spatial mapping details, clicking the chevron button collapses the panels container, sliding the sidebar away and resizing the Leaflet workspace to full width.

![Collapsible Left Sidebar Panel View](images/collapsed_panel.png)
*Figure 5: Panel collapsed state displaying a full-width map workspace.*

### Feature E: Educational Feature Explanations
Clicking any `ⓘ` info button opens a glassmorphic modal with detailed descriptions of what the feature does, how to interpret it, and its operational value.

![Glassmorphic Feature Explanations Modal](images/info_modal.png)
*Figure 6: Explanation Modal popup describing feature metrics and their operational value.*

---

## 6. Real-World Operational Impact

By deploying **Nammo Grid**, BTP can transition from reactive enforcement to proactive, targeted interventions:

1. **Strategic Allocation**: Direct officers to true impact hotspots rather than raw detection zones, optimizing officer dispatch.
2. **Economic Savings**: Targeted clearing of hotspots immediately recovers travel delays, saving commuter time representing lakhs of rupees in congestion costs.
3. **Automated Screening**: The RandomForest model pre-filters 85% of false alerts, reducing reviewer fatigue and accelerating response times.
4. **Targeted Enforcement**: The Habitual Offenders hitlist allows commanders to target repeat offenders directly for warnings or license suspensions.
