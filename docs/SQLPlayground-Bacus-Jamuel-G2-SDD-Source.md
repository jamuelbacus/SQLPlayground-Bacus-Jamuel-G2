# SQL Playground — Final Software Design Document source

This file holds the source information for the final SDD. It describes the
system as built in the repository. It is not the final PDF.

## Cover information

- **Course:** CSIT327 — Information Management 2
- **Section:** G2
- **Project title:** SQL Playground
- **Prepared by:** Bacus, Jamuel
- **GitHub repository:** https://github.com/jamuelbacus/SQLPlayground-Bacus-Jamuel-G2
- **Deployment link:** To be added after the production deployment.
- **Version:** 2.0 (source for final SDD)
- **Date:** December 8, 2026
- **Status:** Repository implementation complete. Live deployment pending.

## Revision history

| Version | Date | Author | Changes | Status |
|---|---|---|---|---|
| 1.0 | November 16, 2026 | Bacus, Jamuel | Described the account features and the SQL Practice Workspace. | Submitted |
| 1.5 | November 29, 2026 | Bacus, Jamuel | Added guided lessons, progress tracking, hardening, and automated tests. | Submitted |
| 2.0 | December 8, 2026 | Bacus, Jamuel | Aligned the document with the current Django implementation, updated data rules, and added deployment notes. | Draft |

## Table of contents

1. Description of the system
2. Feature list
3. Business rules
4. Data modelling
5. System design and implementation
6. Security and quality
7. Testing
8. Deployment
9. Limitations and future work
10. Source file map

## 1. Description of the system

### 1.1 Project overview

SQL Playground is a web-based SQL learning platform for IT students. Learners
write SQL queries in the browser, run them against a sample School Database,
and review the results. They can follow 8 guided lessons or use a free sandbox.
The system also keeps query history and saved queries.

Administrators use the built-in management screens to create accounts, change
roles, reset passwords, deactivate accounts, and delete accounts. The project
does not install the Django admin site.

The application uses Django templates, CSS, and vanilla JavaScript. The
application database is PostgreSQL on Supabase. Learner SQL runs in a separate
in-memory SQLite database. Learner SQL cannot read or write application tables.

### 1.2 Project information

| Item | Value |
|---|---|
| System name | SQL Playground |
| Student | Bacus, Jamuel |
| Section | G2 |
| Repository | https://github.com/jamuelbacus/SQLPlayground-Bacus-Jamuel-G2 |
| Backend | Django 6.1.3 |
| Language | Python 3.12 or newer |
| Application database | PostgreSQL on Supabase |
| Practice database | In-memory SQLite |
| Frontend | Django templates, CSS, vanilla JavaScript |
| Image handling | Pillow |
| Configuration | python-dotenv |
| Test framework | Django test framework |

### 1.3 Problem statement

IT students need repeated practice to learn SQL. A local database server takes
time to install and configure. A shared production database is unsafe for
free-form practice because a learner can damage shared data or run slow
queries.

Students also need clear feedback. A result table alone does not show whether
an answer matches the task. Learners need a safe place to make mistakes and a
guided path that checks their work.

### 1.4 Proposed solution

SQL Playground gives each learner a browser-based practice space.

- Guided lessons state a task, a starter query, and a hint. The system compares
  the learner result with a reference result.
- The free sandbox lets learners run any read-only `SELECT` statement against a
  seeded School Database.
- The practice engine uses a new in-memory SQLite database for every request.
  Application data stays in PostgreSQL and is not reachable from learner SQL.
- The system records each sandbox query and each lesson attempt.
- Role-based access separates learner pages from administrator pages.
- The interface works on desktop and mobile screens. It also supports a light
  and dark theme.

### 1.5 Objectives

1. Let learners practice SQL without installing a database server.
2. Give learners guided lessons with automatic answer checking.
3. Keep learner SQL isolated from application data.
4. Store learner progress, query history, and saved queries.
5. Give administrators account management tools inside the project.
6. Enforce access rules on the server, not only in the interface.
7. Provide clear errors for invalid input and disallowed SQL.
8. Provide a responsive interface for desktop and mobile use.

### 1.6 Scope

#### Implemented

- Learner registration with validation.
- Login by username or email address.
- Remember-me session option.
- POST-only logout with CSRF protection.
- Profile view and edit, including profile photo upload.
- Password change for the signed-in user.
- Role-based dashboard redirect.
- Learner dashboard with lesson progress, saved query count, and query count.
- Administrator dashboard with account totals and recent registrations.
- Administrator account search, filter, create, edit, password reset, and delete.
- Last-active-administrator protection.
- Self-demotion, self-deactivation, and self-delete protection.
- 8 guided lessons across 3 levels.
- Lesson locking and sequential progress.
- Lesson answer checking and attempt counts.
- Free SQL sandbox with read-only SQL validation.
- Database schema viewer with sample rows.
- Query result table with row limit and elapsed time.
- Query History page with pagination.
- Saved query create, list, view, edit, delete, and load into the sandbox.
- Custom 403, 404, and 500 pages.
- Light and dark themes.
- Responsive navigation, cards, forms, tables, and workspace panels.
- Environment-based configuration.
- Automated tests for accounts, lessons, sandbox, saved queries, admin tools,
  access control, CSRF, validation, and configuration.

