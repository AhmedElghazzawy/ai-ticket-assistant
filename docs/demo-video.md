# Demo video script (2–3 minutes)

A short screen recording for the README and job applications: what the system does, shown on the live
site, in the order a reviewer cares about. Record on a Mac with QuickTime (File → New Screen
Recording, free) or `Cmd + Shift + 5`; speak over it in English, or add captions.

**Before recording**
- Open https://bseu-helpdesk.onrender.com a few minutes before and wait until the page appears (free
  hosting sleeps; the first visit took 24 s on 2026-12-22).
- Rehearse scenes 2 and 3 once. The live answer comes from an AI model, so check that the first ticket
  is answered and the second is forwarded before you record. If a model is busy, wait a few minutes.
- Do not record on a day when an eval runs: both use the same free daily quota.
- The scene 2 question is a shorter version of dev ticket tr-045, so its answer is not in the saved
  results: try it first. The backup is the example on the start page, a saved real answer.
- Use only the tickets below: they come from the dev set and contain no personal data. Never type a
  real student number, name or e-mail.
- Browser at 100% zoom, one tab, notifications off.

| # | Time | Screen | Say (short) |
|---|---|---|---|
| 1 | 0:00–0:15 | Start page | "A helpdesk assistant for BŞEÜ students. It labels a ticket, finds the answer in official university documents, and decides in plain code whether to answer or forward it." |
| 2 | 0:15–0:50 | Type `Bütünleme sınavına ayrıca başvuru yapmam gerekiyor mu?` and send | "A clear question with an official answer: it is answered at once. Every quoted rule is checked word for word against the document, and the source card links the real regulation." Point at the source card. |
| 3 | 0:50–1:25 | New ticket: `Harç ücreti kartımdan iki kez çekildi, fazla ödenen tutarın iadesini istiyorum.` | "Money taken twice needs a person, so it is forwarded to the right office, with its phone and e-mail. The student still gets the part the documents answer right away: first help." Open the decision trace: "These are the checks the code ran; the AI never makes the final call." |
| 4 | 1:25–2:05 | `/staff` → **Demo olarak dene** → open a ticket | "Staff see their office's queue with the AI draft, edit it and send it, or reassign it. Demo mode uses sample tickets only, isolated from real ones." |
| 5 | 2:05–2:35 | README "Results" section, or the Insights page | "Measured, not guessed: every score has its sample size and a 95% interval. On a locked set of realistic tickets, no ticket that needed a human was missed." |
| 6 | 2:35–2:50 | GitHub repository page | "FastAPI, Postgres with pgvector, React, Gemini's free tier; typed, tested, CI on every change. Code and decisions are on GitHub." |

**After recording**
- Trim the start and the end; keep it under 3 minutes.
- Upload it unlisted on YouTube (free), then link it at the top of the README and in the GitHub
  release notes for v1.0.
