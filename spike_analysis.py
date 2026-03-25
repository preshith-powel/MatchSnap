import csv
import numpy as np

SPIKE_THRESHOLD = 133
passed_h, failed_h = 0, 0
passed_n, failed_n = 0, 0
h_spikes, n_spikes = [], []

with open('features.csv', 'r') as f:
    for row in csv.DictReader(f):
        spike = float(row['spike_count'])
        if row['label'] == '1':
            h_spikes.append(spike)
            if spike >= SPIKE_THRESHOLD: passed_h += 1
            else: failed_h += 1
        elif row['label'] == '0':
            n_spikes.append(spike)
            if spike >= SPIKE_THRESHOLD: passed_n += 1
            else: failed_n += 1

total_h = passed_h + failed_h
total_n = passed_n + failed_n
print(f"Highlight spikes: mean={np.mean(h_spikes):.0f} median={np.median(h_spikes):.0f}")
print(f"Noise spikes:     mean={np.mean(n_spikes):.0f} median={np.median(n_spikes):.0f}")
print(f"\nAt threshold {SPIKE_THRESHOLD}:")
print(f"  Highlights passing: {passed_h}/{total_h} ({100*passed_h//total_h}%)")
print(f"  Noise passing:      {passed_n}/{total_n} ({100*passed_n//total_n}%)")
print(f"  Precision: {100*passed_h//(passed_h+passed_n)}%")