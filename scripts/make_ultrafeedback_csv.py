"""One-off generator for data/ultrafeedback_demo.csv: 300 REAL prompt + answer pairs.

    python scripts/make_ultrafeedback_csv.py

Source: openbmb/UltraFeedback on Hugging Face (MIT license, arXiv 2310.01377).
Each row is one prompt plus ONE of its four AI answers. true_label comes from
the dataset's own helpfulness rating (given by GPT-4, not by a human):
    4-5 -> helpful, 3 -> partly_helpful, 1-2 -> unhelpful
We keep 100 of each label and skip very long texts, so a reviewer can read them.
The random generator is seeded, so running this twice gives the same file.
"""
import csv
import json
import random
import time
import urllib.request
from pathlib import Path

PER_LABEL = 100
MAX_PROMPT_CHARS = 600
MAX_ANSWER_CHARS = 1500
PAGES_TO_TRY = 60  # each page is 100 dataset rows
TOTAL_ROWS = 63_900  # the dataset has about 64k rows; offsets stay below this
OUT = Path(__file__).resolve().parent.parent / "data" / "ultrafeedback_demo.csv"
ROWS_URL = (
    "https://datasets-server.huggingface.co/rows?dataset=openbmb/UltraFeedback"
    "&config=default&split=train&offset={offset}&length=100"
)


def label_for(rating: str) -> str | None:
    """Map UltraFeedback's 1-5 helpfulness rating to one of our labels."""
    if not rating.isdigit():  # some answers are rated "N/A"
        return None
    score = int(rating)
    if score >= 4:
        return "helpful"
    if score == 3:
        return "partly_helpful"
    return "unhelpful"


def fetch_page(offset: int) -> list[dict]:
    """Get 100 dataset rows from Hugging Face's free rows API."""
    with urllib.request.urlopen(ROWS_URL.format(offset=offset), timeout=60) as resp:
        return [r["row"] for r in json.load(resp)["rows"]]


def main() -> None:
    rng = random.Random(42)
    picked: dict[str, list[str]] = {"helpful": [], "partly_helpful": [], "unhelpful": []}
    offsets = rng.sample(range(0, TOTAL_ROWS - 100, 100), PAGES_TO_TRY)
    for offset in offsets:
        if all(len(texts) >= PER_LABEL for texts in picked.values()):
            break
        for row in fetch_page(offset):
            prompt = (row.get("instruction") or "").strip()
            completions = row.get("completions") or []
            if not prompt or len(prompt) > MAX_PROMPT_CHARS or not completions:
                continue
            answer = rng.choice(completions)
            answer_text = (answer.get("response") or "").strip()
            if not answer_text or len(answer_text) > MAX_ANSWER_CHARS:
                continue
            rating = answer["annotations"]["helpfulness"]["Rating"]
            label = label_for(rating)
            if label is None or len(picked[label]) >= PER_LABEL:
                continue
            picked[label].append(f"PROMPT: {prompt}\n\nANSWER: {answer_text}")
        time.sleep(1)  # be polite to the free API
    rows = [(text, label) for label, texts in picked.items() for text in texts]
    rng.shuffle(rows)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["text", "true_label"])
        writer.writerows(rows)
    counts = {label: len(texts) for label, texts in picked.items()}
    print(f"wrote {len(rows)} rows to {OUT} {counts}")


if __name__ == "__main__":
    main()
