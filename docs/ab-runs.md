# Running a fair A/B

An A/B run compares two providers, or two builds of one, on the same questions. These rules keep the result from being noise or a moved goalpost. `citelab compare` prints the tables. The pair driver scripts used so far are throwaway and not in this repo.

## Before the run

- **Pair the arms.** Send every arm the same questions, interleaved by question. Rotate the arm order per question.
- **Bypass the cache.** Send cache bypass on every call.
- **Share one deadline** across all arms.
- **Share one grader.** Use the citelab quality grader for every arm.
- **Repeat one arm.** Run arm A twice (A2). The gap between A and A2 is the noise floor.
- **Write the pass rule in numbers first.** Do not change it after any run.

Example form of a rule:

1. False answers on the unanswerable set are not above the larger of the control arm's two repeats.
2. Correct answers are at least the control's smaller repeat, minus the control spread (with a small floor).

## During the run

- Set abort rules per arm: errors above 5, and swap or pageout limits on a shared host.
- Check them every 20 questions.
- An abort never starts the next phase. The driver exits non-zero and the wrapper stops.

## Reporting

Report in this order:

1. False answers.
2. Correct answers.
3. Latency.

Say which question sets were not run. Report the flips between A and A2: questions whose outcome changed between repeats.