#### Excluded or future work

- Live production deployment. The repository is ready for deployment, but a
  live link is not included in this source file.
- Additional sample databases and lesson tracks.
- An instructor role and class sections.
- Email verification.
- Password reset by email.
- Social login.
- A lesson editor inside the application.
- Rich concept-specific SQL feedback for joins and aggregates. The current
  system reports a general mismatch message.
- Saved query delete confirmation page.
- Database row-level security policies. Current access control is enforced by
  the application.
- Production media storage. Profile photos use local storage.

### 1.7 Limitations

- The practice engine supports a SQLite SQL subset, not the full PostgreSQL
  dialect.
- The School Database has 3 tables and fixed seed rows.
- A learner query returns at most 200 rows.
- A learner query stops after 1 second or 1,000,000 SQLite steps.
- Lessons are defined in `lessons/curriculum.py`. A code change is required to
  add or edit a lesson.
- Query history and saved query lists show 10 items per page.
- The system has no email delivery feature. It does not send verification or
  reset messages.
- Supabase row-level security is disabled on the current database. The Django
  server uses database credentials, so application-level checks are the active
  control. The Supabase API must not be exposed with a public key unless the
  team adds and tests row-level security policies.
- The current database still contains old `students`, `courses`, and
  `enrollments` tables from an earlier increment. The application does not use
  them. Remove them only after a review.
- Static files and uploaded media need a production file server or WhiteNoise.
  Django does not serve them when `DEBUG=False`.

## 2. Feature list

### 2.1 Feature list with MoSCoW status

| ID | Feature | Priority | Status |
|---|---|---|---|
| F-01 | Learner registration | Must | Implemented |
| F-02 | Login by username or email | Must | Implemented |
| F-03 | Logout with POST and CSRF | Must | Implemented |
| F-04 | Role-based dashboards | Must | Implemented |
| F-05 | Learner profile view and edit | Must | Implemented |
| F-06 | Profile photo upload and validation | Should | Implemented |
| F-07 | Self-service password change | Must | Implemented |
| F-08 | Administrator user management | Must | Implemented |
| F-09 | Last-active-administrator guard | Must | Implemented |
| F-10 | SQL sandbox | Must | Implemented |
| F-11 | Read-only SQL validation | Must | Implemented |
| F-12 | Isolated practice database | Must | Implemented |
| F-13 | Schema viewer with sample rows | Should | Implemented |
| F-14 | Query result table and messages | Must | Implemented |
| F-15 | Query history | Must | Implemented |
| F-16 | Saved queries | Must | Implemented |
| F-17 | Guided lessons | Must | Implemented |
| F-18 | Lesson progress and locking | Must | Implemented |
| F-19 | Lesson answer checking | Must | Implemented |
| F-20 | Lesson search and level groups | Should | Implemented |
| F-21 | Custom 403, 404, and 500 pages | Must | Implemented |
| F-22 | Responsive layout | Should | Implemented |
| F-23 | Light and dark themes | Could | Implemented |
| F-24 | Mobile sandbox tabs | Could | Implemented |
| F-25 | Remember-me login | Could | Implemented |
| F-26 | Live production deployment | Must | Pending |
| F-27 | Email verification and reset | Could | Not built |
| F-28 | Additional sample databases | Could | Not built |
| F-29 | Instructor role | Could | Not built |
| F-30 | Rich query feedback | Could | Partial: general feedback only |

### 2.2 Feature descriptions

#### F-01 Learner registration

The signup form collects first name, last name, username, email, and password.
It checks required fields, email format, unique username, unique email, and
password confirmation. Public signup always creates a learner. The form hashes
the password with Django's password hashers.

#### F-02 Login by username or email

The login form accepts a username or an email address. It shows one invalid
credentials message. The remember-me option sets a 30-day session. Without the
option, the session ends when the browser closes.

#### F-03 Logout

Logout accepts POST only. It uses CSRF protection and then returns to the login
page with a confirmation message.

#### F-04 Role-based dashboards

`/dashboard/` sends each user to the correct dashboard. Learners see the learner
dashboard. Administrators see the administrator dashboard. A user cannot open
the other role's dashboard.

#### F-05 Profile view and edit

A signed-in user can view and edit only their own profile. The fields are first
name, last name, email, contact number, and profile photo. The form checks
duplicate email addresses.

#### F-06 Profile photo validation

