import csv
import numpy as np

h_rms, n_rms = [], []
h_spike, n_spike = [], []

with open('features.csv', 'r') as f:
    for row in csv.DictReader(f):
        if row['label'] == '1':
            h_rms.append(float(row['rms']))
            h_spike.append(float(row['spike_count']))
        elif row['label'] == '0':
            n_rms.append(float(row['rms']))
            n_spike.append(float(row['spike_count']))

print(f"Highlight RMS:    mean={np.mean(h_rms):.4f}  min={np.min(h_rms):.4f}")
print(f"Noise RMS:        mean={np.mean(n_rms):.4f}  min={np.min(n_rms):.4f}")
print(f"Highlight spikes: mean={np.mean(h_spike):.0f}")
print(f"Noise spikes:     mean={np.mean(n_spike):.0f}")
print(f"\nSuggested RMS threshold:    {np.mean(h_rms) * 0.7:.4f}")
print(f"Suggested spike threshold:  {int(np.mean(h_spike) * 0.7)}")