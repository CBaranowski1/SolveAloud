# Using the tutor

Open **More → My study plan**. Pick a 10-, 20- or 30-minute session. SolveAloud assigns 40% to reading or listening, 30% to flashcards and 30% to a quiz. These times are suggestions. It recommends a page you marked difficult, then a page with a due card, then the current page.

![The study plan with time, explanation level, practice and review steps](study-plan.png)

## Customize explanations

Choose Foundations, College, Advanced or **Adapt to ratings**. With adaptation enabled, the last rated reply marked **Still stuck** selects Foundations. Three consecutive positive ratings on the most recent rated replies select Advanced. Otherwise SolveAloud uses College. You can select worked examples, plain language or proof and reasoning separately. Preferences apply to that reading. Resetting a plan clears its settings and ratings but keeps cards and chat.

The plan adjusts how Qwen teaches. Problem difficulty determines how much space it can use. A beginner can still ask for a detailed proof.

## How math questions work

For a calculation with two integers, the reader handles addition, subtraction, multiplication and division on the headset. It gives an exact answer and a check, even when disconnected. Each integer can have up to 18 digits. Division gives a reduced fraction when needed. Other questions, including decimals, expressions with several operations, and requests for an explanation, take the usual tutoring path. The calculator never evaluates a scanned page or a table cell automatically. Like other turns, its answer may appear in the recent conversation sent to your PC on a later question.

When using Qwen on the PC, the following steps happen before it answers.

1. Ask a question, select text, or use **Explain**. The PC examines the current question and selected passage, then uses the relevant page for context. A follow-up can also use recent discussion. The matcher recognizes mathematical vocabulary, common symbols and some LaTeX. A specific question takes precedence over an unrelated page.
2. The PC selects up to three entries from the [local formula bank](../math_reference.py). Each contains a formula or method and the conditions for using it. Only fixed reference text enters the system instructions. Open the topic above an answer to inspect what SolveAloud supplied. Notes are general references. Citations such as [p. 2] refer to the reading.
3. SolveAloud sets an upper bound for each reply. The model can stop early. Tokens are pieces of text, including mathematical symbols and any model reasoning tokens. A larger allowance does not guarantee a correct answer.
4. For recognized math questions and **Check my work**, SolveAloud holds the draft on the PC while it checks the result. See [Answer checks](VERIFICATION.md) for the meaning of each label. If a calculation fits the local tools, you can prefix it with “Answer only:” to skip model generation. The on-device two-integer calculator still works offline.

| Example request | Typical allowance |
| --- | ---: |
| Calculate 7 + 3 | On-device calculator |
| Calculate 7 + 3 × 5 | 768 tokens |
| Solve a quadratic equation | 2,048 tokens |
| Find a directional derivative | 4,096 tokens |
| Prove the product rule | 6,144 tokens |
| Prove uniform convergence using a supremum bound | 8,192 tokens |

The PC runs with a 16,384-token context window. It reserves space for formatting and the reply. Short prompts take a fast path. Long prompts use the local model tokenizer when available, with a conservative byte-based fallback. When space is tight, SolveAloud shortens excerpts and protects the student request. A reply that reaches its limit with visible work remains in the chat. Choose **Continue answer** to return to the original page and send the question and last visible steps. The model may repeat or revise its work. An empty response still shows an error.

The matcher uses rules. It can miss OCR errors, unusual notation, an unfamiliar topic or a change in subject. Correct the transcription and name the intended method when necessary. Try “Use the divergence theorem, close the surface with a disk, and check its orientation.” For a brief calculation, try “Just the answer.”

## Cards, quizzes and data

![A flashcard created from the Bayes lesson, with source and audio controls](flashcards.png)

Open **More → Flashcards** or say “Flashcards.” SolveAloud creates fill-in-the-blank cards from exact fragments of the reading. Check every card against its source, especially after a scan. Add or edit your own cards and use **Listen** to practice. Up to 500 cards are stored per reading. **Again** brings a card back in five minutes. **Hard** schedules a shorter review. **Got it** advances through 1, 3, 7, 14, 30 and 60 days. Undo is available during the session. These intervals organize practice and do not measure mastery.

**Quiz me** works offline with a hidden answer. With the PC connected, the tutor asks a question and waits for your response. **More → Check my work** uses the solution you type in the question box or the last answer. Compare its reasoning against your source.

Import CSV or TSV through **Add reading → Open file**. The first row supplies column names. Headers repeat on every page. Numeric strings, quoted cells and blanks stay visible. Formula cells remain text. Each record must match the header width. Split tables wider than 256 columns, rows longer than 16,000 characters including headers, or readings longer than two million characters or 4,000 pages. For a long table the tutor may only see a sample. Use a spreadsheet or a separately verified calculation for complete totals. A [local speed check](VERIFICATION.md#a-check-for-imported-tables) can independently calculate distance divided by time for a named row with explicit units.