Uploads must be 2 MB or smaller. The image dimensions must not exceed 2000
pixels on either side. The system deletes an old photo after a replacement or
account deletion.

#### F-07 Password change

A signed-in user can change their own password after entering the current
password. A successful change keeps the current session active.

#### F-08 Administrator user management

Administrators can search by username, name, or email. They can filter by role
and active status. They can create accounts, edit details, change roles,
activate or deactivate accounts, set passwords, and delete accounts. The list is
paginated at 20 accounts per page.

#### F-09 Last-active-administrator guard

The system locks active administrator rows before it applies a role change,
deactivation, or deletion. If the action would leave no active administrator,
the system rejects it. An administrator cannot demote or deactivate their own
account. An administrator cannot delete their own account.

#### F-10 SQL sandbox

The sandbox has a line-numbered SQL editor, a Clear button, a Save link, and a
Run query button. It shows results, messages, row count, status, and elapsed
time. It also has a schema rail, recent query history, and saved queries.

#### F-11 Read-only SQL validation

The validator accepts one statement that starts with `SELECT` or `WITH`. It
rejects blank input, statements longer than 5000 characters, non-read-only
statements, and multiple statements. SQLite authorizer rules allow only read and
function actions. The function allowlist excludes file, network, and random-blob
helpers.

#### F-12 Isolated practice database

Each query creates a new in-memory SQLite database. The system seeds the
`students`, `courses`, and `enrollments` tables. Learner SQL never reaches the
PostgreSQL application database.

#### F-13 Schema viewer

The schema viewer lists each practice table, its columns, and up to 5 sample
rows. Tables expand and collapse. The view does not overflow the side rail.

#### F-14 Query result table

The result panel has Results and Messages tabs. It shows the status, elapsed
time, and row count. Tables scroll inside their panel. The system caps results
at 200 rows.

#### F-15 Query history

The system stores each sandbox execution with its SQL, status, row count, error
message, and time. Learners can view a paginated history and load an old query
back into the editor.

#### F-16 Saved queries

Learners can save one validated read-only query with a title. Titles must be
unique for each learner, ignoring case. Learners can view, edit, delete, and
load saved queries. Ownership checks prevent access to another learner's query.

#### F-17 Guided lessons

The curriculum has 8 lessons in 3 levels.

| Level | Lesson | Concept |
|---|---|---|
| Beginner | Choose columns with SELECT | `SELECT` |
| Beginner | Filter rows with WHERE | `WHERE` |
| Beginner | Sort and limit results | `ORDER BY`, `LIMIT` |
| Intermediate | Count rows with GROUP BY | `COUNT`, `GROUP BY` |
| Intermediate | Join related tables | `JOIN` |
| Intermediate | Keep unmatched rows with LEFT JOIN | `LEFT JOIN` |
| Advanced | Filter groups with HAVING | `HAVING`, `SUM` |
| Advanced | Find rows with a subquery | Subquery, `NOT IN` |

#### F-18 Lesson progress and locking

Completed lessons stay open. The first incomplete lesson is open. Later
incomplete lessons are locked. A locked lesson redirects to the lesson list with
a message. The lesson list shows Completed, In progress, and Locked states.

#### F-19 Lesson answer checking

A lesson check runs the learner query and the reference query in the same
isolated engine. The result must have the same number of columns and rows. Some
lessons also require the same row order. Column names and aliases do not affect
the comparison. Each check increments the attempt count. The first pass sets the
completion time.

#### F-20 Lesson search and level groups

The lesson list groups lessons by level and shows the lesson count for each
level. A search field hides lessons that do not match the title, summary,
concept, or level. The page shows an empty message when no lesson matches.

#### F-21 Custom error pages

The project uses custom 403, 404, and 500 templates. Invalid lesson slugs and
missing objects return the proper error response.

#### F-22 Responsive layout

The header collapses into a mobile menu. Dashboard cards stack on small screens.
Lesson cards use 1, 2, or 3 columns based on available width. The sandbox uses
tabs on small screens for Editor, Results, and Schema & history. The schema rail
and list cards keep their content inside their containers.

#### F-23 Light and dark themes

A theme toggle stores the choice in local storage. The page reads the stored
theme before it renders. The system also reads the operating-system preference.

#### F-24 Mobile sandbox tabs

Below 900 pixels, the sandbox shows one panel at a time. The tabs switch between
the editor, the result panel, and the schema rail.

#### F-25 Remember-me login

The remember-me option extends the session to 30 days. The system uses Django's
session expiry setting.

## 3. Business rules

### 3.1 Business rules and enforcement

