"""Portable inverted-index adapter. Chinese substrings and technical literals.

Posting intersection narrows candidates, normalized phrase verification removes
n-gram false positives. Scope/status predicates are passed into SQL before count,
rank, pagination or snippet extraction. Only published content is indexed.
"""
from collections import Counter
import re
import unicodedata
from sqlalchemy import delete, func, select
from app.models.knowledge import KnowledgeSearchPosting as Posting


def normalize(value):
    return unicodedata.normalize('NFKC', value or '').casefold()


def tokens(value):
    value = normalize(value)
    result = Counter()
    for run in re.findall(r'[\u3400-\u9fff]+|[a-z0-9][a-z0-9_.:/@+\-]*', value):
        if '\u3400' <= run[0] <= '\u9fff':
            result.update(run)
            result.update(run[i:i+2] for i in range(len(run)-1))
        else:
            # Full literal (IPs, domains, error codes, paths) and components.
            result.update([run[:160]])
            result.update(re.findall(r'[a-z0-9]+(?:\.[a-z0-9-]+)+', run))
            result.update(part for part in re.split(r'[^a-z0-9]+', run) if part and part != run)
    return result


class DatabaseKnowledgeSearch:
    name = 'database-ngram-v1'

    @staticmethod
    def replace(db, document):
        db.execute(delete(Posting).where(Posting.document_id == document.id))
        if document.status != 'published':
            return
        weights = tokens(document.markdown)
        for key, count in tokens(document.title).items():
            weights[key] += count * 5
        # One row per unique token, bounded by the document size cap.
        db.execute(Posting.__table__.insert(), [
            {'document_id': document.id, 'token': key, 'weight': min(value, 100)}
            for key, value in weights.items()
        ]) if weights else None

    @staticmethod
    def ranked(query):
        keys = sorted(tokens(query))
        if not keys:
            return None
        return (select(Posting.document_id, func.sum(Posting.weight).label('rank'))
                .where(Posting.token.in_(keys)).group_by(Posting.document_id)
                .having(func.count(Posting.token) == len(keys)).subquery())

    @staticmethod
    def snippet(markdown, query=''):
        content = re.sub(r'!?\[([^\]]*)\]\([^)]*\)', r'\1', markdown or '')
        content = re.sub(r'(?m)^\s*(```|~~~).*$', '', content)
        content = re.sub(r'(?m)^\s{0,3}#{1,6}\s+', '', content)
        content = re.sub(r'[*_`>|]', ' ', content)
        content = re.sub(r'\s+', ' ', content)
        terms = re.findall(r'[\u3400-\u9fff]+|[a-z0-9][a-z0-9_.:/@+\-]*', normalize(query))
        position = next((normalize(content).find(term) for term in terms if term in normalize(content)), 0)
        start = max(0, position-60)
        return ('…' if start else '') + content[start:start+260] + ('…' if len(content)>start+260 else '')
