/* ============================================================
   Nammo Grid — Application Logic
   Map initialization, data fetching, layer management,
   time-lapse, guided tour, live simulation.
   ============================================================ */

// === STATE ===
const state = {
    map: null,
    heatmapLayer: null,
    cameraLayer: null,
    routeLayer: null,
    zonesLayer: null,
    highlightLayer: null,
    heatmapData: [],
    heatmapHourly: {},
    dispatch: [],
    offenders: [],
    stations: [],
    cameras: [],
    forecast: [],
    patrolRoute: null,
    mlStats: null,
    whatifData: null,
    economicStats: null,
    biasMode: false,       // false = raw, true = corrected
    whatifActive: false,
    timelapseInterval: null,
    timelapseHour: 0,
    liveSimInterval: null,
    liveSimIndex: 0,
    tourStep: 0,
    tourInterval: null,
    drawerExpanded: false,
    selectedStation: null,
    activeZoneHighlight: null,
    hoverHighlight: null
};

// === HELPERS ===
function formatHour(h) {
    const suffix = h >= 12 ? 'PM' : 'AM';
    const hour12 = h === 0 ? 12 : h > 12 ? h - 12 : h;
    return `${hour12}:00 ${suffix}`;
}

function formatNumber(n) {
    if (n >= 1e7) return `\u20B9${(n / 1e7).toFixed(2)} Cr`;
    if (n >= 1e5) return `\u20B9${(n / 1e5).toFixed(1)} L`;
    return `\u20B9${n.toLocaleString('en-IN')}`;
}

function getSeverityClass(cis) {
    if (cis > 5000) return 'severity-critical';
    if (cis > 2000) return 'severity-high';
    return 'severity-medium';
}

// === INITIALIZATION ===
async function init() {
    initMap();
    await loadAllData();
    renderKPIs();
    renderHeatmap();
    renderZones();
    renderDispatch();
    renderOffenders();
    renderForecast();
    renderStations();
    renderAIStats();
    setupEventListeners();
}

// === MAP ===
function initMap() {
    state.map = L.map('map', {
        center: [12.97, 77.59],
        zoom: 12,
        zoomControl: false
    });

    // CartoDB Positron — clean, minimalist cartography
    L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png', {
        attribution: '&copy; <a href="https://carto.com/">CARTO</a> &copy; <a href="https://www.openstreetmap.org/copyright">OSM</a>',
        maxZoom: 19
    }).addTo(state.map);

    // Zoom control on right side
    L.control.zoom({ position: 'topright' }).addTo(state.map);
}

// === DATA LOADING ===
async function loadAllData() {
    const [heatmap, hourly, dispatch, offenders, stations, cameras, forecast, patrolRoute, mlStats, whatif, stats] = await Promise.all([
        fetch('heatmap_data.json').then(r => r.json()),
        fetch('heatmap_hourly.json').then(r => r.json()),
        fetch('dispatch_queue.json').then(r => r.json()),
        fetch('habitual_offenders.json').then(r => r.json()),
        fetch('station_scorecards.json').then(r => r.json()),
        fetch('camera_locations.json').then(r => r.json()),
        fetch('forecast_data.json').then(r => r.json()),
        fetch('patrol_route.json').then(r => r.json()),
        fetch('ml_filter_stats.json').then(r => r.json()),
        fetch('whatif_data.json').then(r => r.json()),
        fetch('economic_stats.json').then(r => r.json())
    ]);

    state.heatmapData = heatmap;
    state.heatmapHourly = hourly;
    state.dispatch = dispatch;
    state.offenders = offenders;
    state.stations = stations;
    state.cameras = cameras;
    state.forecast = forecast;
    state.patrolRoute = patrolRoute;
    state.mlStats = mlStats;
    state.whatifData = whatif;
    state.economicStats = stats;
}

// === KPI RENDERING ===
function renderKPIs() {
    const s = state.economicStats;
    document.querySelector('#kpiViolations .kpi-value').textContent = s.total_violations.toLocaleString('en-IN');
    document.querySelector('#kpiCost .kpi-value').textContent = formatNumber(s.total_economic_cost);
    document.querySelector('#kpiHotspots .kpi-value').textContent = s.high_impact_count.toLocaleString('en-IN');
    document.querySelector('#kpiOffenders .kpi-value').textContent = s.habitual_offender_count.toLocaleString('en-IN');
}

// === HEATMAP ===
function renderHeatmap() {
    if (state.heatmapLayer) {
        state.map.removeLayer(state.heatmapLayer);
    }

    const hourMin = parseInt(document.getElementById('hourMin').value);
    const hourMax = parseInt(document.getElementById('hourMax').value);

    let points;

    if (state.whatifActive && state.whatifData) {
        // What-if mode: use reduced heatmap
        points = state.whatifData.heatmap.map(p => [p[0], p[1], p[2]]);
    } else if (hourMin === 0 && hourMax === 23) {
        // Full data
        points = state.heatmapData.map(p => {
            // p = [lat, lng, raw_count, cis_sum, impact_sum]
            const weight = state.biasMode ? p[4] : p[2];
            return [p[0], p[1], weight];
        });
    } else {
        // Filter by hour range — combine hourly snapshots
        const combined = {};
        for (let h = hourMin; h <= hourMax; h++) {
            const hourData = state.heatmapHourly[String(h)] || [];
            hourData.forEach(p => {
                // p = [lat, lng, raw_count, impact_sum]
                const key = `${p[0]},${p[1]}`;
                if (!combined[key]) combined[key] = [p[0], p[1], 0];
                const weight = state.biasMode ? p[3] : p[2];
                combined[key][2] += weight;
            });
        }
        points = Object.values(combined);
    }

    if (!document.getElementById('layerHeatmap').checked) return;

    // Zoom-level dependent smoothing
    const zoom = state.map ? state.map.getZoom() : 12;
    let radius = 20;
    let blur = 18;
    if (zoom <= 12) {
        radius = 20;
        blur = 18;
    } else if (zoom === 13) {
        radius = 30;
        blur = 22;
    } else if (zoom === 14) {
        radius = 42;
        blur = 28;
    } else if (zoom === 15) {
        radius = 58;
        blur = 35;
    } else {
        radius = 75;
        blur = 42;
    }

    state.heatmapLayer = L.heatLayer(points, {
        radius: radius,
        blur: blur,
        maxZoom: 16,
        max: state.biasMode ? 300 : 100,
        gradient: state.biasMode
            ? { 0.2: '#22C55E', 0.5: '#EAB308', 0.8: '#EF4444', 1.0: '#991B1B' }
            : { 0.2: '#93C5FD', 0.5: '#3B82F6', 0.8: '#1D4ED8', 1.0: '#1E3A5F' }
    }).addTo(state.map);
}