| ID | Rule | Enforcement |
|---|---|---|
| BR-01 | Public signup creates a learner account. | `SignUpForm.save()` sets `role=LEARNER`. Role is not a signup field. |
| BR-02 | Usernames must be unique, ignoring case. | Form checks with `username__iexact`; database has a unique username column. |
| BR-03 | Email addresses must be unique, ignoring case. | Form checks with `email__iexact`; email column is unique and stored in lowercase. |
| BR-04 | A user role must be `LEARNER` or `ADMINISTRATOR`. | `CustomUser.role` choices and `customuser_role_valid` check constraint. |
| BR-05 | A superuser is always an administrator. | `CustomUser.save()` forces the administrator role for superusers. |
| BR-06 | An inactive account cannot use the system. | `active_required` ends the session and redirects to login. |
| BR-07 | Learner pages accept learners only. | `role_required(LEARNER)` on dashboard, lessons, sandbox, history, and saved queries. |
| BR-08 | Administrator pages accept administrators only. | `role_required(ADMINISTRATOR)` on admin dashboard and user management. |
| BR-09 | A learner can access only their own saved queries and history. | Querysets filter by `user=request.user`; detail gets use `user=request.user`. |
| BR-10 | Saved query titles must be unique per learner, ignoring case. | Unique constraint on `(user, lower(title))` plus form and view checks. |
| BR-11 | A saved query must have a title and a valid read-only SQL statement. | `saved_query_create` and `saved_query_edit` checks; `SqlSubmissionForm` validates SQL. |
| BR-12 | A learner can run one read-only SQL statement at a time. | `validate_read_only_sql` and SQLite authorizer. |
| BR-13 | Learner SQL must not change data or reach application tables. | Fresh in-memory SQLite database; `PRAGMA query_only`; authorizer allowlist. |
| BR-14 | Learner SQL has a row limit and a time limit. | `MAXIMUM_ROWS=200`, `MAXIMUM_SECONDS=1.0`, `MAXIMUM_STEPS=1_000_000`. |
| BR-15 | A lesson must be open before a learner can view or check it. | `_lesson_access` returns completed lessons plus the first incomplete lesson. |
| BR-16 | Each lesson check records one attempt. | `_record_lesson_attempt` increments `attempts` inside a transaction. |
| BR-17 | A lesson is complete after the first passing check. | `_mark_lesson_complete` sets `completed_at` only when it is empty. |
| BR-18 | Lesson answers must match the reference result. | `results_match` compares column count, row count, and cell values. |
| BR-19 | An administrator must not remove the last active administrator. | `_locked_active_administrators`, `_is_last_active_administrator`, and row locks. |
| BR-20 | An administrator must not demote, deactivate, or delete their own account. | `_disable_protected_user_fields` and `user_delete` checks. |
| BR-21 | Profile photos must be 2 MB or smaller and at most 2000 pixels per side. | `validate_profile_photo`. |
| BR-22 | Contact numbers must use 7 to 15 digits with an optional leading `+`. | `RegexValidator` on `contact_number`. |
| BR-23 | Data-changing actions must use POST and CSRF. | Django CSRF middleware; forms include `{% csrf_token %}`. |
| BR-24 | Multi-step writes must be atomic. | `transaction.atomic()` in sandbox, saved query, lesson, and user management writes. |
| BR-25 | A replaced or deleted profile photo must not remain in storage. | `ProfileForm.save()` and `CustomUser.delete()` remove the old file. |
| BR-26 | Account deletion must ask for confirmation. | `user_confirm_delete.html` and a POST-only delete view. |
| BR-27 | Saved query deletion must use POST. | The delete view changes data only on POST. The current UI deletes after one POST; a confirmation page is future work. |
| BR-28 | All user input must be escaped in templates. | Django template autoescaping. The code does not use `safe` on user input. |
| BR-29 | Invalid URLs and missing records must return a proper error. | `Http404`, `get_object_or_404`, and custom error templates. |
| BR-30 | Required production settings must come from environment variables. | `validate_required_config` checks `SECRET_KEY`, `DB_USER`, `DB_PASSWORD`, and `DB_HOST`. |

## 4. Data modelling

### 4.1 Entity relationship diagram

The diagram uses Crow's Foot notation through Mermaid.

```mermaid
erDiagram
    CUSTOMUSER ||--o{ QUERYHISTORY : "runs"
    CUSTOMUSER ||--o{ SAVEDQUERY : "owns"
    CUSTOMUSER ||--o{ LESSONPROGRESS : "tracks"

    CUSTOMUSER {
        bigint id PK
        varchar username UK
        varchar email UK
        varchar password
        varchar first_name
        varchar last_name
        varchar role
        varchar contact_number
        varchar profile_photo
        boolean is_active
        boolean is_superuser
        timestamptz date_joined
        timestamptz last_login
    }

    QUERYHISTORY {
        bigint id PK
        bigint user_id FK
        text sql
        varchar status
        integer row_count
        text error_message
        timestamptz executed_at
    }

    SAVEDQUERY {
        bigint id PK
        bigint user_id FK
        varchar title
        text sql
        timestamptz created_at
        timestamptz updated_at
    }

    LESSONPROGRESS {
        bigint id PK
        bigint user_id FK
        varchar lesson_slug
        integer attempts
        timestamptz completed_at
        timestamptz updated_at
    }
```

