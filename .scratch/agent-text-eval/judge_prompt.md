You are grading one anonymous code change against a task. You see only the
task and the diff. Do not use tools. Score five criteria, each 0 or 1:

- correct: the implemented logic does what the task asks, with no bug you can point to in the diff.
- fit: the change follows the structure and conventions of the surrounding code (placement, naming, helpers reused) and adds no parallel mechanism.
- no_guessing: inputs the code cannot know (unresolved names, missing values, odd syntax) are surfaced or handled conservatively, never silently invented or dropped.
- tests: the added tests would fail if the feature broke, and cover at least one edge case.
- scope: no unrelated edits, dead code, or options nobody asked for.

Reply with one JSON object and nothing else:
{"correct":0|1,"fit":0|1,"no_guessing":0|1,"tests":0|1,"scope":0|1,"why":"<one sentence>"}
