# Lift Intelligence — DESIGN.md

**Revision:** Semantic V7 · aligned with `Lift-Intelligence.html`.

**Direction: Apple Health × premium AI fitness editorial.**

This is a performance report, not a dashboard, not an Apple clone, and not a collection of widgets. The original Coach’s Final Verdict establishes the editorial typography, deliberate negative space, and premium tone. Apple’s Human Interface Guidelines establish the layout, color, chart and interaction principles. The report's own data remains the source of truth.

## 1. Composition: content first

Use one continuous canvas with a maximum report width of 720px. Align headings, metrics, charts, and text to a common leading edge. Only the final verdict conclusions use filled cards, because they are independent editorial takeaways. Never put a card inside another card. Do not wrap a chart, metric, analysis paragraph, or icon in a decorative container. Do not duplicate a title with a heading icon and another title inside the same group.

- Header: three-bar blue chart mark, brand name, subtitle, version and icon-only appearance control. No navigation bar masquerading as an analytics dashboard.
- Hero: centered workout name and date on separate lines. Center the Performance change. heading, signed performance value, zero-centered gauge and baseline description. The Performance change. heading uses the exact same typography as Executive Intelligence. Center Training workload. and its three unboxed metrics beneath a quiet divider.
- Executive intelligence: three aligned counts, one segmented distribution strip, one performance highlight separated by a hairline. No individual KPI tiles.
- Muscle distribution: a single annotated donut (viewBox 360×285, r 75, stroke 31 / 37 selected, round caps, 5-unit gaps) with total working sets in the center and each muscle name + percentage labeled directly outside via thin connectors in the segment color. No separate legend, card, radar or history chart in this section. Blue shades #0065D1, #007AFF, #559CF0, #8EB7E9, #ADB7C7 describe categories, never performance. Selecting a segment or its label enlarges that segment, dims the rest (0.25 / labels 0.45) and shows its sets in the center; selecting again resets. The five-muscle 3/3/2/2/2 reference uses fixed label coordinates; other workouts compute midpoint connectors with per-side collision spacing, and muscles with 0 sets are listed under the chart.
- Heart rate: open plot, summary metrics in a two-column grid without boxes, a separate range chart and inline analysis. Use numbered exercise jump controls instead of repeated thumbnails on the timeline; preserve exercise names and selection behavior.
- Exercise intelligence: a continuous list of exercise groups separated by hairlines, one thumbnail when useful, exercise name, three unboxed metrics, set comparison bars and concise analysis. Do not place icons beside the analysis headings. Use thick bars clearly labeled Prior and Now. Prior is always gray. Now is blue when reps went up, red when they went down, and gray when they matched or have no comparable prior set. Remove the global Previous / maintained, Improved, Lower, Unmatched legend from Exercise Intelligence. The exercise-level signed delta keeps its green/red text.
- Exercise position: right-aligned beside the exercise identity, with no card, border, icon or arrow. Four elements only: the muted "Exercise position" label, the current ordinal ("2nd"), one segment per exercise in the workout with the current segment Apple Blue and the rest neutral gray, and "Previously 4th" or "No previous comparison". Never show fractions like 2/5. Positions come from the Hevy Web set completion times (the official API index is only the routine order); the previous one comes from the completion times in the saved capture of the same comparison workout, even when they were entered after the session, and without one the label reads "No previous comparison". A position change is context, not a judgment, so it never uses green or red. The identity subtitle shows only the muscle, without equipment and without a dot separator.
- Progressive overload: open diverging chart, inline interpretation and chronological charts with consistent styling. No individual chart frames or insight cards.
- Final verdict: preserve the original animated orb and three simple editorial cards, with no nested boxes. Reserve the orb as the only decorative animated element. Preserve the closing motto.
- Verdict icons: every conclusion carries one 30px outline SVG (24×24 viewBox, 1.65 stroke, `currentColor`) above its title. Use an icon only on verdict cards, never in analytical headings. Its color comes from the icon's meaning, never from the card's position:

  | Meaning | Color | Icons |
  |---|---|---|
  | Gain or verified win | Positive green | trending-up, arrow-up-right, trophy, medal, check-circle, shield-check, target, mountain, sparkles |
  | Matched decline | Negative red | trending-down |
  | Cardiac observation | Health pink | heart-pulse, heart, activity, wave |
  | Progress spread out or held steady | Verdict gold | layers, balance, network, repeat, list-check |
  | Still uncertain, keep watching | Secondary gray | eye, search, scan, microscope, flask, lightbulb, compass, focus, crosshair, flag, map-pin, book-open, neural-brain |
  | Plain session fact | Interactive blue | timer, calendar, gauge, chart-bars, chart-line, dumbbell, leaf |

  The mapping lives in `verdictTone` (frontend/src/model.ts) and `VERDICT_ICON_TONES` (fitness_agent/coach/schema.py).

