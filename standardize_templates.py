import cv2
import os
import numpy as np

INPUT_DIR = "src/templates_raw"      # put your original digit images here
OUTPUT_DIR = "src/templates"         # final standardized templates
FINAL_W = 40
FINAL_H = 70

os.makedirs(OUTPUT_DIR, exist_ok=True)

for filename in os.listdir(INPUT_DIR):

    if not filename.endswith(".png"):
        continue

    path = os.path.join(INPUT_DIR, filename)
    img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)

    if img is None:
        continue

    # 1️⃣ Threshold to isolate digit
    _, thresh = cv2.threshold(img, 150, 255, cv2.THRESH_BINARY)

    # 2️⃣ Find bounding box of white pixels
    coords = cv2.findNonZero(thresh)
    x, y, w, h = cv2.boundingRect(coords)

    digit = thresh[y:y+h, x:x+w]

    # 3️⃣ Resize preserving aspect ratio
    scale = min(FINAL_W / w, FINAL_H / h)
    new_w = int(w * scale)
    new_h = int(h * scale)

    resized = cv2.resize(digit, (new_w, new_h), interpolation=cv2.INTER_AREA)

    # 4️⃣ Create black canvas
    canvas = np.zeros((FINAL_H, FINAL_W), dtype=np.uint8)

    # 5️⃣ Center digit on canvas
    x_offset = (FINAL_W - new_w) // 2
    y_offset = (FINAL_H - new_h) // 2

    canvas[y_offset:y_offset+new_h, x_offset:x_offset+new_w] = resized

    # 6️⃣ Save standardized template
    cv2.imwrite(os.path.join(OUTPUT_DIR, filename), canvas)

print("Templates standardized successfully.")