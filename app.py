import streamlit as st
import pandas as pd
import pydeck as pdk
import json

# ==========================================
# PAGE CONFIG & "CLEAN ANALYTICS" THEME
# ==========================================
st.set_page_config(page_title="Nammo Grid | BTP Intelligence", layout="wide", initial_sidebar_state="expanded")

# Inject Custom CSS for "Clean Analytics" Light Theme
st.markdown("""
<style>
    /* Clean Light Theme Colors */
    :root {
        --primary: #0066cc;
        --bg-color: #f8f9fa;
        --card-bg: #ffffff;
        --text-color: #212529;
        --success: #28a745;
        --warning: #ffc107;
        --danger: #dc3545;
    }
    
    .main { background-color: var(--bg-color); }
    h1, h2, h3 { color: var(--text-color); font-weight: 600; }
    
    .metric-card {
        background: var(--card-bg);
        border-radius: 8px;
        padding: 15px;
        box-shadow: 0 4px 6px rgba(0,0,0,0.05);
        border: 1px solid #e9ecef;
        margin-bottom: 10px;
    }
    
    .hitlist-card {
        border-left: 5px solid var(--danger);
    }
</style>
""", unsafe_allow_html=True)

# ==========================================
# DATA LOADING (CACHED FOR PERFORMANCE)
# ==========================================
@st.cache_data
def load_data():
    df = pd.read_parquet("processed_violations.parquet")
    with open("habitual_offenders.json", "r") as f:
        offenders = json.load(f)
    with open("ml_filter_stats.json", "r") as f:
        ml_stats = json.load(f)
    with open("forecast_data.json", "r") as f:
        forecast = json.load(f)
    with open("camera_locations.json", "r") as f:
        cameras = json.load(f)
        
    # Convert string tags back to list for display if needed
    if 'violation_tags_str' in df.columns:
        df['violation_tags'] = df['violation_tags_str'].apply(lambda x: x.split(", ") if isinstance(x, str) else [])
        
    return df, offenders, ml_stats, forecast, cameras

df, offenders, ml_stats, forecast, cameras = load_data()

# ==========================================
# SIDEBAR CONTROLS
# ==========================================
st.sidebar.title("🚔 Nammo Grid Controls")
st.sidebar.markdown("---")

# 1. The Core Innovation Toggle
st.sidebar.subheader("Visualization Mode")
view_mode = st.sidebar.radio(
    "Select Map Metric:",
    ["Raw Detections (Patrol Bias)", "True Congestion Impact (CIS)"],
    help="Raw Detections just show where police officers patrol. True Impact removes bias and highlights actual gridlock causes."
)

st.sidebar.markdown("---")
# Time Filter
st.sidebar.subheader("Time Filter")
selected_hour = st.sidebar.slider("Hour of Day", 0, 23, (8, 20))

# Filter dataframe based on hour
df_filtered = df[(df['hour'] >= selected_hour[0]) & (df['hour'] <= selected_hour[1])]

st.sidebar.markdown("---")
# Innovation 2: AI Filter Status
st.sidebar.subheader("🤖 AI False-Positive Filter")
st.sidebar.success(f"Status: ACTIVE")
st.sidebar.markdown(f"**Accuracy:** {ml_stats['test_accuracy']*100:.1f}%")
st.sidebar.markdown(f"**Hours Saved/Mo:** {ml_stats['estimated_hours_wasted']} hrs")
st.sidebar.caption(ml_stats['pitch'])


# ==========================================
# MAIN DASHBOARD
# ==========================================
st.title("Nammo Grid: Predictive Congestion Intelligence")
st.markdown("Transforming reactive parking enforcement into proactive urban intelligence.")

# Row 1: KPI Metrics
col1, col2, col3, col4 = st.columns(4)
with col1:
    st.markdown('<div class="metric-card"><h4>Total Violations</h4><h2>{}</h2></div>'.format(f"{len(df_filtered):,}"), unsafe_allow_html=True)
