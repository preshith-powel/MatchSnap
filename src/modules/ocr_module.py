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