Use spacing rather than repeated outlines. Major sections: 48–56px vertical spacing (45px on mobile). Subsections: 24–32px. Labels and related data: 6–12px. Paragraph line height: 1.55–1.6. Desktop horizontal padding 32px, mobile padding 22px (15px at 360px or narrower). Verdict cards: 22px radius, 24–26px padding, 12px gaps; 18px radius on mobile. No shadows, glass backgrounds, oversized decorative pills or gradients on cards. The preserved verdict orb is the only decorative artwork. A restrained area fill in a chart is allowed for data emphasis.

## 2. Identity palette

One signature blue, two status hues, one dedicated Health hue, and neutral surfaces. These are custom web design tokens, not a claim that Apple mandates these exact values. Never introduce a new hue for a metric, muscle group, exercise or chart. Use blue for neutral quantitative data, Health pink/red for physiological data, and signed status colors only where a comparison genuinely indicates a change. Use text and signed values alongside status colors. The orb's existing artwork is a deliberate exception to the chart palette.

| Token | Light | Dark | Use |
|---|---|---|---|
| Canvas | `#F5F5F7` | `#101012` | Continuous report background |
| Surface | `#FFFFFF` | `#202023` | Final verdict cards only |
| Primary text | `#1D1D1F` | `#F5F5F7` | Headlines, data values, labels |
| Secondary text | `#65656C` | `#A6A6AE` | Context, units, axis labels |
| Divider | `#DCDCE1` | `#343438` | Quiet group separators |
| Accent / Apple Blue | `#007AFF` | `#0A84FF` | Data marks, selection, brand and logo |
| Interactive text | `#0064D1` | `#64AAFF` | Links and interactive labels |
| Positive marks | `#34C759` | `#30D158` | Positive matched performance changes |
| Positive text | `#247B3B` | `#30D158` | Signed positive deltas |
| Negative marks | `#FF3B30` | `#FF453A` | Negative matched performance changes |
| Negative text | `#C52C24` | `#FF6961` | Signed negative deltas |
| Health marks | `#FF2D55` | `#FF375F` | Heart rate, cardiovascular charts |
| Health text | `#C91C43` | `#FF6483` | BPM and calorie readings |
| Historical / Neutral | `#95959D` | `#777780` | Prior results, maintained values, historical marks |
| Track | `#E2E2E7` | `#333338` | Unfilled data rails |
| Control | `#E8E8ED` | `#26262A` | Segmented control background |

Never use the entire iOS system-color collection as a categorical palette. Health pink/red identifies physiological measurements, not a warning or a judgment of health. Use this hue consistently for the heart-rate trace, area, cursor, interval marks and summary values including calories. Duration, reps and volume trends use blue. Historical and maintained values use neutral gray. In Exercise Intelligence, Prior bars are gray and Now bars are blue for more reps, red for fewer and gray for the same or unmatched; show “No match” instead of inventing a prior value. Light is the initial theme, unless the user previously selected dark. Persist that selection locally. Use signed numbers and direct labels rather than color alone.

## 3. Brand mark and appearance control

The approved logo is a flat, monochromatic three-bar chart. Bars are thick, rounded, baseline-aligned and deliberately unequal: short, tall, medium (left to right). No enclosing tile, background, outline, gradient or shadow. Use the theme-aware accent color via `currentColor`.

```svg
<svg viewBox="0 0 40 40" fill="currentColor" aria-hidden="true">
  <rect x="4" y="24" width="9" height="12" rx="3"/>
  <rect x="15.5" y="4" width="9" height="32" rx="3"/>
  <rect x="27" y="15" width="9" height="21" rx="3"/>
</svg>
```

Render the header mark at 38 × 38px, alongside the existing LIFT INTELLIGENCE wordmark and SCIENCE-BASED BODYBUILDING subtitle. The appearance button uses an outline moon in light mode (switch to dark), and an outline sun in dark mode (switch to light). Use a 24px glyph in a transparent, borderless 44 × 44px circular hit target, with a subtle neutral hover surface, keyboard focus, accessible action label and tooltip. Never display Light theme or Dark theme as visible button text.