The practice tables are not part of the application database. The engine
creates them in memory for each request.

```mermaid
erDiagram
    STUDENTS ||--o{ ENROLLMENTS : "has"
    COURSES ||--o{ ENROLLMENTS : "has"

    STUDENTS {
        integer student_id PK
        text first_name
        text last_name
        text email
        integer enrollment_year
    }

    COURSES {
        integer course_id PK
        text course_name
        integer credits
    }

    ENROLLMENTS {
        integer enrollment_id PK
        integer student_id FK
        integer course_id FK
        text grade
    }
```

### 4.2 Entities

| Entity | Table | Purpose |
|---|---|---|
| CustomUser | `accounts_customuser` | Stores account, role, contact, and profile data. |
| QueryHistory | `dashboard_queryhistory` | Stores one sandbox execution per row. |
| SavedQuery | `dashboard_savedquery` | Stores a learner's reusable query. |
| LessonProgress | `lessons_lessonprogress` | Stores attempts and completion for one learner and lesson. |
| Students | In-memory `students` | Practice table with 6 seed students. |
| Courses | In-memory `courses` | Practice table with 5 seed courses. |
| Enrollments | In-memory `enrollments` | Practice table with 8 seed enrollments. |

Framework tables also exist: `auth_group`, `auth_permission`,
`django_content_type`, `django_session`, `django_migrations`, and the two
user-to-group and user-to-permission link tables.

### 4.3 Relationships

| Parent | Child | Cardinality | Foreign key | On delete |
|---|---|---|---|---|
| CustomUser | QueryHistory | 1 to 0..many | `queryhistory.user_id` | `CASCADE` |
| CustomUser | SavedQuery | 1 to 0..many | `savedquery.user_id` | `CASCADE` |
| CustomUser | LessonProgress | 1 to 0..many | `lessonprogress.user_id` | `CASCADE` |
| Students | Enrollments | 1 to 0..many | In-memory `enrollments.student_id` | Practice only |
| Courses | Enrollments | 1 to 0..many | In-memory `enrollments.course_id` | Practice only |

A learner can own many history rows, saved queries, and lesson progress rows.
Deleting a user deletes those rows. The current system does not delete an
administrator's account unless the account is not the last active
administrator and is not the current user.

### 4.4 Data dictionary

#### accounts_customuser

This table extends Django `AbstractUser`.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint | Primary key, generated | Account identifier. |
| `password` | varchar(128) | Not null | Hashed password. |
| `last_login` | timestamptz | Nullable | Last successful login. |
| `is_superuser` | boolean | Not null, default false | Full administrative flag. |
| `username` | varchar(150) | Not null, unique | Login name. |
| `first_name` | varchar(150) | Not null, blank allowed | Given name. |
| `last_name` | varchar(150) | Not null, blank allowed | Family name. |
| `is_staff` | boolean | Not null, default false | Staff flag. The project does not install the Django admin site. |
| `is_active` | boolean | Not null, default true | Account access flag. |
| `date_joined` | timestamptz | Not null | Registration time. |
| `email` | varchar(254) | Not null, unique | Login and contact email. Stored in lowercase by the forms. |
| `role` | varchar(20) | Not null, default `LEARNER`; check `role in ('LEARNER','ADMINISTRATOR')` | Account role. |
| `contact_number` | varchar(20) | Not null, blank allowed; regex `^\+?[0-9]{7,15}$` | Contact number. |
| `profile_photo` | varchar(100) | Nullable, blank allowed | Relative path under `profile_photos/`. |

Constraints and indexes:

- Unique `username`.
- Unique `email`.
- Check constraint `customuser_role_valid`.
- Index `customuser_role_active_idx` on `(role, is_active)`.
- Groups and permissions use the framework many-to-many link tables.

#### dashboard_queryhistory

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint | Primary key, generated | History identifier. |
| `user_id` | bigint | Not null, FK to `accounts_customuser`, `CASCADE` | Owner. |
| `sql` | text | Not null | SQL text submitted by the learner. |
| `status` | varchar(20) | Not null, default `success`; check `status in ('success','error')` | Execution status. |
| `row_count` | integer | Not null, default 0; positive integer check | Number of returned rows. |
| `error_message` | text | Not null, blank allowed, default empty | Error text for failed queries. |
| `executed_at` | timestamptz | Not null, set on insert | Execution time. |

Constraints and indexes:

- Check constraint `queryhistory_status_valid`.
- Index `queryhistory_user_recent_idx` on `(user_id, executed_at DESC)`.
- Default ordering: `executed_at DESC`.

