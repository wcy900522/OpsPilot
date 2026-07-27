# OpsPilot Obsidian Control Design System

## Direction

OpsPilot is an operational multi-cloud console. The UI uses a neutral
obsidian base, titanium text hierarchy, and a single glacier-cyan interaction
accent. Semantic success, warning, and danger colors are reserved for state.

The interface is intentionally dense and quiet: continuous workbench layout,
compact command bars, stable metric rails, 48-52px table rows, and minimal
motion. Content sections should not be wrapped in decorative nested cards.

## Tokens

- App background: `#080a0f`
- Primary surface: `#0e131b`
- Raised surface: `#131a24`
- Interaction accent: `#4dcbff`
- Primary text: `#f3f6fa`
- Secondary text: `#aab4c3`
- Muted text: `#707b8c`
- Card and panel radius: `8px`
- Button and input radius: `6px`
- Status badge radius: pill
- Standard page gap: `16px`

All product UI must use the variables in `src/styles/index.css`. Hard-coded
colors are limited to vendor marks, chart series, terminal emulation, and
provider-specific brand states.

## Layout

- Sidebar and header form one continuous shell separated by 1px dividers.
- Desktop sidebar: 232px; compact sidebar: 64px.
- Header: 64px.
- Page padding: 24px desktop, 16px compact.
- The sidebar collapses visually below 980px.
- Page headers are unframed command headers with a bottom divider.

## Shared Components

- `PageHeader`: page title, context, and primary commands.
- `MetricRail`: compact operational metrics with optional filter actions.
- `DashboardCard`: data panel with a restrained header.
- `StatisticCard`: clickable KPI tile with a stable footprint.
- `StatusTag`: semantic state badge; pulse is limited to active execution.
- `TableActions`: one primary action plus an overflow menu.
- `GlassCard`: standard panel. Glass mode is only for actual overlays.

## Data Surfaces

- Prefer one table panel over a card containing another card.
- Keep headers sticky where the table has a constrained height.
- Use Chinese resource names as primary labels and provider/resource codes as
  small mono secondary labels.
- Long error messages open in a drawer and never expand table rows.
- Empty, loading, error, and disabled states must preserve final dimensions.

## Motion

- Fast interaction: 150ms.
- Normal transition: 180ms.
- Route transition: 240ms maximum.
- Cards do not float on hover. Use border and surface changes.
- Respect `prefers-reduced-motion`.

## Verification

Before release:

1. Run `npm run build`.
2. Check 1440px, 1280px, 980px, 760px, and 390px layouts.
3. Confirm no labels, status badges, or table actions overlap.
4. Confirm primary text meets WCAG AA contrast.
5. Confirm dialogs and drawers remain inside the viewport.
