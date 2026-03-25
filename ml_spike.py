import csv
missing = 0
total = 0
with open('features.csv', 'r') as f:
    for row in csv.DictReader(f):
        total += 1
        if not row.get('spike_count') or row['spike_count'] == '':
            missing += 1
print(f"Total rows: {total}")
print(f"Missing spike_count: {missing}")