// === CAMERA MARKERS ===
function renderCameras() {
    if (state.cameraLayer) {
        state.map.removeLayer(state.cameraLayer);
        state.cameraLayer = null;
    }

    if (!document.getElementById('layerCameras').checked) return;

    const markers = state.cameras.map(cam => {
        const marker = L.circleMarker([cam.latitude, cam.longitude], {
            radius: 7,
            color: '#7C3AED',
            fillColor: '#7C3AED',
            fillOpacity: 0.8,
            weight: 2
        });
        marker.bindPopup(`
            <div class="popup-title">${cam.camera_id}</div>
            <div class="popup-detail">
                <strong>Lat:</strong> ${cam.latitude}<br>
                <strong>Lng:</strong> ${cam.longitude}<br>
                <strong>Reason:</strong> ${cam.reason}
            </div>
        `);
        return marker;
    });

    state.cameraLayer = L.layerGroup(markers).addTo(state.map);
}

// === PATROL ROUTE ===
function renderPatrolRoute() {
    if (state.routeLayer) {
        state.map.removeLayer(state.routeLayer);
        state.routeLayer = null;
    }

    if (!document.getElementById('layerRoute').checked) return;

    // Check if we have a selected station to build a localized optimized routing loop!
    if (state.selectedStation && state.selectedStation.top_junctions_data && state.selectedStation.top_junctions_data.length > 0) {
        const station = state.selectedStation;
        state.routeLayer = L.layerGroup().addTo(state.map);

        const coords = [
            [station.lat, station.lng],
            ...station.top_junctions_data.map(j => [j.lat, j.lng]),
            [station.lat, station.lng] // close the loop
        ];

        // Determine severity color gradient for route polyline
        const logMin = Math.log(1800);
        const logMax = Math.log(220000);
        const logVal = Math.log(station.total_cis);
        const ratio = Math.max(0, Math.min(1, (logVal - logMin) / (logMax - logMin)));
        const hue = (1 - ratio) * 120;
        const color = `hsl(${hue}, 85%, 45%)`;

        // Draw dynamic localized polyline
        L.polyline(coords, {
            color: color,
            weight: 4,
            opacity: 0.8,
            dashArray: '10, 8',
            lineCap: 'round'
        }).addTo(state.routeLayer);

        // Add numbered stop markers at hotspots
        station.top_junctions_data.forEach((j, i) => {
            const stopIcon = L.divIcon({
                className: 'patrol-stop-marker',
                html: `${i + 1}`,
                iconSize: [20, 20],
                iconAnchor: [10, 10]
            });

            L.marker([j.lat, j.lng], { icon: stopIcon })
                .bindPopup(`
                    <div class="popup-title">Stop ${i + 1}: Hotspot</div>
                    <div class="popup-detail">
                        <strong>Junction:</strong> ${j.name}<br>
                        <strong>CIS Score:</strong> ${Math.round(j.total_cis).toLocaleString('en-IN')} CIS<br>
                        <strong>Sector:</strong> ${station.station}
                    </div>
                `)
                .addTo(state.routeLayer);
        });

        // Add starting base station marker
        const startIcon = L.divIcon({
            className: 'patrol-stop-marker base-hq',
            html: 'HQ',
            iconSize: [22, 22],
            iconAnchor: [11, 11]
        });
        L.marker([station.lat, station.lng], { icon: startIcon })
            .bindPopup(`<strong>Sector base:</strong> ${station.station} Police Station HQ`)
            .addTo(state.routeLayer);

        // Zoom map to fit the route bounds
        const bounds = L.latLngBounds(coords);
        state.map.fitBounds(bounds, { padding: [50, 50] });

    } else {
        // Fallback: draw global optimized patrol route
        const coords = state.patrolRoute.path.map(p => [p[1], p[0]]); // [lat, lng]
        state.routeLayer = L.layerGroup().addTo(state.map);

        L.polyline(coords, {
            color: '#2563EB',
            weight: 4,
            opacity: 0.8,
            dashArray: '10, 8',
            lineCap: 'round'
        }).addTo(state.routeLayer);

        // Add stop markers
        coords.forEach((c, i) => {
            L.circleMarker(c, {
                radius: 8,
                color: '#2563EB',
                fillColor: '#FFFFFF',
                fillOpacity: 1,
                weight: 3
            }).bindPopup(`<div class="popup-title">Global Route Stop ${i + 1}</div>`)
              .addTo(state.routeLayer);
        });
    }
}

// === DISPATCH QUEUE ===
function renderDispatch() {
    const container = document.getElementById('dispatchList');
    container.innerHTML = state.dispatch.map(d => `
        <div class="dispatch-item" data-lat="${d.lat}" data-lng="${d.lng}" data-station="${d.police_station}">
            <span class="dispatch-rank">${d.rank}</span>
            <div class="dispatch-info">
                <div class="dispatch-station">${d.police_station}</div>
                <div class="dispatch-junction">${d.junction_name}</div>
            </div>
            <span class="dispatch-cis ${getSeverityClass(d.total_cis)}">${d.total_cis.toLocaleString('en-IN')}</span>
            <span class="dispatch-fly">
                <svg class="icon" style="width: 14px; height: 14px;"><use href="#icon-chevron-right"/></svg>
            </span>
        </div>
    `).join('');

    // Click-to-fly handlers
    container.querySelectorAll('.dispatch-item').forEach(item => {
        item.addEventListener('click', () => {
            const lat = parseFloat(item.dataset.lat);
            const lng = parseFloat(item.dataset.lng);
            flyToLocation(lat, lng, item.dataset.station);
        });
    });
}

