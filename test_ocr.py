import cv2
from src.modules.ocr_module import ScoreboardOCR

VIDEO_PATH = "data/raw_videos/sample1.mp4"

cap = cv2.VideoCapture(VIDEO_PATH)
cap.set(cv2.CAP_PROP_POS_FRAMES, 150000)

ret, frame = cap.read()

if not ret:
    print("Frame not read")
    exit()

# Save full frame
cv2.imwrite("debug_full_frame.png", frame)

# Combined ROI (your calibrated region)
score_roi = frame[38:112, 165:203]
cv2.imwrite("debug_score_roi.png", score_roi)

# Split ROI vertically
gray = cv2.cvtColor(score_roi, cv2.COLOR_BGR2GRAY)
h = gray.shape[0]

top_digit_raw = gray[0:h//2, :]
bottom_digit_raw = gray[h//2:h, :]

cv2.imwrite("debug_top_digit_raw.png", top_digit_raw)
cv2.imwrite("debug_bottom_digit_raw.png", bottom_digit_raw)

print("Saved:")
print(" - debug_full_frame.png")
print(" - debug_score_roi.png")
print(" - debug_top_digit_raw.png")
print(" - debug_bottom_digit_raw.png")

# Now test OCR
ocr = ScoreboardOCR()
score, conf = ocr.extract_score(frame)

print("Detected Score:", score)
print("Confidence:", round(conf, 3))

cap.release()