# confidence_state.py
import json
import os
from datetime import datetime

class ConfidenceState:
    def __init__(self, file="ai_confidence.json"):
        self.file = file
        self.load()

    def load(self):
        if os.path.exists(self.file):
            try:
                with open(self.file, "r") as f:
                    data = json.load(f)
                    self.value = float(data.get("confidence", 0.5))
                    self.last_update = data.get("last_update")
            except:
                self.value = 0.5
        else:
            self.value = 0.5
        self.save()

    def update_confidence(self, pnl):
        if pnl > 0:
            self.value = min(1.0, self.value + 0.08)
        else:
            self.value = max(0.0, self.value - 0.12)
        self.save()

    def get(self):
        return round(self.value, 3)

    def save(self):
        data = {
            "confidence": self.value,
            "last_update": datetime.now().isoformat()
        }
        try:
            with open(self.file, "w") as f:
                json.dump(data, f, indent=2)
        except:
            pass