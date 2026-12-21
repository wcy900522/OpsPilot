"""Idempotent template initialization; never overwrites edited templates."""
from sqlalchemy import select
from app.models.knowledge import KnowledgeTemplate
TEMPLATES = {
    'deployment': ('部署手册', ['系统概述','适用环境','部署依赖','前置检查','部署步骤','验证步骤','回退方案','注意事项','责任与待办','核验与复核期限']),
    'incident': ('故障处理', ['故障现象','影响范围','告警特征','排查步骤','处理方案','验证方法','风险事项','升级处理机制']),
    'change': ('变更方案', ['变更背景与目标','变更范围','风险评估','前置检查','实施步骤','验证标准','回退条件','回退步骤']),
    'postmortem': ('故障复盘', ['故障概述','影响范围','事件时间线','根因分析','应急处理','改进措施','责任人与完成期限','复盘结论']),
}

def seed_templates(db):
    for code, (name, sections) in TEMPLATES.items():
        if not db.scalar(select(KnowledgeTemplate.id).where(KnowledgeTemplate.code == code)):
            markdown='\n\n'.join(f'## {section}\n' for section in sections)+'\n'
            if code=='deployment':
                markdown=markdown.replace(
                    '## 责任与待办\n\n\n## 核验与复核期限\n\n',
                    '## 责任与待办\n\n- 负责人：待指定\n- 待办事项：无；如有，请逐项填写负责人和完成期限\n\n'
                    '## 核验与复核期限\n\n- 最后核验日期：待填写（YYYY-MM-DD）\n- 复核期限：待填写（YYYY-MM-DD）\n\n',
                )
            db.add(KnowledgeTemplate(code=code, name=name, document_type=code, builtin=True,
                markdown=markdown, revision=1))
    db.flush()
