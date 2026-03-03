import cv2
import easyocr


class ScoreboardOCR:

    def __init__(self):
        print("Initializing EasyOCR...")
        self.reader = easyocr.Reader(['en'], gpu=False)
        print("OCR ready.")

    def extract_score(self, frame):
        """
        Extract score from top-left scoreboard.
        Broadcast format example:
        POR  1   1  ESP  25:17
        (Score digits appear as two separate single digits)
        """

        # ---- 1. Tight ROI around blue score box only ----
        # Adjusted based on your 1280x720 frame
        roi = frame[20:100, 200:400]

        # ---- 2. Convert to grayscale ----
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)

        # ---- 3. Slight upscale to improve digit clarity ----
        gray = cv2.resize(
            gray,
            None,
            fx=1.5,
            fy=1.5,
            interpolation=cv2.INTER_LINEAR
        )

        # ---- 4. Run OCR ----
        results = self.reader.readtext(gray)

        print("OCR Raw Results:")
        for (_, text, _) in results:
            print("Detected:", text)

        # ---- 5. Extract only single-digit numbers (ignore clock) ----
        digits = []

        for (_, text, _) in results:
            if text.isdigit() and len(text) == 1:
                digits.append(text)

        # Expect at least two digits for score
        if len(digits) >= 2:
            return f"{digits[0]}-{digits[1]}"

        return None