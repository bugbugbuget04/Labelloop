"""One-off generator for data/seed.csv: 200 SYNTHETIC support messages.

    python scripts/make_seed_csv.py

Every message is built from a template plus random "slot" values (amounts,
months, features...). The random generator is seeded, so running this twice
gives the same file. The messages are made up; no real customer wrote them.
"""
import csv
import random
from pathlib import Path

PER_LABEL = 40
OUT = Path(__file__).resolve().parent.parent / "data" / "seed.csv"

# Values that fill the {slots} in the templates below.
SLOTS = {
    "amount": ["$9.99", "$19", "$49", "$120", "$300"],
    "plan": ["Basic", "Pro", "Team"],
    "month": ["January", "March", "May", "July", "September", "November"],
    "day": [str(d) for d in range(1, 29)],
    "feature": ["dashboard", "reports", "project board", "calendar",
                "settings page", "team directory", "export tool"],
    "browser": ["Chrome", "Firefox", "Safari", "Edge"],
    "thing": ["CSV import", "a Slack integration", "dark mode", "custom fields",
              "single sign-on", "a mobile widget"],
    "action": ["export reports as PDF", "schedule weekly summaries",
               "reorder columns", "archive old projects", "tag items in bulk"],
    "n": ["3", "5", "10", "15", "30"],
    "city": ["Pune", "Berlin", "Toronto", "Lagos", "Lisbon", "Austin"],
    "weekday": ["Saturday", "Sunday", "Monday"],
}

TEMPLATES = {
    "billing": [
        "I was charged {amount} twice for my {plan} plan this month.",
        "Why was I billed {amount} on {month} {day}? I never approved that.",
        "My invoice for {month} shows {amount} but my plan costs less.",
        "Please refund the {amount} charge from {month}, I cancelled before renewal.",
        "The card on file was declined but I was still charged.",
        "Can you send me a receipt for my {month} payment?",
        "I upgraded to {plan} and got billed the full price instead of a prorated amount.",
        "There is an unexpected {amount} fee on my statement.",
        "My payment of {amount} went through but the invoice still says unpaid.",
        "How do I update the billing address on my invoices?",
    ],
    "bug": [
        "The {feature} crashes every time I click Save.",
        "I get a 500 error when I try to open the {feature}.",
        "The {feature} stopped loading after yesterday's update.",
        "The app freezes for about {n} seconds when I open the {feature}.",
        "Search returns no results even though I know the data exists.",
        "The upload button does nothing on {browser}.",
        "The {feature} shows the wrong numbers until I refresh the page.",
        "Notifications are sent twice for every change in the {feature}.",
        "Pressing the back button on the {feature} logs me out.",
        "Dark mode makes the text in the {feature} unreadable on {browser}.",
    ],
    "feature_request": [
        "It would be great if the {feature} supported {thing}.",
        "Please add a way to {action}.",
        "Can you add {thing} to the {feature}?",
        "I'd love to be able to {action} without leaving the app.",
        "Is there a plan to support {thing}? Our team needs it.",
        "A bulk option to {action} would save us hours every week.",
        "Please consider adding keyboard shortcuts to the {feature}.",
        "We would happily pay extra for {thing}.",
        "Could the {feature} have an option to {action}?",
        "Suggestion: let users {action} directly from the dashboard.",
    ],
    "account": [
        "I can't log in on {browser}, it says my password is wrong but I just reset it.",
        "How do I change the email address on my {plan} account?",
        "Please delete my account and all my data.",
        "I never received the verification email. I've waited {n} minutes.",
        "How do I invite {n} teammates to my {plan} workspace?",
        "My account was locked after {n} failed login attempts.",
        "How can I turn on two-factor authentication for my {plan} account?",
        "I need to transfer ownership of my workspace to a colleague.",
        "I signed up with Google but now I want to log in with a password instead.",
        "Why can't I log in from {city} while travelling?",
        "I changed my phone number, how do I update it on my {plan} account?",
    ],
    "other": [
        "Do you have an office in {city}?",
        "Are you hiring engineers at the moment?",
        "I'm writing an article about your company. Who should I contact?",
        "Thanks, the last reply fixed everything!",
        "What are your support hours on {weekday}?",
        "Can I get your logo to use in a blog post about {thing}?",
        "Is your service available in {city}?",
        "Do you have a partner program for agencies in {city}?",
        "I'd like to talk to sales about rolling this out to {n} teams.",
        "Just wanted to say great work on the recent redesign.",
        "Will you be at the conference in {city} next {weekday}?",
    ],
}


def make_texts(label: str, rng: random.Random, seen: set[str]) -> list[str]:
    """Return PER_LABEL unique texts for one label, cycling through its templates."""
    templates = TEMPLATES[label]
    texts: list[str] = []
    attempts = 0
    while len(texts) < PER_LABEL:
        attempts += 1
        if attempts > 5000:  # fail loudly instead of looping forever
            raise RuntimeError(f"not enough distinct texts for {label!r}")
        template = templates[attempts % len(templates)]
        text = template.format(**{k: rng.choice(v) for k, v in SLOTS.items()})
        if text not in seen:  # `seen` is shared, so no text appears under two labels
            seen.add(text)
            texts.append(text)
    return texts


def main() -> None:
    rng = random.Random(42)
    seen: set[str] = set()
    rows = [(text, label)
            for label in TEMPLATES
            for text in make_texts(label, rng, seen)]
    rng.shuffle(rows)  # mix the labels, like a real queue

    OUT.parent.mkdir(exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["text", "true_label"])
        writer.writerows(rows)
    print(f"wrote {len(rows)} rows to {OUT}")


if __name__ == "__main__":
    main()
