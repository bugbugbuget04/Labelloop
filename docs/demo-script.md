LabelLoop 2-minute demo script

Before you record -
Open https://labelloop-xi.vercel.app about a minute early, so the free API is awake.
Log in once as admin@example.com to check your password works, then log out.
Record the browser window only, at 1080p. Loom, OBS or the Windows Game Bar (Win + Alt + R) all work.
Target 1:50 to 2:00. It's fine to read the lines below.

0:00 to 0:15 - What it is
Show: the login screen.
Say: "This is LabelLoop. AI labels your data first, a human checks every label, and the system tracks how often the AI was right. It's a FastAPI and PostgreSQL app, live on Render and Vercel."

0:15 to 0:30 - Log in as admin
Do: log in as admin@example.com. Pick the demo-support project.
Say: "Real login: passwords are hashed, the session cookie is HttpOnly and Secure, and five wrong passwords lock the account. Each user only sees the projects they belong to."

0:30 to 0:50 - Upload and AI pre-label
Do: open the Upload tab. Press the pre-label button (it labels 100 items).
Say: "An admin uploads a CSV of texts, and duplicates are skipped. Then the AI suggests a label for each one, with a confidence. Here it's a free keyword labeler. One setting switches it to Claude. A bad AI answer is retried once, then sent to a human with no suggestion."

0:50 to 1:20 - Review
Do: open the Review tab. Press A to approve two items, C to correct one to a different label, and R to reject one.
Say: "Reviewers get one item at a time. A approves, C corrects, R rejects. Two reviewers can never get the same item: the queue uses FOR UPDATE SKIP LOCKED, and a test fires 25 reviewers at 20 items at once and checks 20 different items come out."

1:20 to 1:40 - Dashboard
Do: open the Dashboard tab. Point at the agreement percentage and the confusion table.
Say: "The dashboard shows how often the AI agreed with the reviewer, and which labels it mixes up. That's the number a team uses to decide when the AI is good enough to trust more."

1:40 to 2:00 - Engineering proof and close
Do: switch to the GitHub README.
Say: "The correctness rules live in the database. Every change writes an audit row in the same transaction. An index made the queue query four to six times faster on fifty thousand items, and I measured it. Seventy-two tests cover it. The code and the live link are in the description. Thanks for watching."

After you record -
Upload it (YouTube unlisted or Loom) and send me the link. I'll put it in the README.
