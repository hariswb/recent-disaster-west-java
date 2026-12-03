# Design direction: Kebencanaan Jawa Barat

Reading this as: a public-service incident monitor for people in West Java (journalists,
officials, residents, psychosocial responders), mostly read on phones, in a calm civic style.

Dial: ENERGY 1 / RHYTHM 1 / MOTION 1

- **Energy 1.** The subject is death, injury and loss. The page reports; it does not perform.
  No hero art, no gradients beyond the header band, no decoration that competes with a number.
- **Rhythm 1.** Uniform sections are deliberate: readers come back daily and should find each
  thing where it was yesterday. Variety comes from the content (a chart, a table, a list), not
  from layout tricks.
- **Motion 1.** Hover and focus states, the fold chevron turning. Nothing loops, nothing
  animates on scroll. Smooth scrolling only when the reader asked to jump, and never under
  `prefers-reduced-motion`.

## Choices and their reasons

- **Type.** Atkinson Hyperlegible Next for body text: designed for low-vision readers, and
  numbers that cannot be mistaken (1/l/I, 0/O) matter here. Plus Jakarta Sans for headings and
  counts, for weight contrast against the body.
- **Colour.** One accent (teal, `--accent`) for links and actions. The six topic colours
  (`--l-*`) are a data encoding, not decoration: each marks a psychosocial topic, the same way
  on the map, the chips, the charts and the case rows, and they were checked for colour-vision
  separation. Nothing else gets a colour.
- **Numbers.** Show counts readers can trust over sums that look precise. A figure on screen
  is one the archive can back with its reports; empty is better than invented.
- **Lists.** One case list component everywhere (harian, topik, semua kasus, rekap). Cases are
  grouped by impact tier so the reader sees why a case is on top; a merged story is one row.
- **Sensitive topics.** Violence pages carry a content note and a support line; survivors are
  never named; images and analytics use the topic, not the headline.
- **Themes.** Light by default, following the OS; a working dark theme behind the toggle.
- **Targets and focus.** Controls are at least 44px tall; every control shows a focus ring.

## Delivery

Before shipping UI work, run the anti-slop Delivery Gate
(https://github.com/miqdadbadjuber/anti-slop) and record the click-through at phone and
desktop width, in both themes.
