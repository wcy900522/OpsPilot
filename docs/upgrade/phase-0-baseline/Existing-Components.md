# 组件与复用边界

`frontend/src/components/common/`：PageHeader、StatisticCard、StatusTag、ListWorkbench、ListFilterBar、ListPagination、TableActions、RecordDrawer、QueryFeedback、ListEmptyState 已存在。后三类查询反馈不可代替授权或服务器分页。大量组件尚未被原仓库 HEAD 跟踪，不能批量纳入升级提交。

`components/BaseChart.vue` 已有 ResizeObserver、帧合并和卸载 dispose；不重新实现实例生命周期。`composables/usePageQuery.js` 的回调向页面提供过期请求判断。`useUiPreferences.ts` 已有 work/demo/reduced 与系统减弱动效；不引入新的偏好存储。
