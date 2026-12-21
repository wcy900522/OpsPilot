"""Bound knowledge request bodies before multipart parsing or JSON decoding."""
from starlette.responses import JSONResponse
from app.core.config import settings


class KnowledgeBodyLimitMiddleware:
    def __init__(self,app):
        self.app=app

    async def __call__(self,scope,receive,send):
        path=scope.get('path','')
        if scope['type']!='http' or not path.startswith('/api/knowledge/') or scope.get('method') not in {'POST','PUT','PATCH','DELETE'}:
            return await self.app(scope,receive,send)
        is_upload=path.endswith('/attachments') and scope.get('method')=='POST'
        maximum=(settings.knowledge_max_attachment_bytes if is_upload else settings.knowledge_max_document_bytes)+65536
        headers=dict(scope.get('headers',[]))
        async def reject():
            await JSONResponse({'code':413,'message':'知识请求超过配置的大小上限','data':None},status_code=413)(scope,receive,send)
        try:
            if int(headers.get(b'content-length',b'0'))>maximum:return await reject()
        except ValueError:return await reject()
        chunks=[];size=0
        while True:
            message=await receive()
            if message['type']=='http.disconnect':return
            if message['type']!='http.request':continue
            chunk=message.get('body',b'');size+=len(chunk)
            if size>maximum:return await reject()
            chunks.append(chunk)
            if not message.get('more_body',False):break
        position=0
        async def replay():
            nonlocal position
            if position<len(chunks):
                body=chunks[position];position+=1
                return {'type':'http.request','body':body,'more_body':position<len(chunks)}
            return await receive()
        await self.app(scope,replay,send)