// === OFFENDER HITLIST ===
function renderOffenders() {
    const container = document.getElementById('offenderGrid');
    container.innerHTML = state.offenders.slice(0, 20).map(o => `
        <div class="offender-card" data-lat="${o.lat}" data-lng="${o.lng}">
            <div class="offender-vehicle">${o.vehicle_number}</div>
            <div class="offender-count">${o.violation_count} <span>violations</span></div>
            <div class="offender-meta">${o.vehicle_type} · ${o.police_station}</div>
            <div class="offender-meta">${o.top_location}</div>
        </div>
    `).join('');

    container.querySelectorAll('.offender-card').forEach(card => {
        card.addEventListener('click', () => {
            const lat = parseFloat(card.dataset.lat);
            const lng = parseFloat(card.dataset.lng);
            flyToLocation(lat, lng);
        });
    });
}

// === FORECAST CHART ===
function renderForecast() {
    const ctx = document.getElementById('forecastChart').getContext('2d');
    const labels = state.forecast.map(f => f.ds);
    const values = state.forecast.map(f => Math.round(f.yhat));
    const upper = state.forecast.map(f => Math.round(f.yhat_upper));
    const lower = state.forecast.map(f => Math.round(f.yhat_lower));

    new Chart(ctx, {
        type: 'line',
        data: {
            labels,
            datasets: [
                {
                    label: 'Predicted Violations',
                    data: values,
                    borderColor: '#2563EB',
                    backgroundColor: 'rgba(37, 99, 235, 0.1)',
                    borderWidth: 2,
                    fill: false,
                    tension: 0.3,
                    pointRadius: 3
                },
                {
                    label: 'Upper Bound',
                    data: upper,
                    borderColor: 'transparent',
                    backgroundColor: 'rgba(37, 99, 235, 0.08)',
                    fill: '+1',
                    pointRadius: 0
                },
                {
                    label: 'Lower Bound',
                    data: lower,
                    borderColor: 'transparent',
                    backgroundColor: 'rgba(37, 99, 235, 0.08)',
                    fill: '-1',
                    pointRadius: 0
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: ctx => `${ctx.parsed.y.toLocaleString()} predicted violations`
                    }
                }
            },
            scales: {
                x: {
                    grid: { display: false },
                    ticks: { font: { family: 'JetBrains Mono', size: 10 }, maxTicksLimit: 7 }
                },
                y: {
                    grid: { color: '#F1F5F9' },
                    ticks: { font: { family: 'JetBrains Mono', size: 10 } }
                }
            }
        }
    });
}

// === STATION SCORECARDS ===
function renderStations() {
    const container = document.getElementById('stationGrid');
    container.innerHTML = state.stations.map(s => {
        const gradeClass = s.accuracy_pct >= 75 ? 'grade-a' : s.accuracy_pct >= 50 ? 'grade-b' : 'grade-c';
        const coverageClass = s.coverage_hours >= 18 ? 'grade-a' : s.coverage_hours >= 10 ? 'grade-b' : 'grade-c';
        const biasClass = s.bias_index <= 2 ? 'grade-a' : s.bias_index <= 4 ? 'grade-b' : 'grade-c';

        return `
            <div class="station-card" data-lat="${s.lat}" data-lng="${s.lng}">
                <div class="station-name">${s.station}</div>
                <div class="station-metrics">
                    <div class="station-metric">
                        <div class="station-metric-value ${gradeClass}">${s.accuracy_pct}%</div>
                        <div class="station-metric-label">Accuracy</div>
                    </div>
                    <div class="station-metric">
                        <div class="station-metric-value ${coverageClass}">${s.coverage_hours}/24</div>
                        <div class="station-metric-label">Hours Active</div>
                    </div>
                    <div class="station-metric">
                        <div class="station-metric-value ${biasClass}">${s.bias_index}x</div>
                        <div class="station-metric-label">Bias Index</div>
                    </div>
                </div>
                <div class="offender-meta" style="margin-top:8px;">
                    ${s.total_violations.toLocaleString()} violations · CIS: ${s.total_cis.toLocaleString()}
                </div>
            </div>
        `;
    }).join('');

    container.querySelectorAll('.station-card').forEach(card => {
        card.addEventListener('click', () => {
            const lat = parseFloat(card.dataset.lat);
            const lng = parseFloat(card.dataset.lng);
            flyToLocation(lat, lng);
        });
    });
}

// === AI STATS ===
function renderAIStats() {
    const s = state.mlStats;
    const container = document.getElementById('aiStats');
    container.innerHTML = `
        <div class="ai-stat-card">
            <div class="ai-stat-value">${(s.test_accuracy * 100).toFixed(1)}%</div>
            <div class="ai-stat-label">Model Accuracy</div>
            <div class="ai-stat-desc">RandomForest classifier trained on validation_status to predict false positives before manual review.</div>
        </div>
        <div class="ai-stat-card">
            <div class="ai-stat-value">${s.total_false_positives_historical.toLocaleString()}</div>
            <div class="ai-stat-label">False Positives Caught</div>
            <div class="ai-stat-desc">Historical false positive detections that wasted officer review time. Buses at bus stops, autos waiting for fares.</div>
        </div>
        <div class="ai-stat-card">
            <div class="ai-stat-value">${s.estimated_hours_wasted.toLocaleString()}</div>
            <div class="ai-stat-label">Hours Saved / Month</div>
            <div class="ai-stat-desc">Estimated monthly savings if the AI filter pre-screens incoming detections at 2 min per manual review.</div>
        </div>
    `;
}

