import csv, os

CLIP_NUMBER = 796 # change this number

rows = []
with open('labels.csv', 'r') as f:
    reader = csv.DictReader(f)
    for row in reader:
        rows.append(row)

row = rows[CLIP_NUMBER - 1]
path = row['clip_path']
print(f'Clip {CLIP_NUMBER}: {path}')
print(f'Label: {row["label"]}  Event: {row["event_type"]}')
os.startfile(os.path.abspath(path))
