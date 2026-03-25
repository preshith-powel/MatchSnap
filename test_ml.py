import csv

SPIKE_THRESHOLD = 133
passed_h, failed_h = 0, 0
passed_n, failed_n = 0, 0

with open('features.csv', 'r') as f:
    for row in csv.DictReader(f):
        spike = float(row['spike_count'])
        if row['label'] == '1':
            if spike >= SPIKE_THRESHOLD: passed_h += 1
            else: failed_h += 1
        elif row['label'] == '0':
            if spike >= SPIKE_THRESHOLD: passed_n += 1
            else: failed_n += 1

total_h = passed_h + failed_h
total_n = passed_n + failed_n
print(f"Highlights passing threshold: {passed_h}/{total_h} ({100*passed_h//total_h}%)")
print(f"Noise passing threshold:      {passed_n}/{total_n} ({100*passed_n//total_n}%)")
print(f"\nPrecision if we use this filter:")
print(f"  Of clips that pass: {100*passed_h//(passed_h+passed_n)}% are real highlights")