// === FLY TO LOCATION ===
function flyToLocation(lat, lng, label) {
    state.map.flyTo([lat, lng], 15, { duration: 1.2 });

    // Remove existing highlight
    if (state.highlightLayer) {
        state.map.removeLayer(state.highlightLayer);
    }

    // Add pulsing highlight
    state.highlightLayer = L.circleMarker([lat, lng], {
        radius: 14,
        color: '#2563EB',
        fillColor: '#2563EB',
        fillOpacity: 0.2,
        weight: 3
    }).addTo(state.map);

    if (label) {
        state.highlightLayer.bindPopup(`<div class="popup-title">${label}</div>`).openPopup();
    }

    // Remove after 5 seconds
    setTimeout(() => {
        if (state.highlightLayer) {
            state.map.removeLayer(state.highlightLayer);
            state.highlightLayer = null;
        }
    }, 5000);
}

// === BIAS LENS TOGGLE ===
function toggleBiasLens() {
    state.biasMode = document.getElementById('biasToggle').checked;
    const label = document.getElementById('lensLabel');
    label.textContent = state.biasMode ? 'True Impact (CIS)' : 'Raw Detections';
    label.style.color = state.biasMode ? '#EF4444' : '#2563EB';
    renderHeatmap();
}

// === TIME-LAPSE ===
function toggleTimelapse() {
    if (state.timelapseInterval) {
        stopTimelapse();
        return;
    }

    const btn = document.getElementById('btnTimelapse');
    btn.classList.add('playing');
    const iconUse = document.querySelector('#timelapseIcon use');
    if (iconUse) iconUse.setAttribute('href', '#icon-pause');
    document.getElementById('clockOverlay').style.display = 'block';

    state.timelapseHour = 0;
    state.timelapseInterval = setInterval(() => {
        if (state.timelapseHour > 23) {
            stopTimelapse();
            return;
        }

        // Update clock display
        document.getElementById('clockTime').textContent = formatHour(state.timelapseHour);
        document.getElementById('timelapseClock').textContent = formatHour(state.timelapseHour);

        // Render this hour's heatmap
        renderTimelapseFrame(state.timelapseHour);
        state.timelapseHour++;
    }, 800);
}

function renderTimelapseFrame(hour) {
    if (state.heatmapLayer) {
        state.map.removeLayer(state.heatmapLayer);
    }

    const hourData = state.heatmapHourly[String(hour)] || [];
    const points = hourData.map(p => {
        const weight = state.biasMode ? p[3] : p[2];
        return [p[0], p[1], weight];
    });

    state.heatmapLayer = L.heatLayer(points, {
        radius: 20,
        blur: 18,
        maxZoom: 16,
        max: state.biasMode ? 50 : 30,
        gradient: state.biasMode
            ? { 0.2: '#22C55E', 0.5: '#EAB308', 0.8: '#EF4444', 1.0: '#991B1B' }
            : { 0.2: '#93C5FD', 0.5: '#3B82F6', 0.8: '#1D4ED8', 1.0: '#1E3A5F' }
    }).addTo(state.map);
}

function stopTimelapse() {
    clearInterval(state.timelapseInterval);
    state.timelapseInterval = null;
    document.getElementById('btnTimelapse').classList.remove('playing');
    const iconUse = document.querySelector('#timelapseIcon use');
    if (iconUse) iconUse.setAttribute('href', '#icon-play');
    document.getElementById('clockOverlay').style.display = 'none';
    document.getElementById('timelapseClock').textContent = '\u2014';
    renderHeatmap(); // Restore full heatmap
}

// === WHAT-IF SIMULATOR ===
function toggleWhatIf() {
    const btn = document.getElementById('btnWhatIf');
    const result = document.getElementById('whatifResult');

    if (state.whatifActive) {
        state.whatifActive = false;
        btn.classList.remove('active');
        btn.textContent = 'Simulate: Remove Top 10 Offenders';
        result.style.display = 'none';
        renderHeatmap();
    } else {
        state.whatifActive = true;
        btn.classList.add('active');
        btn.textContent = 'Reset Simulation';
        result.style.display = 'block';
        result.innerHTML = `Removing ${state.whatifData.removed_vehicles.length} vehicles reduces total CIS by <strong>${state.whatifData.reduction_pct}%</strong>`;
        renderHeatmap();
    }
}

// === LIVE SIMULATION ===
function toggleLiveSim() {
    if (state.liveSimInterval) {
        stopLiveSim();
        return;
    }

    document.getElementById('liveIndicator').style.display = 'flex';

    // Use random points from the full heatmap data
    const allPoints = [...state.heatmapData];
    state.liveSimIndex = 0;

    // Shuffle for randomness
    for (let i = allPoints.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [allPoints[i], allPoints[j]] = [allPoints[j], allPoints[i]];
    }

    state.liveSimInterval = setInterval(() => {
        if (state.liveSimIndex >= 200) {
            stopLiveSim();
            return;
        }

        const p = allPoints[state.liveSimIndex];
        if (!p) { stopLiveSim(); return; }

        // Add a pulsing marker
        const marker = L.circleMarker([p[0], p[1]], {
            radius: 6,
            color: '#EF4444',
            fillColor: '#EF4444',
            fillOpacity: 0.7,
            weight: 1
        }).addTo(state.map);

        // Fade out after 3 seconds
        setTimeout(() => {
            state.map.removeLayer(marker);
        }, 3000);

        state.liveSimIndex++;
    }, 150);
}

function stopLiveSim() {
    clearInterval(state.liveSimInterval);
    state.liveSimInterval = null;
    document.getElementById('liveIndicator').style.display = 'none';
}