#### dashboard_savedquery

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint | Primary key, generated | Saved query identifier. |
| `user_id` | bigint | Not null, FK to `accounts_customuser`, `CASCADE` | Owner. |
| `title` | varchar(200) | Not null | Learner-defined title. |
| `sql` | text | Not null | Valid read-only query text. |
| `created_at` | timestamptz | Not null, set on insert | Creation time. |
| `updated_at` | timestamptz | Not null, set on update | Last update time. |

Constraints and indexes:

- Unique constraint `savedquery_user_title_ci_uniq` on
  `(user_id, lower(title))`.
- Index `savedquery_user_recent_idx` on
  `(user_id, updated_at DESC, created_at DESC)`.
- Default ordering: `updated_at DESC`, then `created_at DESC`.

#### lessons_lessonprogress

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | bigint | Primary key, generated | Progress identifier. |
| `user_id` | bigint | Not null, FK to `accounts_customuser`, `CASCADE` | Learner. |
| `lesson_slug` | varchar(64) | Not null; check against the 8 lesson slugs | Lesson identifier. |
| `attempts` | integer | Not null, default 0; positive integer check | Number of checks. |
| `completed_at` | timestamptz | Nullable | First pass time. Empty means not complete. |
| `updated_at` | timestamptz | Not null, set on update | Last change time. |

Constraints and indexes:

- Unique pair `(user_id, lesson_slug)`.
- Check constraint `lessonprogress_slug_valid`.
- Index `lessonprogress_done_idx` on `(user_id, completed_at)`.
- Default ordering: `lesson_slug`.

#### In-memory practice tables

The practice tables use the same structure for every query.

| Table | Columns | Keys |
|---|---|---|
| `students` | `student_id`, `first_name`, `last_name`, `email`, `enrollment_year` | Primary key `student_id` |
| `courses` | `course_id`, `course_name`, `credits` | Primary key `course_id` |
| `enrollments` | `enrollment_id`, `student_id`, `course_id`, `grade` | Primary key `enrollment_id`; foreign keys to `students` and `courses` |

Seed data:

- 6 students.
- 5 courses.
- 8 enrollments.
- 1 student has no enrollment so `LEFT JOIN` and `NOT IN` lessons have a result.

## 5. System design and implementation

### 5.1 Architecture

The system uses Django's model-template-view pattern.

```text
Browser
  -> Django URL routing
  -> View and role checks
  -> Application model (PostgreSQL)
  -> Template response
  -> CSS and JavaScript

Browser SQL form
  -> CSRF and form validation
  -> In-memory SQLite practice engine
  -> Query result stored in the session
  -> Redirect to sandbox or lesson page
```

Main components:

| Layer | Location | Responsibility |
|---|---|---|
| Settings | `sqlplayground/settings.py` | Environment, database, apps, middleware, templates, static files |
| Test settings | `sqlplayground/settings_test.py` | In-memory SQLite test database |
| Root URLs | `sqlplayground/urls.py` | Route groups and error handlers |
| Accounts app | `accounts/` | Signup, login, logout, profile, password, roles |
| Dashboard app | `dashboard/` | Dashboards, sandbox, history, saved queries, user management |
| Lessons app | `lessons/` | Curriculum, progress model, practice engine |
| Templates | `templates/` | Page layout, partials, icons, errors |
| Static files | `static/` | Theme, layout, editor, JavaScript |
| Documentation | `docs/` | Project PDFs and this source file |

### 5.2 Request flow for sandbox SQL

1. The learner submits the form to `/sandbox/execute/` with POST and CSRF.
2. The view rejects non-POST requests.
3. The view stores the SQL text in the session.
4. `SqlSubmissionForm` calls `validate_read_only_sql`.
5. The view records an error in history if validation fails.
6. `run_query` creates a new in-memory SQLite database.
7. The engine applies `PRAGMA query_only`, the authorizer, and the progress
   handler.
8. The engine fetches at most 201 rows.
9. The view trims the result to 200 rows and records history.
10. The view stores the result in the session and redirects to `/sandbox/`.
11. The page shows the result with Results and Messages tabs.

### 5.3 Request flow for lesson checks

1. The learner opens a lesson. The view checks that the lesson is open.
2. The learner submits SQL to `/lessons/<slug>/check/` with POST and CSRF.
3. The view runs the attempt inside a transaction.
4. The form validates the SQL.
5. The engine runs the learner query and the reference query.
6. `results_match` compares columns, rows, and optional order.
7. The view increments attempts and sets completion on the first pass.
8. The view stores the SQL and result in the session and redirects to the
   lesson page.

### 5.4 Frontend design

- `static/css/style.css` holds the design tokens, layout, components, and
  responsive rules.
- `static/js/site.js` handles the theme toggle, mobile menu, SQL editor
  enhancement, Clear action, result tabs, lesson search, and sandbox tabs.
