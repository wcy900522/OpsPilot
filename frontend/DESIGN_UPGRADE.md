# InfraControlHub（ICH）深色运营工作台设计规范

## Direction

InfraControlHub is a Unified Cloud & Infrastructure Operations Platform. The UI
retains the approved dark direction: layered blue-black surfaces, readable cool
text, glacier-cyan actions, and restrained mint signals. Multiseries charts use
stable category colors; success, warning, and danger states also have explicit
text labels. Earlier white and blue-gray concepts are not implementation targets.

The interface is intentionally dense and quiet: continuous workbench layout,
compact command bars, stable metric rails, 48-52px table rows, and minimal
motion. Content sections should not be wrapped in decorative nested cards.

## Tokens

- App background: `#080d14`
- Primary surface: `#0e1824`
- Raised surface: `#142232`
- Overlay surface: `#132a3b`
- Interaction accent: `#36b7e8`; links: `#65cefa`
- Primary button text: `#082334`
- Primary text: `#e8eff7`
- Secondary text: `#a5b5c8`
- Muted text: `#96a9bf`
- Card and panel radius: `4px`; raised controls: `8px`
- Button and input radius: `6px`
- Status badge radius: pill
- Standard page gap: `16px`

The source of truth is `src/styles/tokens.css`, imported by `src/styles/index.css`.
All product UI must use these variables. Hard-coded
colors are limited to vendor marks, chart series, terminal emulation, and
provider-specific brand states.

## Layout

- Sidebar and header form one continuous shell separated by 1px dividers.
- Desktop sidebar: 224px; compact sidebar: 64px.
- Header: 56px.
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
- `ListWorkbench`: management page title, commands, filter strip, result scope,
  last successful read time, error feedback, table, and footer.
- `ListEmptyState`: distinct loading, empty result, filtered empty result, and
  failure messages, with reset/retry actions.
- `ListPagination`: compact pagination below 760px; page size changes reset to
  the first page.
- `RecordDrawer`: structured record fields, full error reason, and optional raw
  JSON disclosure; fits phone viewports.

List pages use `useListQuery` to discard superseded responses, reset pagination
when filters change, and keep failed/unauthorized queries distinct from real
zero results. Page-local counts must be labeled as such. A provider without a
connection-check timestamp is unchecked rather than healthy. Detail requests
for a previous application cannot populate the current application's drawer.

## Data Surfaces

- Prefer one table panel over a card containing another card.
- Keep headers sticky where the table has a constrained height.
- Use Chinese resource names as primary labels and provider/resource codes as
  small mono secondary labels.
- Long error messages open in a drawer and never expand table rows.
- Empty, loading, error, and disabled states must preserve final dimensions.

## Motion

- Global modes: work (default), demo, reduced; preference persists locally.
- System reduced motion and hidden browser tabs stop decorative motion.
- Topology light flows and orbit rotation belong to demo mode. They represent
  logical relationships, not measured network traffic.
- Fast interaction: 150ms.
- Normal transition: 180ms.
- Route transition: 240ms maximum.
- Cards do not float on hover. Use border and surface changes.
- Respect `prefers-reduced-motion`.

## Dashboard states

- Eight core metrics precede the activity trend and priority actions. Topology
  and service health follow; task outcomes and events form the analysis layer.
- Use eight metric columns above 1650px, four at intermediate widths, and two
  on phones. At 1440px the activity trend and priorities remain side by side.
- Zero completed tasks retain actual zero lines and show an inapplicable success
  rate (`—`). Unknown, partial, failed, expired, and unconfigured data have
  distinct labels; missing data must not become a healthy zero.
- Task success rate uses completed, classified tasks by completion time. It is
  not system availability and is hidden when the source is incomplete.
- Operations, governance, event, and abnormal-trend observations expire after
  three minutes. Service and task snapshots use their own `expires_at`.
- Service status, metric cards, topology nodes, and priority counts use the same
  freshness rules. An updated summary cannot make an expired cluster probe valid.
- Failed event requests preserve historical samples with a notice. Newly arriving
  events wait for the user's explicit load action rather than moving the list.
- Event source colors remain fixed when a category disappears. Unknown sources
  are grouped as “其他” so the legend accounts for the full sample.

## Verification

Before release:

1. Run `npm run build`.
2. Check 1440px, 1280px, 980px, 760px, and 390px layouts.
3. Confirm no labels, status badges, or table actions overlap.
4. Confirm primary text meets WCAG AA contrast.
5. Confirm dialogs and drawers remain inside the viewport.