// === GUIDED TOUR ===
const TOUR_STEPS = [
    {
        text: "Welcome to Nammo Grid. This is Bengaluru's parking congestion intelligence platform. We analyzed 298,450 violation records to build a tool BTP can actually use.",
        action: () => state.map.flyTo([12.97, 77.59], 12, { duration: 1.5 })
    },
    {
        text: "This heatmap shows RAW violation detections. But this is misleading — it actually maps where police officers patrol, not where the real congestion is.",
        action: () => {
            document.getElementById('biasToggle').checked = false;
            toggleBiasLens();
        }
    },
    {
        text: "Now watch what happens when we activate the Bias Lens. The same data, but corrected for patrol exposure. The hotspots shift dramatically — zones that looked safe were just under-patrolled.",
        action: () => {
            document.getElementById('biasToggle').checked = true;
            toggleBiasLens();
        }
    },
    {
        text: "Let's watch the city wake up. This time-lapse shows violations appearing through every hour of the day. Notice how detections almost completely vanish after 5 PM — a critical blind spot during evening rush hour.",
        action: () => toggleTimelapse()
    },
    {
        text: "Here are the top enforcement zones ranked by Congestion Impact Score. Click any row and the map flies directly to that junction.",
        action: () => {
            stopTimelapse();
            expandDrawer('dispatch');
            setTimeout(() => {
                const firstItem = document.querySelector('.dispatch-item');
                if (firstItem) firstItem.click();
            }, 1000);
        }
    },
    {
        text: "We identified 100 habitual offenders — vehicles with 5+ violations at the exact same location. The worst has 55 violations. These are immediate enforcement wins.",
        action: () => {
            expandDrawer('offenders');
            setTimeout(() => {
                const firstCard = document.querySelector('.offender-card');
                if (firstCard) firstCard.click();
            }, 1000);
        }
    },
    {
        text: "Strategic camera placements. Our clustering algorithm identified the 50 optimal locations for new ASTraM cameras to cover evening rush hour blind spots.",
        action: () => {
            document.getElementById('layerCameras').checked = true;
            renderCameras();
            collapseDrawer();
            if (state.cameras.length > 0) {
                state.map.flyTo([state.cameras[0].latitude, state.cameras[0].longitude], 14, { duration: 1.2 });
            }
        }
    },
    {
        text: "Station Jurisdictions (Circle Zones). Visual circles show station areas, sized by total traffic impact. Hover to inspect, click to open the performance dashboard card.",
        action: () => {
            document.getElementById('layerCameras').checked = false;
            renderCameras();
            document.getElementById('layerZones').checked = true;
            renderZones();
            if (state.stations.length > 0) {
                const s = state.stations[0];
                state.map.flyTo([s.lat, s.lng], 13, { duration: 1.5 });
                setTimeout(() => {
                    showZoneInfoCard(s, 'badge-critical', 'Critical');
                }, 1600);
            }
        }
    },
    {
        text: "Nammo Grid transforms reactive enforcement into proactive intelligence. Thank you.",
        action: () => {
            closeZoneInfoCard();
        }
    }
];

function startTour() {
    state.tourStep = 0;
    showTourStep();
}

function showTourStep() {
    if (state.tourStep >= TOUR_STEPS.length) {
        endTour();
        return;
    }

    const step = TOUR_STEPS[state.tourStep];
    const overlay = document.getElementById('tourOverlay');
    overlay.style.display = 'block';
    document.getElementById('tourStep').textContent = `${state.tourStep + 1}/${TOUR_STEPS.length}`;
    document.getElementById('tourText').textContent = step.text;

    if (step.action) step.action();

    state.tourInterval = setTimeout(() => {
        state.tourStep++;
        showTourStep();
    }, 6000);
}

function endTour() {
    clearTimeout(state.tourInterval);
    document.getElementById('tourOverlay').style.display = 'none';
    closeZoneInfoCard();
    stopTimelapse();
}

// === STATION JURISDICTION ZONES ===
function renderZones() {
    if (state.zonesLayer) {
        state.map.removeLayer(state.zonesLayer);
        state.zonesLayer = null;
    }

    if (!document.getElementById('layerZones').checked) {
        closeZoneInfoCard();
        return;
    }

    state.zonesLayer = L.layerGroup().addTo(state.map);

    state.stations.forEach(s => {
        // Continuous logarithmic HSL color interpolation
        const logMin = Math.log(1800);
        const logMax = Math.log(220000);
        const logVal = Math.log(s.total_cis);
        const ratio = Math.max(0, Math.min(1, (logVal - logMin) / (logMax - logMin)));
        
        // Hue: 120 (green) -> 60 (yellow) -> 0 (red)
        const hue = (1 - ratio) * 120;
        const color = `hsl(${hue}, 85%, 45%)`;

        // Determine severity badge label
        let severity = 'badge-low';
        let severityLabel = 'Low';
        if (ratio >= 0.75) {
            severity = 'badge-critical';
            severityLabel = 'Critical';
        } else if (ratio >= 0.45) {
            severity = 'badge-high';
            severityLabel = 'High';
        } else if (ratio >= 0.20) {
            severity = 'badge-medium';
            severityLabel = 'Moderate';
        }

        // Draw a neat point marker
        const marker = L.circleMarker([s.lat, s.lng], {
            radius: 6,
            color: color,
            fillColor: '#FFFFFF',
            fillOpacity: 1,
            weight: 2.5
        }).addTo(state.zonesLayer);

        marker.bindTooltip(`${s.station} Police Station`, { direction: 'top' });

        // Hover effect: draw temporary circle
        marker.on('mouseover', () => {
            // Scale point marker up slightly
            marker.setStyle({ radius: 8, weight: 3 });

            if (state.selectedStation === s) return; // Already locked

            // Remove any existing hover highlight
            if (state.hoverHighlight) {
                state.map.removeLayer(state.hoverHighlight);
            }

            const radius = Math.max(300, Math.min(2200, Math.sqrt(s.total_cis) * 15));
            state.hoverHighlight = L.circle([s.lat, s.lng], {
                radius: radius,
                color: color,
                fillColor: color,
                fillOpacity: 0.08,
                weight: 1.5,
                opacity: 0.4,
                interactive: false
            }).addTo(state.map);
        });

        marker.on('mouseout', () => {
            // Restore point marker size
            marker.setStyle({ radius: 6, weight: 2.5 });

            if (state.selectedStation === s) return;

            if (state.hoverHighlight) {
                state.map.removeLayer(state.hoverHighlight);
                state.hoverHighlight = null;
            }
        });

        // Click effect: lock the zone circle and open details
        marker.on('click', (e) => {
            L.DomEvent.stopPropagation(e);
            
            if (state.hoverHighlight) {
                state.map.removeLayer(state.hoverHighlight);
                state.hoverHighlight = null;
            }

            showZoneInfoCard(s, severity, severityLabel);
        });
    });
}

