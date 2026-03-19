import cv2
import os
import numpy as np


class ScoreboardOCR:

    def __init__(self):
        self.template_path = "src/templates"
        self.templates = {}

        for filename in os.listdir(self.template_path):
            if filename.endswith(".png"):
                digit = filename.replace(".png", "")
                path = os.path.join(self.template_path, filename)

                img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
                if img is None:
                    continue

                img = self._prep(img)
                self.templates[digit] = img

        if not self.templates:
            raise ValueError("No templates loaded from src/templates")

    # -----------------------------
    # Standard preprocessing
    # -----------------------------
    def _prep(self, img):

        img = cv2.resize(img, (40, 70), interpolation=cv2.INTER_AREA)

        # binarize
        _, img = cv2.threshold(img, 140, 255, cv2.THRESH_BINARY)

        # ensure digits are white, background black
        white_ratio = np.mean(img) / 255
        if white_ratio > 0.5:
            img = cv2.bitwise_not(img)

        return img

    # -----------------------------
    # Template matching
    # -----------------------------
    def match_digit(self, digit_img):

        best_score = -1
        best_digit = None

        for digit, template in self.templates.items():

            res = cv2.matchTemplate(
                digit_img,
                template,
                cv2.TM_CCOEFF_NORMED
            )

            score = res[0][0]

            if score > best_score:
                best_score = score
                best_digit = digit

        if best_score < 0.45:
            return None, best_score

        return best_digit, best_score

    # -----------------------------
    # Score extraction
    # -----------------------------
    def extract_score(self, frame):

        # calibrated ROI from your grid
        score_roi = frame[38:112, 165:203]

        gray = cv2.cvtColor(score_roi, cv2.COLOR_BGR2GRAY)

        # split vertically
        top_raw = gray[0:36, :]
        bottom_raw = gray[36:74, :]

        top_digit = self._prep(top_raw)
        bottom_digit = self._prep(bottom_raw)

        top_value, top_conf = self.match_digit(top_digit)
        bottom_value, bottom_conf = self.match_digit(bottom_digit)

        if top_value is None or bottom_value is None:
            return None, 0.0

        score = f"{top_value}-{bottom_value}"
        confidence = (top_conf + bottom_conf) / 2

        return score, confidence
    
def get_goal_timestamps(self, loader, fps, total_frames):
    """
    Scan full video using VideoLoader, return list of confirmed goal events.
    Each event: {timestamp, score_before, score_after, confidence, event, source*
    """
    prev_score = None
    goal_events = []

    for frame_id, frame in loader.frame_generator(step=25):
        time_sec = frame_id / fps
        score, conf = self.extract_score(frame)

        if score is None or conf < 0.85:
            continue

        if prev_score is None:
            prev_score = score
            continue

        if score != prev_score:
            prev_a, prev_b = map(int, prev_score.split("-"))
            curr_a, curr_b = map(int, score.split("-"))

            # Valid goal: total increases by exactly 1
            if (curr_a + curr_b) - (prev_a + prev_b) == 1:

                # Stability check: confirm score holds for 3 of next 5 seconds
                stable = 0
                for k in range(1, 6):
                    loader.cap.set(
                        cv2.CAP_PROP_POS_FRAMES,
                        frame_id + int(k * fps)
                    )
                    ret, nf = loader.cap.read()
                    if not ret: continue
                    ns, nc = self.extract_score(nf)
                    if ns == score and nc > 0.85:
                        stable += 1

                if stable >= 3:
                    goal_events.append({
                        "timestamp":    time_sec,
                        "score_before": prev_score,
                        "score_after":  score,
                        "confidence":   1.0,
                        "event":        "goal",
                        "source":       "ocr",
                        "center":       time_sec,
                        "priority":     100,   # always highest
                        "goal":         True
                    })

            prev_score = score

    # Reset video pointer after scanning
    loader.reset()
    return goal_events