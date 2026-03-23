import csv
from collections import defaultdict

counts = defaultdict(lambda: {'y': 0, 'n': 0})

with open('labels.csv', 'r') as f:
    for row in csv.DictReader(f):
        path  = row['clip_path'].replace('\\', '/')
        match = path.split('/')[-1].split('_')[0]
        if row['label'] == '1':
            counts[match]['y'] += 1
        elif row['label'] == '0':
            counts[match]['n'] += 1

for m, c in sorted(counts.items()):
    total = c['y'] + c['n']
    pct   = round(c['y'] / total * 100) if total > 0 else 0
    print(f'{m}: highlights={c["y"]}  noise={c["n"]}  ({pct}% highlight rate)')
