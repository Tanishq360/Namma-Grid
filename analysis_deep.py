import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import math

CSV_PATH = r"jan to may police violation_anonymized791b166 (1).csv"

rows = []
with open(CSV_PATH, 'r', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    for row in reader:
        rows.append(row)

# ============ 1. METRO STATION JUNCTION ANALYSIS ============
print("=== METRO STATION PROXIMITY ANALYSIS ===")
metro_junctions = {}
for r in rows:
    jn = r['junction_name']
    if 'metro' in jn.lower() or 'Metro' in jn:
        metro_junctions[jn] = metro_junctions.get(jn, 0) + 1

for k, v in sorted(metro_junctions.items(), key=lambda x: -x[1]):
    print(f"  {k}: {v}")
print(f"Total violations near metro stations: {sum(metro_junctions.values())}")

# ============ 2. ENFORCEMENT RESPONSE TIME ANALYSIS ============
print("\n=== VALIDATION TURNAROUND TIME ===")
turnaround_hours = []
for r in rows:
    if r['validation_timestamp'] and r['validation_timestamp'] not in ['NULL','','null']:
        if r['created_datetime'] and r['created_datetime'] not in ['NULL','','null']:
            try:
                created = datetime.fromisoformat(r['created_datetime'].replace('+00',''))
                validated = datetime.fromisoformat(r['validation_timestamp'].replace('+00','').split('.')[0])
                delta = (validated - created).total_seconds() / 3600
                if 0 <= delta < 10000:  # sanity check
                    turnaround_hours.append(delta)
            except:
                pass

if turnaround_hours:
    turnaround_hours.sort()
    n = len(turnaround_hours)
    print(f"  Samples with turnaround data: {n}")
    print(f"  Median turnaround: {turnaround_hours[n//2]:.1f} hours")
    print(f"  P25: {turnaround_hours[n//4]:.1f} hours")
    print(f"  P75: {turnaround_hours[3*n//4]:.1f} hours")
    print(f"  P90: {turnaround_hours[int(n*0.9)]:.1f} hours")
    print(f"  Mean: {sum(turnaround_hours)/n:.1f} hours")

# ============ 3. SCITA INTEGRATION GAPS ============
print("\n=== SCITA INTEGRATION BY VALIDATION STATUS ===")
scita_by_validation = defaultdict(lambda: Counter())
for r in rows:
    scita_by_validation[r['validation_status']][r['data_sent_to_scita']] += 1
for status, counts in scita_by_validation.items():
    total = sum(counts.values())
    true_pct = counts.get('TRUE', 0) / total * 100 if total > 0 else 0
    print(f"  {status}: TRUE={counts.get('TRUE',0)} ({true_pct:.1f}%), FALSE={counts.get('FALSE',0)}, total={total}")

# ============ 4. WEEKEND vs WEEKDAY BY STATION ============
print("\n=== WEEKEND vs WEEKDAY VIOLATION PATTERNS ===")
wd_station = defaultdict(lambda: {'weekday': 0, 'weekend': 0})
for r in rows:
    try:
        dt = datetime.fromisoformat(r['created_datetime'].replace('+00',''))
        ist = dt + timedelta(hours=5, minutes=30)
        dow = ist.weekday()
        key = 'weekend' if dow >= 5 else 'weekday'
        wd_station[r['police_station']][key] += 1
    except:
        pass

ps_counts = Counter(r['police_station'] for r in rows)
top10 = [s for s, _ in ps_counts.most_common(10)]
print(f"  {'Station':<25} {'Weekday':>10} {'Weekend':>10} {'Weekend %':>10}")
for s in top10:
    wd = wd_station[s]['weekday']
    we = wd_station[s]['weekend']
    total = wd + we
    print(f"  {s:<25} {wd:>10} {we:>10} {we/total*100:>9.1f}%")

# ============ 5. VEHICLE TYPE vs VIOLATION TYPE CROSS-TAB ============
print("\n=== VEHICLE TYPE vs HIGH-SEVERITY VIOLATIONS ===")
severity_tags = ['PARKING IN A MAIN ROAD', 'DOUBLE PARKING', 'PARKING ON FOOTPATH', 
                 'PARKING NEAR BUSTOP/SCHOOL/HOSPITAL ETC', 'PARKING NEAR ROAD CROSSING']
vtype_severity = defaultdict(lambda: Counter())
for r in rows:
    vt = r['vehicle_type']
    try:
        parsed = json.loads(r['violation_type'].replace('""','"').strip('"'))
        if isinstance(parsed, list):
            for v in parsed:
                v = v.strip()
                if v in severity_tags:
                    vtype_severity[vt][v] += 1
    except:
        pass

main_types = ['SCOOTER', 'CAR', 'MOTOR CYCLE', 'PASSENGER AUTO', 'MAXI-CAB', 'LGV', 'GOODS AUTO', 'HGV', 'LORRY/GOODS VEHICLE', 'PRIVATE BUS', 'BUS (BMTC/KSRTC)']
print(f"  {'Vehicle':<20} {'Main Road':>10} {'Double Park':>12} {'Footpath':>10} {'Near Bus/Hosp':>14} {'Near Crossing':>14}")
for vt in main_types:
    mr = vtype_severity[vt].get('PARKING IN A MAIN ROAD', 0)
    dp = vtype_severity[vt].get('DOUBLE PARKING', 0)
    fp = vtype_severity[vt].get('PARKING ON FOOTPATH', 0)
    nb = vtype_severity[vt].get('PARKING NEAR BUSTOP/SCHOOL/HOSPITAL ETC', 0)
    nc = vtype_severity[vt].get('PARKING NEAR ROAD CROSSING', 0)
    print(f"  {vt:<20} {mr:>10} {dp:>12} {fp:>10} {nb:>14} {nc:>14}")

# ============ 6. SPATIAL CLUSTERING - H3-like grid analysis ============
print("\n=== SPATIAL GRID ANALYSIS (0.005 degree ~500m cells) ===")
grid_size = 0.005
grid_counts = Counter()
grid_locations = defaultdict(set)
for r in rows:
    try:
        lat = float(r['latitude'])
        lon = float(r['longitude'])
        cell = (round(lat / grid_size) * grid_size, round(lon / grid_size) * grid_size)
        grid_counts[cell] += 1
        grid_locations[cell].add(r['police_station'])
    except:
        pass

print(f"Total grid cells with violations: {len(grid_counts)}")
print(f"\nTop 30 hotspot cells (~500m squares):")
for (lat, lon), count in grid_counts.most_common(30):
    stations = grid_locations[(lat, lon)]
    # Find a representative location
    rep_loc = ""
    for r in rows:
        try:
            rlat = float(r['latitude'])
            rlon = float(r['longitude'])
            if abs(rlat - lat) < grid_size/2 and abs(rlon - lon) < grid_size/2:
                rep_loc = r['location'][:60]
                break
        except:
            pass
    print(f"  ({lat:.3f}, {lon:.3f}): {count:>5} violations | Stations: {', '.join(list(stations)[:3])} | {rep_loc}")

# ============ 7. REPEAT OFFENDER DEEP DIVE ============
print("\n=== REPEAT OFFENDER PATTERNS ===")
vehicle_data = defaultdict(list)
for r in rows:
    vehicle_data[r['vehicle_number']].append(r)

# Repeat offenders at same location
same_location_repeats = 0
habitual_at_same_spot = 0
for vn, records in vehicle_data.items():
    if len(records) > 1:
        loc_counter = Counter(r['police_station'] for r in records)
        max_same = max(loc_counter.values())
        if max_same > 1:
            same_location_repeats += 1
        if max_same >= 5:
            habitual_at_same_spot += 1

print(f"  Vehicles with >1 violation: {len([v for v in vehicle_data if len(vehicle_data[v]) > 1])}")
print(f"  Vehicles repeating at same station: {same_location_repeats}")
print(f"  Vehicles with 5+ violations at same station: {habitual_at_same_spot}")

# Count by repeat tiers
repeat_tiers = Counter()
for vn, records in vehicle_data.items():
    n = len(records)
    if n == 1:
        repeat_tiers['1 (one-off)'] += 1
    elif n == 2:
        repeat_tiers['2'] += 1
    elif 3 <= n <= 5:
        repeat_tiers['3-5'] += 1
    elif 6 <= n <= 10:
        repeat_tiers['6-10'] += 1
    elif 11 <= n <= 20:
        repeat_tiers['11-20'] += 1
    elif n > 20:
        repeat_tiers['20+'] += 1

print("\n  Repeat violation tiers:")
for tier in ['1 (one-off)', '2', '3-5', '6-10', '11-20', '20+']:
    print(f"    {tier}: {repeat_tiers.get(tier, 0)} vehicles")

# ============ 8. MONTHLY TREND BY TOP JUNCTIONS ============
print("\n=== MONTHLY TREND BY TOP 5 JUNCTIONS ===")
junction_monthly = defaultdict(lambda: Counter())
for r in rows:
    if r['junction_name'] != 'No Junction':
        try:
            dt = datetime.fromisoformat(r['created_datetime'].replace('+00',''))
            ist = dt + timedelta(hours=5, minutes=30)
            junction_monthly[r['junction_name']][ist.strftime('%Y-%m')] += 1
        except:
            pass

jn_counts = Counter(r['junction_name'] for r in rows if r['junction_name'] != 'No Junction')
top5_jn = [j for j, _ in jn_counts.most_common(5)]
months = ['2023-11', '2023-12', '2024-01', '2024-02', '2024-03', '2024-04']
print(f"  {'Junction':<45} " + " ".join(f"{m:>8}" for m in months))
for j in top5_jn:
    vals = " ".join(f"{junction_monthly[j].get(m, 0):>8}" for m in months)
    print(f"  {j:<45} {vals}")

# ============ 9. REJECTION RATE BY VEHICLE TYPE ============
print("\n=== REJECTION RATE BY VEHICLE TYPE ===")
vt_validation = defaultdict(lambda: {'approved': 0, 'rejected': 0, 'total_validated': 0})
for r in rows:
    vt = r['vehicle_type']
    if r['validation_status'] == 'approved':
        vt_validation[vt]['approved'] += 1
        vt_validation[vt]['total_validated'] += 1
    elif r['validation_status'] == 'rejected':
        vt_validation[vt]['rejected'] += 1
        vt_validation[vt]['total_validated'] += 1

main_types_all = ['SCOOTER', 'CAR', 'MOTOR CYCLE', 'PASSENGER AUTO', 'MAXI-CAB', 'LGV', 'GOODS AUTO', 'HGV', 'PRIVATE BUS', 'BUS (BMTC/KSRTC)', 'TANKER', 'TRACTOR']
print(f"  {'Vehicle Type':<25} {'Approved':>10} {'Rejected':>10} {'Reject %':>10}")
for vt in main_types_all:
    d = vt_validation[vt]
    if d['total_validated'] > 0:
        rej_pct = d['rejected'] / d['total_validated'] * 100
        print(f"  {vt:<25} {d['approved']:>10} {d['rejected']:>10} {rej_pct:>9.1f}%")

# ============ 10. COMMERCIAL VEHICLE ANALYSIS ============
print("\n=== COMMERCIAL/HEAVY VEHICLE ANALYSIS ===")
commercial = ['LGV', 'HGV', 'LORRY/GOODS VEHICLE', 'GOODS AUTO', 'TANKER', 'TEMPO', 'MINI LORRY', 'TRACTOR']
bus_types = ['PRIVATE BUS', 'BUS (BMTC/KSRTC)', 'TOURIST BUS', 'SCHOOL VEHICLE', 'FACTORY BUS']

comm_hour_ist = Counter()
bus_hour_ist = Counter()
for r in rows:
    try:
        dt = datetime.fromisoformat(r['created_datetime'].replace('+00',''))
        ist = dt + timedelta(hours=5, minutes=30)
        if r['vehicle_type'] in commercial:
            comm_hour_ist[ist.hour] += 1
        elif r['vehicle_type'] in bus_types:
            bus_hour_ist[ist.hour] += 1
    except:
        pass

print("Commercial vehicles by IST hour:")
for h in range(24):
    bar = '#' * (comm_hour_ist.get(h, 0) // 20)
    print(f"  {h:02d}: {comm_hour_ist.get(h, 0):>5} {bar}")

print("\nBus types by IST hour:")
for h in range(24):
    bar = '#' * (bus_hour_ist.get(h, 0) // 10)
    print(f"  {h:02d}: {bus_hour_ist.get(h, 0):>5} {bar}")