with col2:
    st.markdown('<div class="metric-card"><h4>High Impact Hotspots</h4><h2>{}</h2></div>'.format(f"{len(df_filtered[df_filtered['bias_corrected_cis'] > df_filtered['bias_corrected_cis'].quantile(0.9)]):,}"), unsafe_allow_html=True)
with col3:
    st.markdown('<div class="metric-card"><h4>Habitual Offenders</h4><h2>{}</h2></div>'.format(len(offenders)), unsafe_allow_html=True)
with col4:
    st.markdown('<div class="metric-card"><h4>Patrol Routes Optimized</h4><h2>1</h2></div>', unsafe_allow_html=True)

# Row 2: The 3D Map
st.subheader("Interactive 3D Impact Map")

# Configure PyDeck HexagonLayer based on toggle
if view_mode == "True Congestion Impact (CIS)":
    weight_col = "normalized_impact"
    color_range = [
        [255, 255, 178], [254, 204, 92], [253, 141, 60], [240, 59, 32], [189, 0, 38]
    ] # Yellow to Dark Red (Danger)
else:
    weight_col = None # Simple count
    color_range = [
        [241, 238, 246], [189, 201, 225], [116, 169, 207], [43, 140, 190], [4, 90, 141]
    ] # Blue shades (Standard heatmap)

layer = pdk.Layer(
    'HexagonLayer',
    data=df_filtered,
    get_position='[longitude, latitude]',
    get_weight=weight_col if weight_col else '1',
    color_range=color_range,
    elevation_scale=50,
    elevation_range=[0, 3000],
    pickable=True,
    extruded=True,
    radius=150,
)

# Set the initial viewport
view_state = pdk.ViewState(
    latitude=df['latitude'].mean(),
    longitude=df['longitude'].mean(),
    zoom=11,
    pitch=45,
    bearing=0
)

st.pydeck_chart(pdk.Deck(
    layers=[layer],
    initial_view_state=view_state,
    tooltip={"text": "Concentration / Impact Level"}
))

# Row 3: Tabs for Intelligence Panels
tab1, tab2, tab3, tab4 = st.tabs([
    "🚨 Actionable Dispatch Queue", 
    "🚫 Habitual Offender Hitlist",
    "📈 Predictive Forecast (24hr)",
    "📷 Strategic Camera Placements"
])

with tab1:
    st.subheader("Live Dispatch Queue")
    st.write("Ranked list of locations requiring immediate patrol based on current Congestion Impact Score.")
    
    # Calculate current impact by junction
    dispatch_df = df_filtered.groupby(['police_station', 'junction_name'])['CIS'].sum().reset_index()
    dispatch_df = dispatch_df.sort_values('CIS', ascending=False).head(10)
    
    # Format beautifully
    st.dataframe(dispatch_df, use_container_width=True, hide_index=True)
    
with tab2:
    st.subheader("Priority Target: Habitual Offenders")
    st.write("Vehicles with chronic repeat offenses at the same location. Seize these first.")
    
    # Show Top 5 as cards
    cols = st.columns(5)
    for i in range(5):
        if i < len(offenders):
            off = offenders[i]
            with cols[i]:
                st.markdown(f"""
                <div class="metric-card hitlist-card">
                    <h4 style="color:var(--danger)">{off['vehicle_number']}</h4>
                    <p><b>{off['violation_count']}</b> violations</p>
                    <p><i>{off['vehicle_type']}</i></p>
                    <small>{off['police_station']}</small>
                </div>
                """, unsafe_allow_html=True)

with tab3:
    st.subheader("Bias-Adjusted Congestion Forecast")
    st.write("We stripped out police patrol schedules to predict actual underlying congestion volume for the next 7 days.")
    
    forecast_df = pd.DataFrame(forecast)
    # Plotly or simple line chart
    st.line_chart(forecast_df.set_index('ds')['yhat'])
    
with tab4:
    st.subheader("Strategic 'Blind Spot' Camera Placement")
    st.write("Calculated top 50 coordinates to install ASTraM cameras to cover evening rush hour blind spots.")
    cam_df = pd.DataFrame(cameras)
    st.dataframe(cam_df[['camera_id', 'latitude', 'longitude', 'reason']].head(10), use_container_width=True, hide_index=True)
