# moAI QA crew

Automated reviewers run on every push and pull request. Each role checks a separate failure surface and browser traces/screenshots are attached when a test fails.

1. **Flow tester** — verifies app boot, archive navigation, settings navigation, and return-to-chat flows.
2. **Mobile tester** — checks iPhone-sized layout, full-screen archive/settings, and keyboard/composer overlap.
3. **Visual-system tester** — checks brand visibility, compact logo sizing, and consistent full-screen surface geometry.
4. **Regression tester** — checks navigation state is reversible and core controls remain reachable.

These are deterministic browser QA checks, not autonomous LLM agents. A true AI visual reviewer needs a configured model endpoint and credentials; the pipeline must never invent that access or silently spend API credits.