function showZoneInfoCard(station, severityClass, severityLabel) {
    // Clear any existing active clicked highlight
    if (state.activeZoneHighlight) {
        state.map.removeLayer(state.activeZoneHighlight);
        state.activeZoneHighlight = null;
    }

    state.selectedStation = station;
    
    // Draw the permanent highlight circle
    const radius = Math.max(300, Math.min(2200, Math.sqrt(station.total_cis) * 15));
    let color = '#22C55E';
    if (station.total_cis > 50000) color = '#EF4444';
    else if (station.total_cis > 15000) color = '#EAB308';

    state.activeZoneHighlight = L.circle([station.lat, station.lng], {
        radius: radius,
        color: color,
        fillColor: color,
        fillOpacity: 0.12,
        weight: 2,
        opacity: 0.7
    }).addTo(state.map);

    document.getElementById('zoneInfoName').textContent = station.station;
    
    const statusBadge = document.getElementById('zoneInfoStatus');
    statusBadge.textContent = `${severityLabel} Impact`;
    statusBadge.className = `zone-info-badge ${severityClass}`;
    
    document.getElementById('zoneViolations').textContent = station.total_violations.toLocaleString('en-IN');
    document.getElementById('zoneCIS').textContent = Math.round(station.total_cis).toLocaleString('en-IN');
    
    const cost = station.total_cis * 200;
    if (cost >= 1e7) {
        document.getElementById('zoneCost').textContent = `₹${(cost / 1e7).toFixed(2)} Cr`;
    } else {
        document.getElementById('zoneCost').textContent = `₹${(cost / 1e5).toFixed(1)} L`;
    }

    document.getElementById('zoneAccuracy').textContent = `${station.accuracy_pct}% approval`;
    document.getElementById('zoneHours').textContent = `${station.coverage_hours} hrs / 24`;
    document.getElementById('zoneBias').textContent = `${station.bias_index}x exposure`;
    
    document.getElementById('zoneTopOffender').textContent = station.top_offender !== "N/A" 
        ? `${station.top_offender} (${station.top_offender_count} times)`
        : 'None logged';

    // Sector Insights
    document.getElementById('zonePeakHour').textContent = station.peak_hour_interval || 'N/A';
    document.getElementById('zoneTopTag').textContent = station.top_violation_tag || 'N/A';

    // Top Junctions (Hotspots) Progress Bars List
    const hotspotList = document.getElementById('zoneHotspotList');
    if (station.top_junctions_data && station.top_junctions_data.length > 0) {
        const maxCis = Math.max(...station.top_junctions_data.map(j => j.total_cis));
        hotspotList.innerHTML = station.top_junctions_data.map(j => {
            const barWidth = maxCis > 0 ? (j.total_cis / maxCis) * 100 : 0;
            return `
                <div class="zone-hotspot-item">
                    <div class="zone-hotspot-header">
                        <span class="zone-hotspot-name" title="${j.name}">${j.name}</span>
                        <span class="zone-hotspot-cis">${Math.round(j.total_cis).toLocaleString('en-IN')} CIS</span>
                    </div>
                    <div class="zone-hotspot-bar-container">
                        <div class="zone-hotspot-bar" style="width: ${barWidth}%;"></div>
                    </div>
                </div>
            `;
        }).join('');
    } else {
        hotspotList.innerHTML = `<div style="font-size: 11px; color: var(--text-secondary);">No hotspots logged.</div>`;
    }

    // If patrol route is currently checked, redraw it dynamically for this station!
    if (document.getElementById('layerRoute').checked) {
        renderPatrolRoute();
    }

    document.getElementById('zoneInfoCard').style.display = 'block';
    
    // Zoom in on map HQ
    state.map.flyTo([station.lat, station.lng], 14, { duration: 1.2 });
}

function closeZoneInfoCard(clearStation = true) {
    document.getElementById('zoneInfoCard').style.display = 'none';
    
    const shouldClear = typeof clearStation === 'boolean' ? clearStation : true;
    
    if (shouldClear) {
        state.selectedStation = null;
        if (state.activeZoneHighlight) {
            state.map.removeLayer(state.activeZoneHighlight);
            state.activeZoneHighlight = null;
        }
    }
    
    if (state.hoverHighlight) {
        state.map.removeLayer(state.hoverHighlight);
        state.hoverHighlight = null;
    }

    // If patrol route is checked, clear it or redraw global
    if (document.getElementById('layerRoute').checked) {
        renderPatrolRoute();
    }
}

function handleZoneAction() {
    if (!state.selectedStation) return;
    
    // Deploy local patrol route dynamically
    document.getElementById('layerRoute').checked = true;
    renderPatrolRoute();
    closeZoneInfoCard(false);
}

