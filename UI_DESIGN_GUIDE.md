# MPC Enrollment System — UI Design Guide

This guide defines the shared presentation rules for Student, Admin, Registrar, and Program Chair screens. It is a UI-only standard: it must not change enrollment rules, database operations, role permissions, or workflow transitions.

## Shared visual system

- **Primary brand:** deep plum/purple for the sidebar, headings, and secondary actions.
- **Accent:** gold for the active navigation item and the single most important action on a page.
- **Page background:** soft off-white/lavender; content panels use white surfaces and subtle borders.
- **Typography:** Segoe UI throughout the dashboard shells and page builders.
- **Layout:** consistent 250 px sidebar, 1366 × 820 preferred window, 1100 × 700 minimum window, and scrollable content where pages can exceed the available height.
- **Spacing:** align page titles, subtitles, cards, tables, and action rows to a shared left edge. Use consistent card radius and button height.

## Button hierarchy

| Priority | Visual treatment | Typical actions |
|---|---|---|
| Primary | Gold | Submit, Save, Create, Approve, Verify, Release, Continue |
| Secondary | Purple | Edit, Assign, Manage, Open, important follow-up actions |
| Neutral | Light surface | Back, Cancel, Close, Refresh, Search, View, Preview, Print, Export |
| Destructive | Red | Delete, Reject, Drop, Remove, Withdraw, Suspend, Deactivate |
| Navigation | White on plum; selected item gold | Dashboard sections and role-specific navigation |

### Placement rules

1. Use **one prominent primary action** per form or page section whenever practical.
2. Put the primary action at the end of the workflow, normally on the right side of the action row.
3. Keep Cancel or Back visually quieter and before the primary action.
4. Keep destructive actions separate from Save/Submit. Destructive actions require a confirmation step and must never look like the default next step.
5. In row-level management actions, prefer **View → Edit → Delete**; separate Delete from the routine actions.
6. Do not make every button gold. Gold should make the next important action immediately recognizable.
7. Sidebar buttons are navigation, not page actions. Keep their style consistent and show exactly one active page at a time.

## Role-based navigation order

- **Student:** Dashboard → My Profile → Enrollment → My Documents → My EAF → My Curriculum. Account actions stay at the bottom.
- **Admin:** Dashboard → Students → Student Lifecycle → Document Requirements → Staff Accounts → Reports → Enrollment Control. Admin-only items remain hidden from Registrar.
- **Registrar:** Dashboard → Enrollment Requests → Document Verification → Previous Grades Queue → EAF Processing. Registrar-only processing items remain hidden from Admin.
- **Program Chair:** Dashboard → Student List → Enrollment Verification → Subject Selection → Enrollment Records → Section Management.

## Safe implementation rules

- Keep command callbacks, backend calls, validation, data queries, access checks, and workflow status transitions unchanged during a visual-only revision.
- Do not remove confirmation dialogs from destructive actions.
- Keep status meaning clear with text labels; color must not be the only indicator.
- Do not put database files, student records, or uploaded documents in Git.
- Do not add image assets unless specifically requested.

## Verification checklist

- Launch and inspect each role dashboard at the preferred size and the minimum supported size.
- Confirm that every sidebar button opens the same page/window as before and the active item is highlighted correctly.
- Check that long pages can scroll and important controls are not clipped.
- Check primary, secondary, neutral, and destructive buttons in dialogs, queues, forms, and table rows.
- Verify that Admin and Registrar still see only their allowed navigation items.
- Run Python syntax compilation and the existing regression test suite before merging.
