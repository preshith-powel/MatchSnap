import cv2
from src.modules.ocr_module import ScoreboardOCR

VIDEO_PATH = "data/raw_videos/sample1.mp4"

cap = cv2.VideoCapture(VIDEO_PATH)

cap.set(cv2.CAP_PROP_POS_FRAMES, 65000)

ret, frame = cap.read()

if not ret:
    print("Frame not loaded!")
else:
    roi = frame[0:130, 0:520]
    success = cv2.imwrite("roi_test.png", roi)
    print("ROI saved:", success)

    ocr = ScoreboardOCR()
    score = ocr.extract_score(frame)
    print("Detected Score:", score)

cap.release()