// === INFO DATABASE & EDUCATIONAL MODALS ===
const INFO_DATABASE = {
    'kpi-violations': {
        title: "Total Violations Logged",
        sections: [
            {
                heading: "What is it?",
                text: "The total size of the historical enforcement logs recorded across Bengaluru in our dataset (January to May)."
            },
            {
                heading: "How to interpret it?",
                text: "This represents raw numbers of parking offenses logged by physical patrols. It includes both valid cases and false positives caught before processing."
            },
            {
                heading: "Operational Value",
                text: "Gives traffic police administrators a baseline of general violation volumes across the city."
            }
        ]
    },
    'kpi-cost': {
        title: "Estimated Congestion Cost",
        sections: [
            {
                heading: "What is it?",
                text: "An estimation of the cumulative economic losses in traveler delay time caused by illegal parking."
            },
            {
                heading: "How to interpret it?",
                text: "Calculated as: Total CIS * ₹200. This multiplier translates abstract congestion impacts into real-world monetary units, assuming: average 30 vehicles delayed per incident × 2 minutes average travel delay × ₹3.33 per minute value of commuter time."
            },
            {
                heading: "Operational Value",
                text: "Provides an impact metric that administrative leaders and public budget planners can easily understand to justify investments in smart camera deployments."
            }
        ]
    },
    'kpi-hotspots': {
        title: "High Impact Congestion Zones",
        sections: [
            {
                heading: "What is it?",
                text: "Specific locations whose Congestion Impact Score (CIS) falls within the critical top 30% of the entire city."
            },
            {
                heading: "How to interpret it?",
                text: "These are hotspots where parking offenses cause severe delay spikes (e.g. main-road double parking during morning office hours)."
            },
            {
                heading: "Operational Value",
                text: "Enables commanders to deploy towing crews or patrol vehicles straight to high-priority zones."
            }
        ]
    },
    'kpi-offenders': {
        title: "Habitual Offenders Blacklist",
        sections: [
            {
                heading: "What is it?",
                text: "A count of unique vehicle numbers logged with 5 or more offenses at the exact same geographic location."
            },
            {
                heading: "How to interpret it?",
                text: "Indicates vehicles that regularly abuse parking spaces at specific coordinates (e.g. commercial autos, delivery vans)."
            },
            {
                heading: "Operational Value",
                text: "Enables direct enforcement action. Penalizing these repeat violators resolves local choke points immediately."
            }
        ]
    },
    'biaslens': {
        title: "The Patrol Bias Lens",
        sections: [
            {
                heading: "What is it?",
                text: "A toggle to switch the heatmap between Raw Detections and exposure-corrected True Impact (CIS)."
            },
            {
                heading: "How to interpret it?",
                text: "Raw Detections show where officers successfully logged offenses. True Impact adjusts this by dividing by patrol hours, revealing highly congested zones that were previously hidden due to low patrol coverage."
            },
            {
                heading: "Operational Value",
                text: "Prevents confirmation bias (patrolling the same roads just because violations are frequently found there, while leaving other congested sectors ignored)."
            }
        ]
    },
    'layer-heatmap': {
        title: "Violations Heatmap",
        sections: [
            {
                heading: "What is it?",
                text: "A density layer mapping parking incidents. Scales radius dynamically based on map zoom levels for smooth visuals."
            },
            {
                heading: "How to interpret it?",
                text: "Higher intensity colors (Green to Red) indicate severe traffic blockage. Drag the sliders to filter by hour."
            }
        ]
    },
    'layer-zones': {
        title: "Station Jurisdictions (Circle Zones)",
        sections: [
            {
                heading: "What is it?",
                text: "A layer mapping semi-transparent circles representing BTP station jurisdictions."
            },
            {
                heading: "How to interpret it?",
                text: "Circles are sized by the station's total traffic congestion impact (CIS). Red represents Critical areas (>50k CIS), Yellow is High impact (>15k CIS), and Green is Moderate. Click a circle to open its detailed scorecard."
            }
        ]
    },
    'layer-cameras': {
        title: "Strategic Camera Placements",
        sections: [
            {
                heading: "What is it?",
                text: "Calculated optimal locations to install 50 new ASTraM smart traffic cameras."
            },
            {
                heading: "How to interpret it?",
                text: "Generated using K-Means clustering to place cameras in priority evening rush-hour spots currently lacking police coverage."
            },
            {
                heading: "Operational Value",
                text: "Maximizes infrastructure budget by installing cameras where they have the highest coverage yield."
            }
        ]
    },
    'layer-route': {
        title: "Optimized Patrol Routing",
        sections: [
            {
                heading: "What is it?",
                text: "An optimized driving path connecting critical hotspots in the region."
            },
            {
                heading: "How to interpret it?",
                text: "The blue dashed line shows the TSP (Traveling Salesperson) optimized path, minimizing patrol driving times between stop markers."
            }
        ]
    },
    'filter-timerange': {
        title: "Hour Range Filter",
        sections: [
            {
                heading: "What is it?",
                text: "Dual slider filter restricting the heatmap and metrics to specific hours."
            },
            {
                heading: "How to interpret it?",
                text: "Focuses analysis on specific operational windows (e.g. 9 AM to 11 AM morning office peaks)."
            }
        ]
    },
    'timelapse': {
        title: "Time-Lapse Animation",
        sections: [
            {
                heading: "What is it?",
                text: "Animates traffic density changes over the 24-hour cycle."
            },
            {
                heading: "How to interpret it?",
                text: "Click ▶ to run. Watch density shift as commuters travel. Notice the coverage gap after 5 PM when police shifts change."
            }
        ]
    },
    'simulation': {
        title: "What-If Simulator",
        sections: [
            {
                heading: "What is it?",
                text: "A simulator showing congestion reductions when top offenders are removed."
            },
            {
                heading: "How to interpret it?",
                text: "Click to run. Subtracts top 10 habitual offenders from the database and redraws the heatmap, showing overall congestion percentage drop."
            }
        ]
    },
    'livefeed': {
        title: "Live Incident Simulation Feed",
        sections: [
            {
                heading: "What is it?",
                text: "Simulates incoming real-time camera alerts from the field."
            },
            {
                heading: "How to interpret it?",
                text: "Generates real-time pulsing circles on the map to show how the console displays live incoming camera feeds."
            }
        ]
    },
    'tab-dispatch': {
        title: "Actionable Dispatch Queue",
        sections: [
            {
                heading: "What is it?",
                text: "Prioritized list of the worst 20 hotspots requiring immediate patrol team dispatch."
            },
            {
                heading: "How to interpret it?",
                text: "Hotspots are ranked by total CIS. Click any item to center and fly the map directly to that location with a pulse effect."
            }
        ]
    },
    'tab-offenders': {
        title: "Habitual Offender Hitlist",
        sections: [
            {
                heading: "What is it?",
                text: "A ranking of the most frequent repeat violators in the city."
            },
            {
                heading: "How to interpret it?",
                text: "Shows plate numbers and violation frequency. Click an offender's card to find their top violation junction."
            }
        ]
    },
    'tab-forecast': {
        title: "Bias-Adjusted Congestion Forecast",
        sections: [
            {
                heading: "What is it?",
                text: "A 7-day predictive forecast of citywide violation counts."
            },
            {
                heading: "How to interpret it?",
                text: "Generated using Meta's Prophet model. The blue line represents the predicted daily violations, while the shading indicates confidence boundaries."
            }
        ]
    },
    'tab-stations': {
        title: "Station scorecards",
        sections: [
            {
                heading: "What is it?",
                text: "Grades BTP station performance across three critical enforcement metrics."
            },
            {
                heading: "How to interpret it?",
                text: "Grades (A/B/C) evaluate: Accuracy (ratio of approved violations), Coverage (active hours logged), and Bias index (schedule skewness)."
            }
        ]
    },
    'tab-ai': {
        title: "AI False-Positive Pre-Filter",
        sections: [
            {
                heading: "What is it?",
                text: "An ML model that filters false positive detections before manual reviews."
            },
            {
                heading: "How to interpret it?",
                text: "RandomForest model classifies camera feeds. Displays accuracy rating and reviews saved (in hours)."
            }
        ]
    }
};

