# 设计系统基线

`styles/tokens.css` 定义表面、文字、状态、间距、按钮半径与动效原始值；`styles/semantic-colors.css` 映射至 Element 状态。`StatusTag.vue` 前景使用 token，背景/边框仍独立指定 RGBA；`active` 用于正常账号，不适用于活动告警。需要按实体语义解释，不要更改所有 `active` 的含义。

标题、表面和控件沿用 ICH 正式品牌、Vue 和 Element，不引入第二套框架。验证文字而非仅测颜色；验证键盘焦点、暗色对比、375px 与横屏、系统 reduce 覆盖 demo。布局侧栏 980px 断点与登录卡 820px 断点处理不同任务，不能统一替换。
