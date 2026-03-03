import cv2
import os
import numpy as np


class ScoreboardOCR:

    def __init__(self):
        print("Initializing Template OCR...")

        self.template_path = "src/templates"
        self.templates = {}

        for filename in os.listdir(self.template_path):
            if filename.endswith(".png"):
                digit = filename.replace(".png", "")
                path = os.path.join(self.template_path, filename)

                img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)

                if img is not None:
                    self.templates[digit] = img

        print(f"Loaded {len(self.templates)} digit templates.")

    def extract_score(self, frame):

        # ---- 1. Locked ROI ----
        roi = frame[40:65, 180:250]
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)

        # ---- 2. Manual split (calibrated) ----
        left_digit  = gray[:, 0:32]
        right_digit = gray[:, 38:70]

        # ---- 3. Resize to template size (40x70) ----
        left_digit  = cv2.resize(left_digit,  (40, 70), interpolation=cv2.INTER_AREA)
        right_digit = cv2.resize(right_digit, (40, 70), interpolation=cv2.INTER_AREA)

        # ---- 4. Template Matching ----
        def match_digit(digit_img):

            best_score = -1
            best_digit = None

            for digit, template in self.templates.items():

                result = cv2.matchTemplate(
                    digit_img,
                    template,
                    cv2.TM_CCOEFF_NORMED
                )

                score = result[0][0]

                if score > best_score:
                    best_score = score
                    best_digit = digit

            # Reject extremely weak matches
            if best_score < 0.3:
                return None, best_score

            return best_digit, best_score

        left_value, left_conf   = match_digit(left_digit)
        right_value, right_conf = match_digit(right_digit)

        print("Left:", left_value, "Confidence:", round(left_conf, 3))
        print("Right:", right_value, "Confidence:", round(right_conf, 3))

        if left_value is None or right_value is None:
            return None

        return f"{left_value}-{right_value}"