function openInfoModal(infoKey) {
    const data = INFO_DATABASE[infoKey];
    if (!data) return;

    document.getElementById('infoModalTitle').textContent = data.title;
    
    let html = '';
    data.sections.forEach(s => {
        html += `
            <div class="info-modal-body-section">
                <h4>${s.heading}</h4>
                <p>${s.text}</p>
            </div>
        `;
    });
    
    document.getElementById('infoModalBody').innerHTML = html;
    document.getElementById('infoModal').style.display = 'flex';
}

function closeInfoModal() {
    document.getElementById('infoModal').style.display = 'none';
}

// === DRAWER ===
function expandPanel(tabName) {
    const container = document.getElementById('panel-container');
    container.classList.remove('collapsed');
    
    // Update active state in sidebar menu buttons
    document.querySelectorAll('.menu-btn').forEach(btn => btn.classList.remove('active'));
    const activeBtn = document.querySelector(`.menu-btn[data-tab="${tabName}"]`);
    if (activeBtn) activeBtn.classList.add('active');

    // Update active state in panel sections
    document.querySelectorAll('.panel-section').forEach(sec => sec.classList.remove('active'));
    const activeSec = document.getElementById(`panel-${tabName}`);
    if (activeSec) activeSec.classList.add('active');

    // Trigger map resize since widths have shifted
    setTimeout(() => {
        if (state.map) state.map.invalidateSize();
    }, 350);
}

function collapsePanel() {
    const container = document.getElementById('panel-container');
    container.classList.add('collapsed');
    
    setTimeout(() => {
        if (state.map) state.map.invalidateSize();
    }, 350);
}

function togglePanel() {
    const container = document.getElementById('panel-container');
    if (container.classList.contains('collapsed')) {
        const activeTab = document.querySelector('.menu-btn.active');
        expandPanel(activeTab ? activeTab.dataset.tab : 'layers');
    } else {
        collapsePanel();
    }
}

// Backwards compatibility wrappers for Guided Tour
function expandDrawer(tabName) {
    expandPanel(tabName);
}

function collapseDrawer() {
    collapsePanel();
}

function toggleDrawer() {
    togglePanel();
}

// === EVENT LISTENERS ===
function setupEventListeners() {
    // Bias Lens Toggle
    document.getElementById('biasToggle').addEventListener('change', toggleBiasLens);

    // Layer toggles
    document.getElementById('layerHeatmap').addEventListener('change', renderHeatmap);
    document.getElementById('layerZones').addEventListener('change', renderZones);
    document.getElementById('layerCameras').addEventListener('change', renderCameras);
    document.getElementById('layerRoute').addEventListener('change', renderPatrolRoute);

    // Zoom listener for dynamic heatmap radius
    state.map.on('zoomend', () => {
        if (document.getElementById('layerHeatmap').checked && !state.timelapseInterval) {
            renderHeatmap();
        }
    });

    // Zone card handlers
    document.getElementById('btnZoneInfoClose').addEventListener('click', closeZoneInfoCard);
    document.getElementById('btnZoneAction').addEventListener('click', handleZoneAction);

    // Info buttons handler
    document.querySelectorAll('.info-btn').forEach(btn => {
        btn.addEventListener('click', (e) => {
            e.stopPropagation();
            openInfoModal(btn.dataset.info);
        });
    });

    // Info modal close handlers
    document.getElementById('btnCloseModal').addEventListener('click', closeInfoModal);
    document.getElementById('btnCloseModalX').addEventListener('click', closeInfoModal);
    document.getElementById('infoModal').addEventListener('click', (e) => {
        if (e.target === document.getElementById('infoModal')) {
            closeInfoModal();
        }
    });

    // Hour range sliders
    const hourMin = document.getElementById('hourMin');
    const hourMax = document.getElementById('hourMax');

    function updateHourLabels() {
        document.getElementById('hourMinLabel').textContent = formatHour(parseInt(hourMin.value));
        document.getElementById('hourMaxLabel').textContent = formatHour(parseInt(hourMax.value));
    }

    hourMin.addEventListener('input', () => { updateHourLabels(); renderHeatmap(); });
    hourMax.addEventListener('input', () => { updateHourLabels(); renderHeatmap(); });

    // Time-lapse button
    document.getElementById('btnTimelapse').addEventListener('click', toggleTimelapse);

    // What-If button
    document.getElementById('btnWhatIf').addEventListener('click', toggleWhatIf);

    // Live Simulation button
    document.getElementById('btnLiveDemo').addEventListener('click', toggleLiveSim);

    // Guided Tour
    document.getElementById('btnTour').addEventListener('click', startTour);
    document.getElementById('tourSkip').addEventListener('click', endTour);

    // Sidebar menu tab selectors
    document.querySelectorAll('.menu-btn[data-tab]').forEach(btn => {
        btn.addEventListener('click', (e) => {
            e.stopPropagation();
            expandPanel(btn.dataset.tab);
        });
    });

    // Collapsible Panel Toggle Button
    document.getElementById('btnPanelToggle').addEventListener('click', togglePanel);
}

// === GO ===
document.addEventListener('DOMContentLoaded', init);
