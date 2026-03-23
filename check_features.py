import csv
import numpy as np

features = ['motion_mean','motion_max','motion_std','spike_count',
            'rms','mel_score','audio_rise','motion_peak_ratio',
            'high_motion_frac','audio_variance']

highlights = {f: [] for f in features}
noise      = {f: [] for f in features}

with open('features.csv', 'r') as f:
    for row in csv.DictReader(f):
        d = highlights if row['label'] == '1' else noise
        for feat in features:
            try:
                d[feat].append(float(row[feat]))
            except:
                pass

print(f"{'Feature':<22} {'Highlight':>10} {'Noise':>10} {'Diff%':>8} {'Quality':>8}")
print('-' * 62)
for feat in features:
    h = np.mean(highlights[feat])
    n = np.mean(noise[feat])
    diff_pct = abs(h - n) / (n + 1e-6) * 100
    quality = 'GOOD' if diff_pct > 30 else ('OK' if diff_pct > 15 else 'POOR')
    print(f"{feat:<22} {h:>10.4f} {n:>10.4f} {diff_pct:>7.0f}%  {quality}")