## 4. Typography

Use the system stack (`-apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", Arial, sans-serif`). Never distribute Apple's proprietary fonts. Use native system font fallback on non-Apple devices. Use tabular numerals and natural sentence case; do not use excessive uppercase labels. No icon before a title unless it materially improves recognition.

| Role | Size | Weight | Tracking |
|---|---|---|---|
| Workout title | 36–52px | 700 | -0.052em |
| Hero value | 68–92px | 700 | -0.06em |
| Section title | 27–36px | 700 | -0.045em |
| Subsection title | 18–23px | 600–650 | -0.03em |
| KPI | 20–34px | 650 | -0.045em |
| Analysis title | 15px | 650 | -0.012em |
| Analysis body | 14–15px | 400 | normal |
| Context / labels | 11–14px | 400–550 | normal |

The verdict title and motto retain their original centered editorial treatment. The workout title, date, performance panel and training workload panel are centered. Performance change. and Executive Intelligence share the section-title style (`clamp(27px, 5vw, 36px)`, weight 700, tracking -0.045em, line-height 1.12); only their alignment differs. Training workload. remains a smaller centered heading (18px, weight 600). Other analytical section headings are leading-aligned.

## 5. Chart language

Apple-inspired charts emphasize the marks, not the chart container. Use restrained neutral gridlines, clear values, and ample plot width. Never fabricate chart points, goals, baselines, scores, or units. Every percentage has a meaningful denominator; every comparison has a stated reference. Do not imply a goal with an Activity ring unless a real goal exists.

| Visualization | Specification |
|---|---|
| Performance change | Large signed number; zero-centered gauge with a subtle zero marker and signed axis. No goal ring. |
| Executive counts | One segmented strip; green/neutral/red, counts and labels visible. |
| Muscle distribution | Annotated blue donut, total sets in the center, direct external labels with connectors. Implemented in `frontend/src/MuscleDonut.tsx`. |
| Heart rate | Health pink/red trace and understated area fill in the same hue; true measured samples, pointer and keyboard cursor, numbered exercise markers, unobstructed chart labels. Summary metrics are open, unboxed and use Health text color. |
| Heart-rate windows | Horizontal interval and mean dot, Health pink/red accent, numeric endpoint/mean labels and session average reference. |
| Set comparison | Identical neutral gray for every bar, 18px thick with fully rounded ends; rows at least 28px high. No category legend. Direct Prior/Now labels, actual load and reps; missing comparison explicitly reads “No match”. Exercise-level signed delta uses green/red/gray. |
| Progressive overload | Diverging signed bars, green/red only for real changes, visible zero line and exact signed value. |
| Workout trends | One accent across volume, reps and duration; rounded zero-based columns for recorded sessions, selected value/date and range control. No invented intermediate points. |

Use the existing report data and original calculation logic. All historical comparisons keep their original period definitions and data limitations. A missing value is not a measured zero. Chart accessibility: descriptive labels, focusable controls, numeric values, and alternative text cues; honor reduced motion.

## 6. Implementation and review

- Separate content, analytical semantics, and design tokens. Do not change the report model to make a layout more attractive.
- Reuse existing chart controls, keyboard support, theme toggle, and animated verdict orb. Directly labeling muscle percentages replaces the need for hover to discover them.
- Maintain the original report's sample data, historical ranges, and explanatory analysis. Do not add new coaching claims.
- Verify 390px and 800px viewports in both themes. Check layout overflow, contrast, visible labels, frame sizing, chart interactions, and missing external thumbnail fallbacks.
- Acceptance: no nested cards anywhere; only independent verdict conclusions have a filled card surface; no decorative icons in analytical headings; only blue, green, performance red, Health pink/red and neutrals, excluding the preserved orb artwork. The design must still make sense in grayscale.

## Sources

- Apple HIG — Boxes: https://developer.apple.com/design/human-interface-guidelines/boxes
- Apple HIG — Layout: https://developer.apple.com/design/human-interface-guidelines/layout
- Apple HIG — Color: https://developer.apple.com/design/human-interface-guidelines/color
- Apple HIG — Charts: https://developer.apple.com/design/human-interface-guidelines/charts
- Apple HIG — Typography: https://developer.apple.com/design/human-interface-guidelines/typography
- Apple HIG — Icons: https://developer.apple.com/design/human-interface-guidelines/icons
- Apple WWDC26 — Communicate your brand identity on iOS: https://developer.apple.com/videos/play/wwdc2026/251/