- The SQL editor uses a textarea with a line-number gutter and a highlighted
  `<pre>` layer. The textarea text becomes transparent only after JavaScript
  adds the `is-enhanced` class. This keeps the editor readable when JavaScript
  is unavailable.
- Icons are inline SVG files in `templates/partials/icons/`.
- Shared result markup lives in `templates/partials/result_panel.html`.
- Shared editor markup lives in `templates/partials/sql_editor.html`.

### 5.5 Routes

| URL | Method | Access | Purpose |
|---|---|---|---|
| `/` | GET | Public | Landing page or dashboard redirect |
| `/signup/` | GET, POST | Public | Learner registration |
| `/login/` | GET, POST | Public | Login |
| `/logout/` | POST | Authenticated | Logout |
| `/profile/` | GET | Authenticated | View own profile |
| `/profile/edit/` | GET, POST | Authenticated | Edit own profile |
| `/profile/password/` | GET, POST | Authenticated | Change own password |
| `/dashboard/` | GET | Authenticated | Role redirect |
| `/dashboard/learner/` | GET | Learner | Learner dashboard |
| `/dashboard/administrator/` | GET | Administrator | Administrator dashboard |
| `/dashboard/administrator/users/` | GET | Administrator | Account list |
| `/dashboard/administrator/users/new/` | GET, POST | Administrator | Create account |
| `/dashboard/administrator/users/<id>/edit/` | GET, POST | Administrator | Edit account |
| `/dashboard/administrator/users/<id>/password/` | GET, POST | Administrator | Set account password |
| `/dashboard/administrator/users/<id>/delete/` | GET, POST | Administrator | Confirm and delete account |
| `/lessons/` | GET | Learner | Lesson path |
| `/lessons/<slug>/` | GET | Learner | Lesson workspace |
| `/lessons/<slug>/check/` | POST | Learner | Check lesson answer |
| `/sandbox/` | GET | Learner | Sandbox workspace |
| `/sandbox/execute/` | POST | Learner | Run sandbox query |
| `/sandbox/history/` | GET | Learner | Query history |
| `/sandbox/saved/` | GET | Learner | Saved query list |
| `/sandbox/saved/new/` | GET, POST | Learner | Create saved query |
| `/sandbox/saved/<id>/` | GET | Learner | Saved query detail |
| `/sandbox/saved/<id>/edit/` | GET, POST | Learner | Edit saved query |
| `/sandbox/saved/<id>/delete/` | GET, POST | Learner | Delete saved query |
| `/dashboard/learning/` | GET | Public | Permanent redirect to sandbox |

## 6. Security and quality

### 6.1 Authentication and authorization

- All learner and administrator views use `role_required`.
- `role_required` combines `login_required` with an active-account check.
- Inactive sessions are ended before the view runs.
- Profile views use the session user. They do not accept a user id.
- Saved query and history querysets filter by the session user.
- Administrator views check the administrator role on the server.
- Self-service password change now uses the same active-account check as the
  profile pages.

### 6.2 CSRF and request methods

- POST forms include `{% csrf_token %}`.
- Logout accepts POST only.
- Sandbox execution accepts POST only.
- Lesson checks accept POST only.
- Account deletion and saved query deletion change data only on POST.
- Successful writes redirect after POST.

### 6.3 SQL safety

- Learner SQL is limited to one `SELECT` or `WITH` statement.
- A comment stripper prevents keyword checks from being bypassed with comments.
- SQLite authorizer rules block writes, attachments, and disallowed functions.
- `PRAGMA query_only` adds a second read-only layer.
- The practice database is new and in memory for every query.
- Application tables are not attached to the practice database.
- Results are autoescaped in templates.

### 6.4 Data integrity

- Unique email and username.
- Role check constraint.
- Saved query title uniqueness per learner, ignoring case.
- History status check constraint.
- Lesson slug check constraint.
- Unique lesson progress per learner.
- Positive row counts and attempts.
- Foreign keys cascade when a user is deleted.
- Multi-step writes use transactions.
- Administrator row locks prevent a race that removes the last administrator.

### 6.5 Secrets and configuration

- `.env` is ignored by Git.
- `.env.example` lists the supported variables without real secrets.
- Required variables: `SECRET_KEY`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`.
- Optional variables: `DEBUG`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`,
  `DB_NAME`, `DB_PORT`.
- The app fails startup when a required variable is missing.
- Test settings skip the production variable check.

### 6.6 Known security actions for deployment

1. Set `DEBUG=False`.
2. Set a strong `SECRET_KEY` from the hosting environment.
3. Set `ALLOWED_HOSTS` to the deployed domain.
4. Set `CSRF_TRUSTED_ORIGINS` to the HTTPS deployment origin.
5. Add production static file serving. The current requirements do not include
   WhiteNoise, and Django does not serve static files when `DEBUG=False`.
6. Use a production server such as Gunicorn. The current requirements do not
   include Gunicorn.
