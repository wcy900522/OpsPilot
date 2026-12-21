// Use flexible widths for text and bounded widths for compact values and actions.
export const listColumns = {
  name: { minWidth: 240, showOverflowTooltip: true },
  key: { minWidth: 190, showOverflowTooltip: true },
  status: { width: 120 },
  statusWide: { width: 148 },
  date: { width: 180, showOverflowTooltip: true },
  location: { minWidth: 170, showOverflowTooltip: true },
  person: { minWidth: 160, showOverflowTooltip: true },
  quantity: { width: 112 },
  action: { width: 180, align: 'left', className: 'list-action-column', labelClassName: 'list-action-column' },
  actionWide: { width: 200, align: 'left', className: 'list-action-column', labelClassName: 'list-action-column' },
}
