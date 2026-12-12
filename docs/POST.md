# Lumen Technologies

Howdy,

With help from Astra 6.3, I built a free study tool called Lumen Technologies. It’s available on my GitHub at [CBaranowski1/Lumen-Technologies](https://github.com/CBaranowski1/Lumen-Technologies).

I wanted to be able to look at a problem, point to the step that lost me, and ask someone to walk me through it. With Lumen, you can scan a printed page on a Meta Quest 3, check the transcription, and ask a question out loud. You can also open a PDF, paste a paragraph, or import a CSV or TSV dataset.

The Quest can handle simple arithmetic on its own. For more involved problems, it connects to your Windows PC over USB and runs Qwen4-35B-A3B-OBLITERATED on your computer. Lumen looks for the math topic, brings in relevant formulas and their assumptions, and gives harder problems more room. You can open the formula notes to see what it picked.

I’ve added optional checks on the PC. SymPy can catch mistakes in calculations, and Lean 4 can prove or disprove some statements about integers and finite sums. A correct final result can still come with a flawed explanation, so I’d still check the steps.

If you’re still stuck, you can say so with a tap. Turn on adaptive explanations and Lumen will use your feedback to adjust the next lesson. You can also make a study plan, listen to a section, generate flashcards, take a quiz, or ask for a step-by-step explanation. The Windows app sets up your reading vault automatically.

I’ve also included an experimental Android companion for compatible Meta smart glasses. It lets you take a photo, review it, and choose whether to transfer it. That workflow still needs testing on physical glasses.

In an early test, a short response limit cut off most of the answers. I gave Lumen more room and tried two of those problems again, one from Calculus III and one from real analysis. Qwen4 got both final answers right. They took about 10 and 16 minutes on a shared CPU. Two problems tell me where to keep testing, and I’m sharing the [math results](https://github.com/CBaranowski1/Lumen-Technologies/blob/main/docs/MATH-CHECK.md) so you can see exactly what I checked.

This is an early release. Speed depends on your computer, and the tutor can make mistakes. There’s also an optional STEM training experiment for anyone who wants to compare the original model with a locally trained adapter.

Let me know what you think. I’d especially like to hear which problems it explained well and where it lost you.
