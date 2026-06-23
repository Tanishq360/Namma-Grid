"""
Nammo Grid — Enhanced Data Pre-processing Pipeline
Generates all JSON/Parquet files needed by the Flask API and Leaflet frontend.
"""
import pandas as pd
import numpy as np
import json
import os
from datetime import timedelta

CSV_PATH = "jan to may police violation_anonymized791b166 (1).csv"

# === OUTPUT FILES ===
OUT_PARQUET         = "processed_violations.parquet"
OUT_HEATMAP         = "heatmap_data.json"
OUT_HEATMAP_HOURLY  = "heatmap_hourly.json"
OUT_OFFENDERS       = "habitual_offenders.json"
OUT_DISPATCH        = "dispatch_queue.json"
OUT_STATIONS        = "station_scorecards.json"
OUT_WHATIF           = "whatif_data.json"
OUT_ECONOMIC        = "economic_stats.json"

# ============================================================
# HELPER FUNCTIONS
# ============================================================

def parse_violation_type(vtype_str):
    try:
        parsed = json.loads(vtype_str.replace('""', '"').strip('"'))
        if isinstance(parsed, list):
            return [v.strip() for v in parsed]
        return [str(parsed).strip()]
    except:
        return [str(vtype_str).strip()]

def get_vehicle_footprint(vtype):
    vtype = str(vtype).upper()
    if 'BUS' in vtype: return 5.0
    if vtype in ['HGV', 'TANKER', 'TRACTOR', 'LORRY/GOODS VEHICLE']: return 4.0
    if vtype in ['LGV', 'MAXI-CAB', 'MINI LORRY', 'TEMPO', 'VAN']: return 3.0
    if vtype in ['CAR', 'JEEP']: return 2.0
    if 'AUTO' in vtype: return 1.5
    if vtype in ['SCOOTER', 'MOTOR CYCLE', 'MOPED']: return 1.0
    return 1.0

def get_severity_multiplier(violations):
    severity = 1.0
    for v in violations:
        if v == 'DOUBLE PARKING':
            severity = max(severity, 4.0)
        elif v == 'PARKING IN A MAIN ROAD':
            severity = max(severity, 3.0)
        elif v == 'PARKING NEAR BUSTOP/SCHOOL/HOSPITAL ETC':
            severity = max(severity, 2.0)
        elif v == 'PARKING ON FOOTPATH':
            severity = max(severity, 1.5)
    return severity

def get_time_penalty(hour):
    if hour in [8, 9, 17, 18, 19]:
        return 3.0
    elif 6 <= hour <= 21:
        return 2.0
    return 1.0

# ============================================================
# MAIN PIPELINE
# ============================================================

