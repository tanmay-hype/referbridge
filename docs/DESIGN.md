# Design system

The initial landing page uses a calm, high-contrast palette and responsive
layout. Product UI should preserve keyboard access, semantic structure,
visible focus, reduced-motion preferences, and readable contrast. Use shared
tokens in `frontend/src/styles/tokens.css` as the component system is added.

Current accessibility baseline: English document language, semantic main/nav
landmarks, labeled form controls, visible keyboard focus, skip links on app/auth
layouts, live status/error feedback, and reduced-motion handling. English is
the only shipped locale. Dates and times use browser locale formatting; new
copy must avoid embedding locale-specific date, number, or currency formats.
Before release, run a WCAG 2.2 AA review with keyboard-only navigation, screen
reader checks, zoom/reflow, contrast measurements, and automated accessibility
scanning on the production build. These checks are a release gate, not a claim
of certification.
