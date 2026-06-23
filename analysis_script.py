import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta

CSV_PATH = r"jan to may police violation_anonymized791b166 (1).csv"

# Read all data
rows = []
with open(CSV_PATH, 'r', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    for row in reader:
        rows.append(row)

print(f"Total rows: {len(rows)}")
print(f"Columns: {list(rows[0].keys())}")

# ============ DATE RANGE ============
dates = []
for r in rows:
    try:
        dt = datetime.fromisoformat(r['created_datetime'].replace('+00',''))
        dates.append(dt)
    except:
        pass
print(f"\nDate range: {min(dates)} to {max(dates)}")

# ============ VEHICLE TYPE ============
print("\n=== VEHICLE TYPE DISTRIBUTION ===")
vt = Counter(r['vehicle_type'] for r in rows)
for k, v in vt.most_common(25):
    print(f"  {k}: {v} ({v/len(rows)*100:.1f}%)")

# ============ VIOLATION TYPE ============
print("\n=== VIOLATION TYPE DISTRIBUTION ===")
violation_flat = Counter()
violation_combos = Counter()
for r in rows:
    vtype = r['violation_type']
    try:
        parsed = json.loads(vtype.replace('""','"').strip('"'))
        if isinstance(parsed, list):
            for v in parsed:
                violation_flat[v.strip()] += 1
            combo = " + ".join(sorted(set(v.strip() for v in parsed)))
            violation_combos[combo] += 1
        else:
            violation_flat[str(parsed)] += 1
            violation_combos[str(parsed)] += 1
    except:
        violation_flat[vtype] += 1
        violation_combos[vtype] += 1

print("Individual violations:")
for k, v in violation_flat.most_common(20):
    print(f"  {k}: {v}")
print("\nTop violation combos:")
for k, v in violation_combos.most_common(20):
    print(f"  {k}: {v}")

# ============ POLICE STATION ============
print("\n=== POLICE STATION DISTRIBUTION (Top 30) ===")
ps = Counter(r['police_station'] for r in rows)
for k, v in ps.most_common(30):
    print(f"  {k}: {v} ({v/len(rows)*100:.1f}%)")
print(f"Total unique police stations: {len(ps)}")

# ============ JUNCTION ============
print("\n=== JUNCTION DISTRIBUTION (Top 30) ===")
jn = Counter(r['junction_name'] for r in rows)
for k, v in jn.most_common(30):
    print(f"  {k}: {v} ({v/len(rows)*100:.1f}%)")
no_jn = jn.get('No Junction', 0)
print(f"No Junction: {no_jn} ({no_jn/len(rows)*100:.1f}%)")
print(f"Total unique junctions: {len(jn)}")

# ============ HOURLY (UTC and IST) ============
print("\n=== HOURLY DISTRIBUTION (UTC) ===")
hour_utc = Counter()
hour_ist = Counter()
for dt in dates:
    hour_utc[dt.hour] += 1
    ist = dt + timedelta(hours=5, minutes=30)
    hour_ist[ist.hour] += 1

for h in range(24):
    print(f"  UTC {h:02d}: {hour_utc.get(h, 0):>6}  |  IST {h:02d}: {hour_ist.get(h, 0):>6}")

# ============ DAY OF WEEK ============
print("\n=== DAY OF WEEK DISTRIBUTION ===")
dow = Counter()
for dt in dates:
    ist = dt + timedelta(hours=5, minutes=30)
    dow[ist.strftime('%A')] += 1
for day in ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']:
    print(f"  {day}: {dow.get(day,0)}")

# ============ MONTHLY ============
print("\n=== MONTHLY DISTRIBUTION ===")
monthly = Counter()
for dt in dates:
    ist = dt + timedelta(hours=5, minutes=30)
    monthly[ist.strftime('%Y-%m')] += 1
for k in sorted(monthly.keys()):
    print(f"  {k}: {monthly[k]}")

# ============ VALIDATION STATUS ============
print("\n=== VALIDATION STATUS ===")
vs = Counter(r['validation_status'] for r in rows)
for k, v in vs.most_common():
    print(f"  {k}: {v} ({v/len(rows)*100:.1f}%)")

# Approval rate by police station (top stations only)
print("\n=== APPROVAL RATE BY POLICE STATION (Top 20 by volume) ===")
station_approved = defaultdict(int)
station_rejected = defaultdict(int)
station_total_validated = defaultdict(int)
for r in rows:
    st = r['police_station']
    if r['validation_status'] == 'approved':
        station_approved[st] += 1
        station_total_validated[st] += 1
    elif r['validation_status'] == 'rejected':
        station_rejected[st] += 1
        station_total_validated[st] += 1

top_stations = [s for s, _ in ps.most_common(20)]
for s in top_stations:
    total = station_total_validated.get(s, 0)
    approved = station_approved.get(s, 0)
    if total > 0:
        print(f"  {s}: {approved}/{total} approved ({approved/total*100:.1f}%), rejected {station_rejected.get(s,0)}")

# ============ DEVICE ANALYSIS ============
print("\n=== DEVICE ANALYSIS ===")
devices = Counter(r['device_id'] for r in rows)
print(f"Total unique devices: {len(devices)}")
print(f"Top 15 devices by volume:")
for k, v in devices.most_common(15):
    print(f"  {k}: {v}")

# Devices spanning multiple stations
device_stations = defaultdict(set)
for r in rows:
    device_stations[r['device_id']].add(r['police_station'])
multi_station = {d: s for d, s in device_stations.items() if len(s) > 1}
print(f"Devices operating across multiple stations: {len(multi_station)}")

# ============ REPEAT OFFENDER ANALYSIS ============
print("\n=== REPEAT OFFENDER ANALYSIS ===")
vehicle_counts = Counter(r['vehicle_number'] for r in rows)
repeat_offenders = {v: c for v, c in vehicle_counts.items() if c > 1}
print(f"Total unique vehicles: {len(vehicle_counts)}")
print(f"Repeat offenders (>1 violation): {len(repeat_offenders)}")
print(f"Top repeat offenders:")
for k, v in Counter(repeat_offenders).most_common(20):
    print(f"  {k}: {v} violations")

# Repeat at SAME location
vehicle_location = defaultdict(lambda: Counter())
for r in rows:
    vehicle_location[r['vehicle_number']][r['police_station']] += 1
repeat_same_zone = 0
for vn, locs in vehicle_location.items():
    for loc, cnt in locs.items():
        if cnt > 1:
            repeat_same_zone += 1
print(f"Vehicle-station combinations with repeat violations: {repeat_same_zone}")

# ============ DATA QUALITY ============
print("\n=== DATA QUALITY ===")
for col in ['description', 'closed_datetime', 'action_taken_timestamp', 'data_sent_to_scita_timestamp']:
    null_count = sum(1 for r in rows if r[col] in ['NULL', '', None, 'null'])
    print(f"  {col}: {null_count} NULL ({null_count/len(rows)*100:.1f}%)")

# data_sent_to_scita
print("\n=== DATA SENT TO SCITA ===")
scita = Counter(r['data_sent_to_scita'] for r in rows)
for k, v in scita.most_common():
    print(f"  {k}: {v} ({v/len(rows)*100:.1f}%)")

# ============ UPDATED vs ORIGINAL VEHICLE TYPE ============
print("\n=== VEHICLE TYPE CORRECTIONS ===")
updated_count = 0
type_changes = Counter()
for r in rows:
    if r['updated_vehicle_type'] and r['updated_vehicle_type'] not in ['NULL', '', None]:
        if r['updated_vehicle_type'] != r['vehicle_type']:
            updated_count += 1
            type_changes[f"{r['vehicle_type']} -> {r['updated_vehicle_type']}"] += 1
print(f"Rows with vehicle type correction: {updated_count}")
print("Top corrections:")
for k, v in type_changes.most_common(15):
    print(f"  {k}: {v}")

# ============ SPATIAL CLUSTERING INSIGHT ============
print("\n=== SPATIAL SPREAD ===")
lats = [float(r['latitude']) for r in rows if r['latitude']]
lons = [float(r['longitude']) for r in rows if r['longitude']]
print(f"Lat range: {min(lats):.4f} to {max(lats):.4f}")
print(f"Lon range: {min(lons):.4f} to {max(lons):.4f}")

# Check how many unique lat/lon combos
coords = Counter((r['latitude'], r['longitude']) for r in rows)
print(f"Unique lat/lon combinations: {len(coords)}")
print(f"Top 15 exact coordinates (most violations at single point):")
for k, v in coords.most_common(15):
    # Find the location name
    loc = next(r['location'] for r in rows if r['latitude'] == k[0] and r['longitude'] == k[1])
    print(f"  ({k[0]}, {k[1]}): {v} violations — {loc[:80]}")

# ============ PEAK HOUR CONGESTION WINDOW ============
print("\n=== PEAK HOUR (8-10AM, 5-8PM IST) vs OFF-PEAK ===")
peak_morning = 0
peak_evening = 0
off_peak = 0
for dt in dates:
    ist = dt + timedelta(hours=5, minutes=30)
    h = ist.hour
    if 8 <= h <= 9:
        peak_morning += 1
    elif 17 <= h <= 19:
        peak_evening += 1
    else:
        off_peak += 1
total = len(dates)
print(f"  Morning peak (8-10AM IST): {peak_morning} ({peak_morning/total*100:.1f}%)")
print(f"  Evening peak (5-8PM IST): {peak_evening} ({peak_evening/total*100:.1f}%)")
print(f"  Off-peak: {off_peak} ({off_peak/total*100:.1f}%)")

# ============ COMPOUND VIOLATION SEVERITY ============
print("\n=== COMPOUND VIOLATION ANALYSIS ===")
violation_counts_per_row = Counter()
severity_indicators = Counter()
for r in rows:
    vtype = r['violation_type']
    try:
        parsed = json.loads(vtype.replace('""','"').strip('"'))
        if isinstance(parsed, list):
            violation_counts_per_row[len(parsed)] += 1
            for v in parsed:
                v = v.strip()
                if v in ['PARKING IN A MAIN ROAD', 'DOUBLE PARKING', 'PARKING NEAR BUSTOP/SCHOOL/HOSPITAL ETC', 'PARKING ON FOOTPATH', 'PARKING NEAR ROAD CROSSING']:
                    severity_indicators[v] += 1
        else:
            violation_counts_per_row[1] += 1
    except:
        violation_counts_per_row[1] += 1

print("Violations per incident:")
for k in sorted(violation_counts_per_row.keys()):
    print(f"  {k} violations: {violation_counts_per_row[k]} incidents ({violation_counts_per_row[k]/len(rows)*100:.1f}%)")

print("\nHigh-severity proximity/context tags:")
for k, v in severity_indicators.most_common():
    print(f"  {k}: {v}")

# ============ TEMPORAL PATTERN BY STATION ============
print("\n=== HOUR DISTRIBUTION BY TOP 5 STATIONS (IST) ===")
station_hour = defaultdict(lambda: Counter())
for r, dt in zip(rows, dates):
    ist = dt + timedelta(hours=5, minutes=30)
    station_hour[r['police_station']][ist.hour] += 1

top5_stations = [s for s, _ in ps.most_common(5)]
for s in top5_stations:
    print(f"\n  {s}:")
    for h in range(24):
        bar = '#' * (station_hour[s].get(h, 0) // 50)
        print(f"    {h:02d}: {station_hour[s].get(h, 0):>5} {bar}")
