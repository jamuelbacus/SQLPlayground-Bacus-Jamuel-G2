# AGENTS.md

Version 1.2. Last reviewed 2026-12-04.

Read this file, then sections 12 to 14, before making any change. If this file conflicts with the project's own documentation, follow the project documentation and report the conflict.

Keywords: MUST and MUST NOT are mandatory. SHOULD is the default; deviate only with a reason stated in the report.

## 1. Priorities

Apply these in order when rules conflict:

1. Follow the task and the linked issue.
2. Do not cause data loss, security exposure, or breakage.
3. Follow the project's existing conventions.
4. Follow this file.
5. Prefer the simplest code that is correct and clear.

## 2. Before Changing Code

1. Read the issue, the surrounding code, and existing tests.
2. Find an existing pattern for the same task and follow it.
3. If the requirement is ambiguous, STOP and ask. MUST NOT guess business rules.
4. Confirm that every API, function, path, and command flag exists by checking the code or documentation. MUST NOT invent them.

## 3. Scope

- MUST make the smallest change that solves the stated problem.
- MUST NOT modify unrelated code, files, or formatting.
- MUST NOT rewrite working code unless the task requires it.
- MUST NOT add features, options, or abstractions that the task did not request.
- SHOULD NOT add a dependency unless the standard library or existing code cannot do the job. If you add one, state why in the pull request.

## 4. Code Rules

Naming:
- Use complete, descriptive names. MUST NOT use vague names such as `data`, `item`, `obj`, `info`, `temp`, or `handle`.
- Use standard domain abbreviations only (`id`, `url`, `http`). Prefer `previous` over `prev`, `configuration` over `cfg`.
- Booleans are states or questions: `is_active`, `can_retry`.

Structure:
- Functions MUST have one responsibility.
- Use early returns to limit nesting.
- One operation per line. MUST NOT chain or nest ternaries to save lines.
- MUST NOT create a helper used once unless it clarifies intent. MUST NOT create wrappers that only forward calls.
- Delete unused imports, variables, parameters, functions, and files.
- MUST NOT leave commented-out code or debugging output.

Errors:
- MUST fail visibly. MUST NOT hide errors with silent fallbacks.
- Catch only errors you can handle.
- Error messages MUST state what failed and what the reader can do.
- MUST NOT include secrets, tokens, or personal data in logs or errors.

Validation:
- Validate input at boundaries: user input, external APIs, files.
- MUST NOT add checks for cases that cannot occur inside the system.

Comments:
- Comment why, not what.
- MUST NOT write comments that repeat the code or record history (for example "added for ticket 123"). Put history in the commit or pull request.

## 5. Tests

- Bug fix: MUST add a test that fails before the fix and passes after it.
- New behavior: MUST test the normal case, the edge cases, and the failure cases.
- Tests MUST be deterministic. Control time, network, and random values.
- Test public behavior, not private internals.
- MUST NOT delete, skip, or weaken a failing test to make the suite pass. If the test is wrong, explain why in the report.

## 6. Security and Data Safety

- MUST NOT commit secrets, credentials, tokens, keys, or personal data. Use environment variables or a secrets manager.
- MUST NOT disable TLS verification, authentication, authorization, or validation to make code or tests work.
- MUST use parameterized queries, safe APIs for shell and file paths, and escaped output for HTML.
- If a secret is found in Git history: STOP and report. Rotation is a human decision.
- Lock files MUST be committed when the project uses them. Do not change them unless the task requires a dependency change.

## 7. Stop and Ask Before

Do not perform these actions without explicit human approval in the current task:

- Deleting files, data, branches, or tags outside the task scope
- Force-pushing, rewriting shared history, or resetting branches
- Creating, editing, or running database migrations that drop or rewrite data
- Changing CI pipelines, deployment settings, or production configuration
- Changing secrets, access permissions, or CODEOWNERS
- Merging a pull request, unless the project's rules say the agent may
- Upgrading a major version of a language, framework, or core dependency

## 8. Git Workflow

Commits (Conventional Commits 1.0.0):
- Format: `<type>[scope]: <imperative description>`
- Types: `feat` (minor version), `fix` (patch version), `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, `revert`.
- Description: lowercase start, no final period, MUST be 72 characters or fewer.
- Breaking change: add `!` after the type or scope, and a `BREAKING CHANGE:` footer.
- Body: wrap at 72 characters. Explain why, not how.
- Each commit MUST build and pass tests on its own.
- Footer for issues: `Closes #<number>`.

Branches:
- Create work branches from `develop`, not from `main`.
- Name: `<type>/<short-kebab-description>`, for example `fix/duplicate-invoice-numbers`.
- Keep one branch focused on one issue or one documentation change.
- Open code and documentation PRs into `develop`.
- Release to `main` only with a separate `develop` to `main` PR.

Issues:
- If no issue exists for a code change, ask the human to create one, unless the change is a typo fix.
- Documentation-only changes may proceed without an issue.
- Bug reports MUST include reproduction steps, expected result, actual result, and environment.

