"""
Nammo Grid — Flask API Server
Serves pre-computed JSON data to the Leaflet frontend.
"""
from flask import Flask, jsonify, request, send_from_directory
import json
import os

app = Flask(__name__, static_folder='.', static_url_path='')

# ============================================================
# DATA LOADING (once at startup)
# ============================================================
DATA_DIR = os.path.dirname(os.path.abspath(__file__))

def load_json(filename):
    path = os.path.join(DATA_DIR, filename)
    with open(path, 'r') as f:
        return json.load(f)

print("Loading data files...")
HEATMAP_DATA     = load_json('heatmap_data.json')
HEATMAP_HOURLY   = load_json('heatmap_hourly.json')
OFFENDERS        = load_json('habitual_offenders.json')
DISPATCH         = load_json('dispatch_queue.json')
STATIONS         = load_json('station_scorecards.json')
WHATIF           = load_json('whatif_data.json')
ECONOMIC         = load_json('economic_stats.json')
CAMERAS          = load_json('camera_locations.json')
FORECAST         = load_json('forecast_data.json')
PATROL_ROUTE     = load_json('patrol_route.json')
ML_STATS         = load_json('ml_filter_stats.json')
print("All data loaded.")


# ============================================================
# ROUTES
# ============================================================

@app.route('/')
def index():
    return send_from_directory('.', 'index.html')


@app.route('/api/heatmap')
def heatmap():
    """Full heatmap data: [[lat, lng, raw_count, cis_sum, impact_sum], ...]"""
    return jsonify(HEATMAP_DATA)


@app.route('/api/heatmap_hourly')
def heatmap_hourly():
    """Hourly heatmap snapshots for time-lapse: {"0": [...], "1": [...], ...}"""
    return jsonify(HEATMAP_HOURLY)


@app.route('/api/stats')
def stats():
    """Aggregate KPIs including economic impact."""
    return jsonify(ECONOMIC)


@app.route('/api/offenders')
def offenders():
    """Top 100 habitual offenders."""
    return jsonify(OFFENDERS)


@app.route('/api/dispatch')
def dispatch():
    """Top 20 junctions by aggregate CIS."""
    return jsonify(DISPATCH)


@app.route('/api/stations')
def stations():
    """Station performance scorecards."""
    return jsonify(STATIONS)


@app.route('/api/cameras')
def cameras():
    """Strategic camera placement locations."""
    return jsonify(CAMERAS)


@app.route('/api/forecast')
def forecast():
    """Prophet forecast data."""
    return jsonify(FORECAST)


@app.route('/api/patrol_route')
def patrol_route():
    """Optimized patrol route."""
    return jsonify(PATROL_ROUTE)


@app.route('/api/ml_stats')
def ml_stats():
    """AI false-positive filter statistics."""
    return jsonify(ML_STATS)


@app.route('/api/whatif')
def whatif():
    """What-if simulator data (top 10 offenders removed)."""
    return jsonify(WHATIF)


# ============================================================
# RUN
# ============================================================
if __name__ == '__main__':
    app.run(debug=True, port=5000)