def main():
    print("=" * 60)
    print("Nammo Grid — Enhanced Pre-processing Pipeline")
    print("=" * 60)

    # ----------------------------------------------------------
    # STEP 1: Load & Clean
    # ----------------------------------------------------------
    print("\n[1/8] Loading raw CSV...")
    df = pd.read_csv(CSV_PATH)
    print(f"  Loaded {len(df):,} rows.")

    # Clean vehicle type
    df['final_vehicle_type'] = df.apply(
        lambda x: x['updated_vehicle_type']
        if pd.notnull(x['updated_vehicle_type']) and x['updated_vehicle_type'] not in ['NULL', '']
        else x['vehicle_type'],
        axis=1
    )

    # Time conversions
    df['created_datetime'] = pd.to_datetime(
        df['created_datetime'].str.replace('+00', '', regex=False), errors='coerce'
    )
    df['ist_datetime'] = df['created_datetime'] + timedelta(hours=5, minutes=30)
    df['hour'] = df['ist_datetime'].dt.hour
    df['day_of_week'] = df['ist_datetime'].dt.day_name()
    df['date'] = df['ist_datetime'].dt.date

    # Drop bad rows
    df = df.dropna(subset=['latitude', 'longitude', 'hour'])
    df['latitude'] = pd.to_numeric(df['latitude'], errors='coerce')
    df['longitude'] = pd.to_numeric(df['longitude'], errors='coerce')
    df = df.dropna(subset=['latitude', 'longitude'])
    df['hour'] = df['hour'].astype(int)

    print(f"  After cleaning: {len(df):,} rows.")

    # ----------------------------------------------------------
    # STEP 2: Calculate CIS
    # ----------------------------------------------------------
    print("\n[2/8] Calculating Congestion Impact Scores...")
    df['violation_tags'] = df['violation_type'].apply(parse_violation_type)
    df['V_score'] = df['final_vehicle_type'].apply(get_vehicle_footprint)
    df['S_score'] = df['violation_tags'].apply(get_severity_multiplier)
    df['T_score'] = df['hour'].apply(get_time_penalty)
    df['P_score'] = np.where(df['junction_name'] != 'No Junction', 2.0, 1.0)
    df['CIS'] = df['V_score'] * df['S_score'] * df['T_score'] * df['P_score']

    # ----------------------------------------------------------
    # STEP 3: Patrol Bias
    # ----------------------------------------------------------
    print("\n[3/8] Calculating Patrol Bias...")
    exposure_map = df.groupby(['police_station', 'hour'])['device_id'].nunique().reset_index()
    exposure_map.rename(columns={'device_id': 'exposure_weight'}, inplace=True)
    exposure_map['exposure_weight'] = exposure_map['exposure_weight'].clip(lower=1)
    df = df.merge(exposure_map, on=['police_station', 'hour'], how='left')
    df['bias_corrected_cis'] = df['CIS'] / df['exposure_weight']

    p99 = df['bias_corrected_cis'].quantile(0.99)
    df['normalized_impact'] = (df['bias_corrected_cis'] / p99 * 100).clip(upper=100)

    # ----------------------------------------------------------
    # STEP 4: Generate Heatmap Data (aggregated for performance)
    # ----------------------------------------------------------
    print("\n[4/8] Generating heatmap data...")

    # Round coords to ~100m grid for aggregation
    df['lat_r'] = df['latitude'].round(3)
    df['lng_r'] = df['longitude'].round(3)

    # Full heatmap (all hours)
    heatmap_agg = df.groupby(['lat_r', 'lng_r']).agg(
        raw_count=('CIS', 'count'),
        cis_sum=('CIS', 'sum'),
        impact_sum=('normalized_impact', 'sum')
    ).reset_index()

    heatmap_points = []
    for _, row in heatmap_agg.iterrows():
        heatmap_points.append([
            round(row['lat_r'], 4),
            round(row['lng_r'], 4),
            round(row['raw_count'], 1),
            round(row['cis_sum'], 1),
            round(row['impact_sum'], 1)
        ])

    with open(OUT_HEATMAP, 'w') as f:
        json.dump(heatmap_points, f)
    print(f"  Full heatmap: {len(heatmap_points):,} grid cells")

    # Hourly heatmap (for time-lapse animation)
    hourly_data = {}
    for hour in range(24):
        df_hour = df[df['hour'] == hour]
        if df_hour.empty:
            hourly_data[str(hour)] = []
            continue

        h_agg = df_hour.groupby(['lat_r', 'lng_r']).agg(
            raw_count=('CIS', 'count'),
            impact_sum=('normalized_impact', 'sum')
        ).reset_index()

        points = []
        for _, row in h_agg.iterrows():
            points.append([
                round(row['lat_r'], 4),
                round(row['lng_r'], 4),
                round(row['raw_count'], 1),
                round(row['impact_sum'], 1)
            ])
        hourly_data[str(hour)] = points

    with open(OUT_HEATMAP_HOURLY, 'w') as f:
        json.dump(hourly_data, f)
    print(f"  Hourly heatmap: 24 snapshots generated")

    # ----------------------------------------------------------
    # STEP 5: Habitual Offenders
    # ----------------------------------------------------------
    print("\n[5/8] Extracting Habitual Offenders...")
    offender_counts = df.groupby(['vehicle_number', 'police_station']).agg(
        violation_count=('CIS', 'count'),
        total_cis=('CIS', 'sum'),
        lat=('latitude', 'mean'),
        lng=('longitude', 'mean')
    ).reset_index()

    habitual = offender_counts[offender_counts['violation_count'] >= 5].sort_values(
        'violation_count', ascending=False
    )

    offender_details = []
    for _, row in habitual.head(100).iterrows():
        v_df = df[(df['vehicle_number'] == row['vehicle_number']) &
                   (df['police_station'] == row['police_station'])]
        v_type = v_df['final_vehicle_type'].mode()[0] if not v_df.empty else "Unknown"
        top_junction = v_df['junction_name'].mode()[0] if not v_df.empty else "Unknown"

        offender_details.append({
            'vehicle_number': row['vehicle_number'],
            'police_station': row['police_station'],
            'violation_count': int(row['violation_count']),
            'vehicle_type': v_type,
            'top_location': top_junction,
            'total_cis_impact': round(float(row['total_cis']), 1),
            'lat': round(float(row['lat']), 5),
            'lng': round(float(row['lng']), 5)
        })

    with open(OUT_OFFENDERS, 'w') as f:
        json.dump(offender_details, f, indent=2)
    print(f"  Top {len(offender_details)} habitual offenders extracted")

    # ----------------------------------------------------------
    # STEP 6: Dispatch Queue + Station Scorecards
    # ----------------------------------------------------------
    print("\n[6/8] Building Dispatch Queue & Station Scorecards...")

    # Dispatch: top junctions by CIS
    dispatch = df.groupby(['police_station', 'junction_name']).agg(
        total_cis=('CIS', 'sum'),
        count=('CIS', 'count'),
        lat=('latitude', 'mean'),
        lng=('longitude', 'mean')
    ).reset_index().sort_values('total_cis', ascending=False).head(20)

    dispatch_list = []
    for rank, (_, row) in enumerate(dispatch.iterrows(), 1):
        dispatch_list.append({
            'rank': rank,
            'police_station': row['police_station'],
            'junction_name': row['junction_name'],
            'total_cis': round(float(row['total_cis']), 1),
            'violation_count': int(row['count']),
            'lat': round(float(row['lat']), 5),
            'lng': round(float(row['lng']), 5)
        })

    with open(OUT_DISPATCH, 'w') as f:
        json.dump(dispatch_list, f, indent=2)

    # Station Scorecards
    station_stats = []
    for station in df['police_station'].unique():
        s_df = df[df['police_station'] == station]
        total = len(s_df)
        approved = len(s_df[s_df['validation_status'] == 'approved'])
        rejected = len(s_df[s_df['validation_status'] == 'rejected'])
        validated = approved + rejected
        accuracy = round(approved / validated * 100, 1) if validated > 0 else 0.0

        # Coverage: unique hours with detections
        coverage_hours = s_df['hour'].nunique()

        # Bias index: ratio of max-hour detections to average
        hour_counts = s_df.groupby('hour').size()
        bias_index = round(hour_counts.max() / hour_counts.mean(), 1) if len(hour_counts) > 0 else 1.0

        # Top offender in this station
        top_off = s_df.groupby('vehicle_number').size().idxmax() if not s_df.empty else "N/A"
        top_off_count = int(s_df.groupby('vehicle_number').size().max()) if not s_df.empty else 0

        # Primary violation tag in this station
        tags_list = [tag for sublist in s_df['violation_tags'] for tag in sublist]
        top_tag = pd.Series(tags_list).mode()[0] if tags_list else "Unknown"

        # Peak violation hour range
        peak_h = int(hour_counts.idxmax()) if not hour_counts.empty else 0
        peak_h_ampm = "AM" if peak_h < 12 else "PM"
        peak_h_12 = 12 if peak_h % 12 == 0 else peak_h % 12
        next_h = (peak_h + 1) % 24
        next_h_ampm = "AM" if next_h < 12 else "PM"
        next_h_12 = 12 if next_h % 12 == 0 else next_h % 12
        peak_hour_interval = f"{peak_h_12} {peak_h_ampm} - {next_h_12} {next_h_ampm}"

        # Top 3 junctions with coordinates and CIS
        junc_agg = s_df.groupby('junction_name').agg(
            total_cis=('CIS', 'sum'),
            lat=('latitude', 'mean'),
            lng=('longitude', 'mean')
        ).reset_index().sort_values('total_cis', ascending=False)
        
        valid_juncs = junc_agg[junc_agg['junction_name'] != 'No Junction']
        if not valid_juncs.empty:
            top_junc_data = valid_juncs.head(3)
        else:
            top_junc_data = junc_agg.head(3)
            
        top_juncs_list = []
        for _, j_row in top_junc_data.iterrows():
            top_juncs_list.append({
                'name': j_row['junction_name'],
                'lat': round(float(j_row['lat']), 5),
                'lng': round(float(j_row['lng']), 5),
                'total_cis': round(float(j_row['total_cis']), 1)
            })

        # Average lat/lng for map positioning
        avg_lat = round(float(s_df['latitude'].mean()), 5)
        avg_lng = round(float(s_df['longitude'].mean()), 5)

        station_stats.append({
            'station': station,
            'total_violations': total,
            'approved': approved,
            'rejected': rejected,
            'accuracy_pct': accuracy,
            'coverage_hours': coverage_hours,
            'bias_index': bias_index,
            'total_cis': round(float(s_df['CIS'].sum()), 1),
            'top_offender': top_off,
            'top_offender_count': top_off_count,
            'top_violation_tag': top_tag,
            'peak_hour_interval': peak_hour_interval,
            'top_junctions_data': top_juncs_list,
            'lat': avg_lat,
            'lng': avg_lng
        })

    station_stats.sort(key=lambda x: x['total_cis'], reverse=True)

    with open(OUT_STATIONS, 'w') as f:
        json.dump(station_stats, f, indent=2)
    print(f"  Dispatch queue: {len(dispatch_list)} entries")
    print(f"  Station scorecards: {len(station_stats)} stations")

    # ----------------------------------------------------------
    # STEP 7: What-If Simulator Data
    # ----------------------------------------------------------
    print("\n[7/8] Computing What-If removal scenarios...")

    # Get top 10 offender vehicle numbers (by total CIS)
    top10_vehicles = habitual.head(10)['vehicle_number'].tolist()

    # Calculate CIS without those vehicles
    df_without = df[~df['vehicle_number'].isin(top10_vehicles)]
    original_cis = float(df['CIS'].sum())
    reduced_cis = float(df_without['CIS'].sum())
    delta_pct = round((1 - reduced_cis / original_cis) * 100, 2)

    # Generate reduced heatmap
    reduced_agg = df_without.groupby(['lat_r', 'lng_r']).agg(
        impact_sum=('normalized_impact', 'sum')
    ).reset_index()
    reduced_points = []
    for _, row in reduced_agg.iterrows():
        reduced_points.append([
            round(row['lat_r'], 4),
            round(row['lng_r'], 4),
            round(row['impact_sum'], 1)
        ])

    whatif = {
        'removed_vehicles': top10_vehicles,
        'original_total_cis': round(original_cis, 1),
        'reduced_total_cis': round(reduced_cis, 1),
        'reduction_pct': delta_pct,
        'heatmap': reduced_points
    }

    with open(OUT_WHATIF, 'w') as f:
        json.dump(whatif, f)
    print(f"  Removing top 10 offenders reduces CIS by {delta_pct}%")

    # ----------------------------------------------------------
    # STEP 8: Economic Impact
    # ----------------------------------------------------------
    print("\n[8/8] Computing Economic Impact...")

    # Formula: Each CIS point represents congestion cost
    # Conservative estimate: 1 CIS point ≈ ₹200 in delayed traffic
    # (Based on: avg 30 vehicles delayed × 2 min avg delay × ₹3.33/min value of time)
    COST_PER_CIS = 200
    total_economic_cost = original_cis * COST_PER_CIS

    # Hourly economic costs for the chart
    hourly_costs = {}
    for hour in range(24):
        h_cis = float(df[df['hour'] == hour]['CIS'].sum())
        hourly_costs[str(hour)] = round(h_cis * COST_PER_CIS)

    economic = {
        'cost_per_cis_point': COST_PER_CIS,
        'total_violations': len(df),
        'total_cis': round(original_cis, 1),
        'total_economic_cost': round(total_economic_cost),
        'total_economic_cost_cr': round(total_economic_cost / 1e7, 2),
        'hourly_costs': hourly_costs,
        'high_impact_count': int(len(df[df['normalized_impact'] > 70])),
        'habitual_offender_count': len(habitual),
        'evening_blind_spot_pct': round(len(df[df['hour'].between(17, 19)]) / len(df) * 100, 2)
    }

    with open(OUT_ECONOMIC, 'w') as f:
        json.dump(economic, f, indent=2)
    print(f"  Total economic impact: INR {economic['total_economic_cost_cr']} Cr")

    # ----------------------------------------------------------
    # SAVE PARQUET (keep for server-side filtering)
    # ----------------------------------------------------------
    cols_to_keep = [
        'latitude', 'longitude', 'final_vehicle_type', 'police_station',
        'junction_name', 'hour', 'day_of_week', 'CIS', 'bias_corrected_cis',
        'normalized_impact', 'exposure_weight', 'validation_status',
        'vehicle_number'
    ]
    df['violation_tags_str'] = df['violation_tags'].apply(lambda x: ", ".join(x))
    cols_to_keep.append('violation_tags_str')

    df_out = df[cols_to_keep]
    df_out.to_parquet(OUT_PARQUET, engine='pyarrow', compression='snappy')

    print("\n" + "=" * 60)
    print("PRE-PROCESSING COMPLETE")
    print(f"  Parquet:       {os.path.getsize(OUT_PARQUET) / 1e6:.1f} MB")
    print(f"  Heatmap:       {os.path.getsize(OUT_HEATMAP) / 1e6:.1f} MB")
    print(f"  Hourly:        {os.path.getsize(OUT_HEATMAP_HOURLY) / 1e6:.1f} MB")
    print(f"  Offenders:     {os.path.getsize(OUT_OFFENDERS) / 1e3:.0f} KB")
    print(f"  Dispatch:      {os.path.getsize(OUT_DISPATCH) / 1e3:.0f} KB")
    print(f"  Stations:      {os.path.getsize(OUT_STATIONS) / 1e3:.0f} KB")
    print(f"  What-If:       {os.path.getsize(OUT_WHATIF) / 1e6:.1f} MB")
    print(f"  Economic:      {os.path.getsize(OUT_ECONOMIC) / 1e3:.0f} KB")
    print("=" * 60)


if __name__ == "__main__":
    main()