7. Configure a durable media store for profile photos, or accept that local
   files disappear when the hosting instance restarts.
8. Review Supabase row-level security. The current public tables have RLS
   disabled, and the database has no policies. Do not expose the Supabase API
   with a public key unless the team adds and tests policies.
9. Review the old `students`, `courses`, and `enrollments` tables in the
   application database. The app does not use them.
10. Add the production security settings that fit the host. Consider
    `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, and
    the HTTPS proxy header. Enable HSTS only after the HTTPS setup is stable.

### 6.7 Accessibility

- Pages have a skip link and a main landmark.
- Form fields have labels or `aria-label`.
- Search fields have screen-reader labels.
- The theme toggle has `aria-pressed` and a changing label.
- The mobile menu has `aria-expanded` and `aria-controls`.
- Result tabs use `role="tab"` and `aria-selected`.
- Decorative icons use `aria-hidden`.
- The layout uses relative units and supports zoom.
- The project has no automated accessibility audit. Run a browser audit before
  the final submission.

## 7. Testing

### 7.1 Test command

```bash
python manage.py test
```

The test command selects `sqlplayground.settings_test`. The suite uses an
in-memory SQLite database. It does not connect to Supabase.

The explicit command also works:

```bash
python manage.py test --settings=sqlplayground.settings_test
```

### 7.2 Test coverage areas

- Signup validation and password hashing.
- Login, logout, remember-me, and inactive sessions.
- Role access for learner and administrator pages.
- Profile ownership and profile photo validation.
- CSRF rejection for every POST form.
- Custom error pages and invalid object ids.
- Saved query ownership, duplicate titles, and SQL validation.
- Sandbox isolation, read-only rules, row limit, timeout, and history.
- Lesson access, locking, attempts, completion, and result matching.
- Administrator account management and last-administrator guard.
- Configuration validation and `.env` example contents.
- Query count regression checks.
- Shared layout and navigation checks.

### 7.3 Current result

```text
Found 340 test(s).
Ran 340 tests in 368.377s

OK
```

## 8. Deployment

### 8.1 Required steps

1. Create the production PostgreSQL database.
2. Set the production environment variables on the host.
3. Run `python manage.py migrate`.
4. Run `python manage.py collectstatic`.
5. Add a production WSGI server and static file service.
6. Create one test learner and one test administrator.
7. Add enough sample data to show the lessons and saved queries.
8. Open the site in a private window and test login and the core feature.
9. Confirm the custom 404 page.
10. Add the live link to this document and to the repository README.

### 8.2 Current deployment status

The repository has not been deployed from this working copy. The final link and
the host-specific settings must be added before submission.

## 9. Limitations and future work

1. Add more sample databases and lesson tracks.
2. Add concept-specific feedback for joins and aggregates.
3. Add a saved query delete confirmation page.
4. Add email verification and password reset.
5. Add an instructor role and class sections.
6. Add a lesson editor for administrators.
7. Add row-level security policies or restrict Supabase API access.
8. Move profile photos to object storage.
9. Add WhiteNoise or a CDN for static files.
10. Add a production server and health check.
11. Add an automated accessibility check.
12. Add deployment monitoring and error reporting.
13. Remove the old unused practice tables from the application database after a
    review.

## 10. Source file map

| Path | Purpose |
|---|---|
| `accounts/models.py` | Custom user, role, profile photo, and display helpers |
| `accounts/forms.py` | Signup, login, profile, and password forms |
| `accounts/views.py` | Account pages and session actions |
| `accounts/decorators.py` | Active-account and role checks |
| `dashboard/models.py` | Query history and saved queries |
| `dashboard/views.py` | Dashboards, sandbox, history, saved queries, user management |
| `dashboard/forms.py` | Admin user forms and SQL submission form |
| `lessons/curriculum.py` | 8 lesson definitions and level metadata |
| `lessons/engine.py` | Isolated SQLite engine, validation, and result matching |
| `lessons/models.py` | Lesson progress |
| `lessons/views.py` | Lesson list, workspace, and answer checking |
| `sqlplayground/settings.py` | Production and local settings |
| `sqlplayground/settings_test.py` | In-memory test database |
| `sqlplayground/urls.py` | Root routes and error handlers |
| `static/css/style.css` | Visual design and responsive rules |
| `static/js/site.js` | Theme, menu, editor, tabs, and search behavior |
| `templates/` | All page templates and partials |
| `docs/` | Project PDFs and this SDD source |

## Notes for the final PDF

- Replace the deployment link placeholder after the live site is available.
- The test result in section 7.3 comes from the final local run on December 8,
  2026.
- Add screenshots of the learner dashboard, lesson workspace, sandbox, saved
  query page, administrator dashboard, and mobile layout.
- Confirm the final data dictionary against the production database.
- Add the final live URL and repository URL on the cover page.
- Do not claim row-level security if the policies remain disabled.
