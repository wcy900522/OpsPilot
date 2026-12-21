"""Private local attachment storage. No public static mount or client paths."""
from io import BytesIO
from pathlib import Path
import hashlib
import os
import re
import shutil
from uuid import uuid4
from sqlalchemy import func, select, text
from app.core.config import settings
from app.core.exceptions import NotFoundError, ValidationError, ConflictError
from app.models.knowledge import KnowledgeAttachment as Attachment, KnowledgeVersionAttachment as Ref, KnowledgeDocumentVersion as Version
from app.services.knowledge.service import ATTACHMENT_PATTERN, fields

ATTACHMENT_SNAPSHOT_LOCK_NAMESPACE = 1262695234
ATTACHMENT_SNAPSHOT_LOCK_ID = 1


def lock_attachment_snapshot(db):
    """Serialize file mutations with PostgreSQL backup snapshots."""
    if db.get_bind().dialect.name == 'postgresql':
        db.execute(text('SELECT pg_advisory_xact_lock(:namespace, :lock_id)'), {
            'namespace': ATTACHMENT_SNAPSHOT_LOCK_NAMESPACE,
            'lock_id': ATTACHMENT_SNAPSHOT_LOCK_ID,
        })


def root():
    directory=Path(settings.knowledge_storage_dir).resolve()
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    return directory


def path_for(aid):
    if not re.fullmatch('[a-f0-9]{32}',aid): raise NotFoundError('附件不存在')
    path=root()/aid
    if path.is_symlink(): raise NotFoundError('附件不可用')
    return path


def inspect_bytes(data,extension):
    if not data: raise ValidationError('不能上传空附件')
    if extension in ('png','jpg','jpeg','webp'):
        from PIL import Image, UnidentifiedImageError
        try:
            with Image.open(BytesIO(data)) as image:
                if image.width*image.height>20000000: raise ValidationError('图片最多 2000 万像素')
                expected={'png':'PNG','jpg':'JPEG','jpeg':'JPEG','webp':'WEBP'}[extension]
                if image.format != expected: raise ValidationError('图片格式与扩展名不符')
                image.verify()
            with Image.open(BytesIO(data)) as image:
                image.load()
                output=BytesIO()
                # Re-encode strips metadata, appended payloads and polyglots.
                image.save(output,format=expected)
                return output.getvalue(), {'PNG':'image/png','JPEG':'image/jpeg','WEBP':'image/webp'}[expected]
        except (UnidentifiedImageError,OSError,ValueError,Image.DecompressionBombError) as exc:
            raise ValidationError('图片损坏或格式不支持') from exc
    if extension=='pdf':
        if not data.startswith(b'%PDF-') or b'%%EOF' not in data[-2048:]: raise ValidationError('PDF 文件签名无效')
        if re.search(rb'/(JavaScript|JS|Launch|EmbeddedFile|OpenAction|AA)\b',data): raise ValidationError('不允许 PDF 活动内容或嵌入文件')
        return data,'application/pdf'
    try: text=data.decode('utf-8')
    except UnicodeError as exc: raise ValidationError('文本附件必须为 UTF-8') from exc
    if '\x00' in text or re.search(r'<\s*(script|html|svg|iframe)\b',text,re.I): raise ValidationError('不允许可执行 HTML/SVG 附件')
    return data,'text/plain; charset=utf-8'


def upload(service,did,upload_file):
    service.document(did,'editor','write',lock=True)
    lock_attachment_snapshot(service.db)
    count=service.db.scalar(select(func.count()).select_from(Attachment).where(Attachment.document_id == did))
    if count>=settings.knowledge_max_attachments_per_document: raise ValidationError('附件数量已达上限')
    filename=upload_file.filename or ''
    if not filename or len(filename)>240 or any(c in filename for c in '/\\\r\n\x00') or filename in ('.','..'):
        raise ValidationError('附件文件名无效')
    extension=filename.rsplit('.',1)[-1].lower()
    if extension not in settings.knowledge_allowed_extensions.split(','): raise ValidationError('此文件类型不允许上传')
    if extension not in {'png','jpg','jpeg','webp','pdf','txt','md','csv','log','json','yaml','yml'}: raise ValidationError('此类型尚未配置安全校验器')
    data=upload_file.file.read(settings.knowledge_max_attachment_bytes+1)
    if len(data)>settings.knowledge_max_attachment_bytes: raise ValidationError('附件超过大小限制')
    data,mime=inspect_bytes(data,extension)
    if len(data)>settings.knowledge_max_attachment_bytes: raise ValidationError('解码后的附件超过大小限制')
    aid=uuid4().hex; path=path_for(aid)
    descriptor=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(descriptor,'wb') as handle:
            handle.write(data); handle.flush(); os.fsync(handle.fileno())
        attachment=Attachment(id=aid,document_id=did,filename=filename,content_type=mime,size=len(data),digest=hashlib.sha256(data).hexdigest(),created_by=service.user.id)
        service.db.add(attachment); service.db.commit()
    except Exception:
        path.unlink(missing_ok=True); raise
    return {**fields(attachment,'id filename content_type size'), 'url':f'/api/knowledge/attachments/{aid}'}


def authorized_file(service,aid,version=None,draft=False):
    attachment=service.db.get(Attachment,aid)
    if not attachment: raise NotFoundError('附件不存在或无权访问')
    doc=service.document(attachment.document_id,'editor' if draft else 'reader','write' if draft else None)
    if not draft:
        ref=service.db.scalar(select(Ref.attachment_id).join(Version,Version.id==Ref.version_id).where(Ref.attachment_id==aid,Version.document_id==doc.id,Version.number==(version or doc.published_version)))
        if not ref: raise NotFoundError('附件未包含在当前可读版本')
    path=path_for(aid)
    if not path.is_file(): raise NotFoundError('附件文件不可用，请联系管理员恢复备份')
    return attachment,path


def delete_attachment(service,did,aid):
    service.document(did,'editor','write',lock=True)
    attachment=service.db.get(Attachment,aid)
    if not attachment or attachment.document_id != did: raise NotFoundError('附件不存在')
    if service.db.scalar(select(Ref.attachment_id).where(Ref.attachment_id==aid).limit(1)):
        raise ConflictError('历史发布版本正在引用该附件，不能删除')
    from app.models.knowledge import KnowledgeDraft
    draft=service.db.get(KnowledgeDraft,did)
    if draft and aid in ATTACHMENT_PATTERN.findall(draft.markdown): raise ConflictError('请先移除草稿中的附件引用')
    service.db.delete(attachment); service.db.commit()
    # Delayed GC only: leave bytes for retained backup and interrupted requests.


def clone_attachments(service,source,destination,markdown):
    lock_attachment_snapshot(service.db)
    for aid in set(ATTACHMENT_PATTERN.findall(markdown)):
        attachment=service.db.get(Attachment,aid)
        if not attachment or attachment.document_id!=source.id: raise ValidationError('原文附件不完整')
        original=path_for(aid)
        if not original.is_file(): raise NotFoundError('原文附件文件缺失')
        new_id=uuid4().hex; dest=path_for(new_id)
        shutil.copyfile(original,dest); dest.chmod(0o600)
        service.db.add(Attachment(id=new_id,document_id=destination.id,filename=attachment.filename,
            content_type=attachment.content_type,size=attachment.size,digest=attachment.digest,created_by=service.user.id))
        markdown=markdown.replace(f'/api/knowledge/attachments/{aid}',f'/api/knowledge/attachments/{new_id}')
    return markdown