Pull requests:
- MUST link the issue for code changes.
- Title MUST be a Conventional Commit title.
- Size target: under 400 changed lines. If larger, split it and say so.
- Use these pull request sections: Summary, Motivation, Changes, How to test, Assumptions, Screenshots if the interface changed.
- The repository has no pull request template file. Use the sections above.
- Open as a draft while work is incomplete.
- Use a merge commit by default. This repository keeps PR merge commits.
- A clean, correct PR may be merged after the required checks pass. The maintainer has approved this workflow.

## 9. Before Reporting Done

Run the project's test, lint, format, and type-check commands from Project Specifics. Fix any failure you caused. Report any failure that existed before your change.

A task is done only when all of these are true:

- Acceptance criteria in the issue are met.
- Tests cover the change and pass.
- Lint and type checks show no new warnings.
- Docs, and CHANGELOG.md if the project has one, are updated where behavior changed.
- No secrets, debug code, or commented-out code remain.

## 10. Report Format

End every task with this report. Keep it short.

```
Status: done | partial | blocked
Changed: <files, one line each>
Commands run: <command> -> <pass/fail, with counts>
Assumptions: <list, or "none">
Decisions needed from a human: <list, or "none">
Not done: <list, or "none">
```

## 11. Writing Style for Docs and Messages

Apply to documentation, pull request text, and commit bodies.

- One word for one meaning. Use the same term for the same thing throughout.
- Sentences of 20 words or fewer. One instruction per sentence.
- Active voice: "The server stores the token."
- Imperative for instructions: "Run the tests."
- Condition first: "If the file exists, delete it."
- Precise verbs: install, remove, start, stop, check, set, select. MUST NOT use vague verbs such as handle, manage, or take care of.
- No idioms, metaphors, or humor in technical text.
- Define each abbreviation on first use.

This follows the principles of ASD-STE100 Simplified Technical English. It does not apply the full approved-word list.

## 12. Project Specifics

- Language and framework: Python 3.12 or newer, Django 6.1.3, PostgreSQL on Supabase.
- Install dependencies: `python -m venv .venv && .venv/bin/python -m pip install -r requirements.txt`
- Run locally: `.venv/bin/python manage.py runserver`
- Run with production error pages locally: `DEBUG=False .venv/bin/python manage.py runserver --insecure`
- Run tests: `.venv/bin/python manage.py test --settings=sqlplayground.settings_test`
- Lint: no linter is configured. Run `.venv/bin/python manage.py check --settings=sqlplayground.settings_test`.
- Format: no formatter is configured. Match the existing style and keep diffs focused.
- Type check: none.
- Migration check: `.venv/bin/python manage.py makemigrations --check --dry-run --settings=sqlplayground.settings_test`
- Important directories:
  - `sqlplayground/`: settings, URLs, WSGI, custom 404 and 500 handlers.
  - `accounts/`: custom user model, authentication, roles, profile, access decorators.
  - `dashboard/`: dashboards, saved queries, SQL sandbox, query history.
  - `lessons/`: curriculum, lesson progress, read-only SQL engine.
  - `templates/`: Django templates.
  - `static/`: CSS, JavaScript, and image assets.
  - `docs/`: project reports and PDFs.
- Glossary:
  - Learner: non-administrator user who practices SQL and saves queries.
  - Administrator: user who manages learner accounts.
  - SQL sandbox: read-only, in-memory SQLite practice area.
  - Saved query: learner-owned SQL text stored in PostgreSQL.
  - Lesson progress: per-learner completion state for a lesson.
- Style guide: PEP 8 and existing Django conventions.
- Solo maintainer merge allowed: yes, after the required checks pass.
- Changelog file: none.
- Integration branch: `develop`. Production branch: `main`.
- Work in place. Do not create Git worktrees unless the human asks.
- Never commit `.env`, `.superpowers/`, or `docs/PD3-HARDENING-AUDIT-CHECKLIST.md`.
- Deployment target: Vercel Python runtime with Supabase PostgreSQL. Vercel does not run migrations automatically.
- Profile photos need external object storage on Vercel. Local `MEDIA_ROOT` storage does not persist.

## 13. Project Invariants

- Public access is limited to the landing page, registration, and login.
- Every learner or administrator view MUST require login and the correct role through `accounts.decorators.role_required`.
- Profile and password views are shared by both roles. They MUST require login and are the only signed-in views without a role restriction.
- The Django admin site is not installed. MUST NOT add `django.contrib.admin`.
- Saved queries and query history MUST be filtered by `request.user`. MUST NOT trust an ID alone.
- State-changing actions MUST be POST-only and MUST include CSRF protection.
- User SQL MUST run only through `lessons.engine` with its read-only validation and SQLite authorizer. MUST NOT execute user SQL against PostgreSQL.
- MUST NOT use `|safe` with user input.
- Multi-step writes MUST use `transaction.atomic()`.
- Custom 404 and 500 handlers MUST stay registered in `sqlplayground/urls.py`.
- Tests MUST use `sqlplayground.settings_test` and in-memory SQLite. Do not point tests at Supabase.

## 14. Use with Claude

- Claude web chat does not read this file automatically. Paste this file, or the relevant sections, into the prompt.
- Sections 8 and 9 assume terminal access. Skip them for a review-only prompt.
- If Claude cannot run commands, it MUST NOT claim tests passed. Ask for the command output instead.
- The PD2 and PD3 report PDFs in `docs/` are deliverables. Do not regenerate or replace them unless the human asks.
