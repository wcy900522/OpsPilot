"""Normalize saved official public catalog pages into reviewable provider datasets.

Use the capture names listed in SOURCES. Each input is a raw official response;
catalog imports never contact a vendor or use cloud credentials. Run with
`python -m scripts.build_public_cloud_catalog CAPTURE_DIR OUTPUT_DIR VERSION`.
"""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen

SOURCES = {
    "ali": ("https://www.aliyun.com/product/list", "product_listing"),
    "alimeta": ("https://api.aliyun.com/meta/v1/products.json", "api_metadata"),
    "tc": ("https://cloud.tencent.com/product/", "product_listing"),
    "hw": ("https://www.huaweicloud.com/product/", "product_listing"),
    "volc": ("https://www.volcengine.com/product/list", "product_listing"),
    "volcproducts": ("https://www.volcengine.com/api/ssr/prefetch", "product_listing"),
    "volcdoc": ("https://docs.volcengine.com/docs?lang=zh", "product_reference"),
    "bce": ("https://cloud.baidu.com/products/index.html", "product_listing"),
    "bcedoc": ("https://cloud.baidu.com/doc/index.html", "product_reference"),
    "jd": ("https://www.jdcloud.com/cn/productsoverview", "product_listing"),
    "jddoc": ("https://docs.jdcloud.com/cn/", "product_reference"),
    "ucl": ("https://m.ucloud.cn/mobile/product/menu.html", "product_listing"),
}
PROVIDERS = {
    "aliyun": ("ali", "alimeta"), "tencent": ("tc",), "huawei": ("hw",),
    "volcengine": ("volc", "volcproducts", "volcdoc"), "baidu": ("bce", "bcedoc"),
    "jdcloud": ("jd", "jddoc"), "ucloud": ("ucl",),
}
MINIMUM_ROWS = {"aliyun": 150, "tencent": 220, "huawei": 100, "volcengine": 80, "baidu": 150, "jdcloud": 130, "ucloud": 40}


class Node:
    def __init__(self, tag="", attributes=(), parent=None):
        self.tag = tag
        self.attributes = dict(attributes)
        self.parent = parent
        self.children = []

    def has(self, class_name):
        return class_name in (self.attributes.get("class") or "").split()

    def walk(self):
        yield self
        for child in self.children:
            if isinstance(child, Node):
                yield from child.walk()

    def ancestors(self):
        node = self.parent
        while node is not None:
            yield node
            node = node.parent

    def text(self):
        return "".join(child.text() if isinstance(child, Node) else child for child in self.children)

    def first(self, class_name):
        return next((node for node in self.walk() if node.has(class_name)), None)

    def direct_text(self):
        return clean("".join(child for child in self.children if isinstance(child, str)))


class DOM(HTMLParser):
    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self, html):
        super().__init__()
        self.root = self.current = Node()
        self.feed(html)

    def handle_starttag(self, tag, attributes):
        node = Node(tag, attributes, self.current)
        self.current.children.append(node)
        if tag not in self.VOID:
            self.current = node

    def handle_startendtag(self, tag, attributes):
        self.current.children.append(Node(tag, attributes, self.current))

    def handle_data(self, data):
        self.current.children.append(data)

    def handle_endtag(self, tag):
        for node in (self.current, *self.current.ancestors()):
            if node.tag == tag:
                self.current = node.parent
                break


def clean(value):
    return " ".join((value or "").split())


def name_key(value):
    return "".join(char for char in unicodedata.normalize("NFKC", value).casefold() if char.isalnum())


def url(key, link):
    if not link or link.strip().startswith(("#", "javascript:", "mailto:")):
        return None
    parts = urlsplit(urljoin(SOURCES[key][0], link.strip()))
    if parts.scheme != "https" or not parts.hostname:
        return None
    # retain functional query strings, remove presentation anchors and traffic attribution
    query = "&".join(piece for piece in parts.query.split("&") if piece and not piece.startswith(("from=", "spm=", "utm_")))
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path or "/", query, ""))


@dataclass
class ListedProduct:
    name: str
    group: str
    subgroup: str
    link: str | None


def card_rows(root, group_class, title_class, item_class, label_class, key, subgroup_class):
    for group in root.walk():
        if not group.has(group_class):
            continue
        title = clean(group.first(title_class).text())
        for item in group.walk():
            if not item.has(item_class):
                continue
            parent = next((n for n in item.ancestors() if n.has(subgroup_class)), None)
            subgroup = ""
            if parent:
                header = next((n for n in parent.children if isinstance(n, Node)
                               and (n.tag in {"h2","h3","h4","h5","b"} or "title" in n.attributes.get("class", ""))), None)
                subgroup = clean(header.text()) if header else ""
            label = item.first(label_class)
            if label:
                name = label.direct_text() or clean(label.text())
                if name:
                    yield ListedProduct(name, title, subgroup, url(key, item.attributes.get("href")))


def json_script(document, element_id):
    return json.loads(next(node.text() for node in DOM(document).root.walk() if node.attributes.get("id") == element_id))


def get_products(provider, raw):
    if provider == "aliyun":
        return list(card_rows(DOM(raw["ali"]).root, "info-item", "item-title", "info-citem", "citem-title", "ali", "item-snd-info"))
    if provider == "tencent":
        return list(card_rows(DOM(raw["tc"]).root, "proovr-collect__category", "proovr-collect__param-title",
                              "proovr-collect__card", "proovr-collect__card-text", "tc", "proovr-collect__cards-section"))
    if provider == "jdcloud":
        return list(card_rows(DOM(raw["jd"]).root, "pro-level1", "level1-tit", "level3-item", "tit", "jd", "pro-level2"))
    if provider == "huawei":
        rows = []
        for group in DOM(raw["hw"]).root.walk():
            if not group.has("first-content"):
                continue
            title = clean(group.first("first-title").text())
            if title == "精选推荐":
                continue
            desktop = group.first("second-pc")
            if desktop is None:
                raise ValueError(f"Huawei category omitted desktop products: {title}")
            for node in desktop.walk():
                if node.has("card-title"):
                    card = next((parent for parent in node.ancestors() if parent.has("card")), None)
                    rows.append(ListedProduct(clean(node.text()), title, "", url("hw", card.attributes.get("href")) if card else None))
        return rows
    if provider == "volcengine":
        directory = json.loads(raw["volcproducts"])["Result"]["productList"]["categories"]
        return [ListedProduct(clean(item["title"]), cat["title"], group["title"], url("volc", item.get("href")))
                for cat in directory for group in cat["items"] for item in group["links"] if clean(item.get("title"))]
    if provider == "baidu":
        props = json_script(raw["bce"], "__NEXT_DATA__")["props"]["pageProps"]
        return [ListedProduct(clean(product["name"]), category["name"], group["category"], url("bce", product.get("link")))
                for category in props["newProductsList"] for group in category["categories"]
                for bucket in group["list"] for product in bucket["products"] if clean(product.get("name"))]
    if provider == "ucloud":
        root = DOM(raw["ucl"]).root.first("mobile-menu")
        directory = next(node for node in root.children if isinstance(node, Node)
                         and clean(node.first("first-menu").text()) == "产品目录")
        rows = []
        for node in directory.walk():
            if node.has("collapse-item") and (header := node.first("second-menu")) in node.children:
                for product in node.walk():
                    if product.has("third-menu") and (link := next((item for item in product.walk() if item.tag == "a"), None)):
                        rows.append(ListedProduct(clean(link.text()), clean(header.text()), "", url("ucl", link.attributes.get("href"))))
        return rows
    raise ValueError(provider)


def classification(group, subgroup, name):
    matrix = (
        ("domain_web", r"域名|建站|网站|备案|域解析|DNSPod|云解析"),
        ("observability", r"监控|可观测|云日志|日志服务|日志审计|日志管理|云拨测|云压测"),
        ("cdn_edge", r"CDN|边缘|云分发|网络加速|全球动态加速"),
        ("iot", r"物联网|智能物联|IoT|设备接入"),
        ("container", r"容器(?!与中间件)|Kubernetes|K8S|容器镜像"),
        ("middleware", r"中间件|微服务|消息队列|消息服务|Kafka|API 网关"),
        ("storage", r"存储|云硬盘|磁盘快照|文件系统"),
        ("database", r"数据库|数据仓库|关系型|Redis|MongoDB|TiDB|NoSQL"),
        ("security", r"安全|防护|防火墙|合规|访问控制|堡垒|密钥管理"),
        ("media", r"视频|媒体|视频云|视听|流媒体|直播|实时音视频|音视频"),
        ("big_data", r"大数据|数据开发|数据湖|数据分析|数据治理|数据应用"),
        ("developer_tools", r"开发|交付|DevOps|代码|研发工具"),
        ("ai", r"人工智能|大模型|AI\b|智能体|算法|机器学习|内容审核"),
        ("compute", r"计算|云服务器|云主机|Serverless|函数"),
        ("network", r"网络|组网|接入网|负载均衡|弹性公网|专线"),
    )
    combined = {"开发与运维", "运维管理与迁移", "容器与中间件", "大数据与中间件",
                "网络与 CDN", "网络与CDN", "大数据与智能物联", "大数据·智能物联"}
    # Prefer the explicit subcategory, then concrete product nouns, then the broad heading.
    for label in (subgroup, name, group if group not in combined else group.split("与", 1)[0]):
        for category, pattern in matrix:
            if re.search(pattern, label, re.IGNORECASE):
                return category
    return "enterprise_other"


def references(provider, raw):
    if provider == "volcengine":
        root = DOM(raw["volcdoc"]).root
        return {name_key(node.text()): url("volcdoc", next(a.attributes.get("href") for a in node.ancestors() if a.tag == "a"))
                for node in root.walk() if any(x.startswith("directory-card-title-") for x in node.attributes.get("class", "").split())
                and any(a.tag == "a" for a in node.ancestors())}
    if provider == "baidu":
        sections = json_script(raw["bcedoc"], "__NEXT_DATA__")["props"]["pageProps"]["pageData"]
        return {name_key(item["name"]): url("bcedoc", item.get("link")) for group in sections for item in group["products"] if item.get("name")}
    if provider == "jdcloud":
        return {name_key(node.text()): url("jddoc", node.attributes.get("href")) for node in DOM(raw["jddoc"]).root.walk()
                if node.tag == "a" and any(a.has("help-common-nav-list") for a in node.ancestors())}
    return {}


def normalise(provider, raw, overrides, previous=()):
    rows = get_products(provider, raw)
    if len(rows) < MINIMUM_ROWS[provider]:
        raise ValueError(f"{provider}: detected {len(rows)} rows, official layout needs review")
    listing = PROVIDERS[provider][0]
    doc_key = {"volcengine": "volcdoc", "baidu": "bcedoc", "jdcloud": "jddoc"}.get(provider)
    docs = references(provider, raw)
    ali_meta = {name_key(entry["name"]): entry for entry in json.loads(raw["alimeta"])} if provider == "aliyun" else {}
    grouped = {}
    for entry in rows:
        key = name_key(entry.name)
        if not key:
            continue
        duplicate = grouped.get(key)
        if duplicate is None or (not duplicate.link and entry.link):
            grouped[key] = entry

    def slug(entry):
        path = urlsplit(entry.link or "").path.rstrip("/").rsplit("/", 1)[-1]
        return re.sub(r"[^a-z0-9._-]+", "-", path.lower().removesuffix(".html")).strip(".-")

    used = Counter(slug(entry) for entry in grouped.values())
    old_codes = {name_key(entry["name"]): entry["product_code"] for entry in previous}
    old_links = Counter(entry.get("product_url") for entry in previous)
    new_links = Counter(entry.link for entry in grouped.values())
    renamed = {entry["product_url"]: entry["product_code"] for entry in previous
               if entry.get("product_url") and old_links[entry["product_url"]] == new_links[entry["product_url"]] == 1
               and name_key(entry["name"]) not in grouped}
    reserved_codes = set(old_codes.values())
    products = {}
    for key, entry in grouped.items():
        base = slug(entry)
        fallback = sha256(key.encode()).hexdigest()[:12]
        code = old_codes.get(key) or renamed.get(entry.link)
        if not code:
            code = base if base and used[base] == 1 and base not in reserved_codes else f"p-{fallback}"
        item = {
            "product_code": code, "name": entry.name,
            "category": classification(entry.group, entry.subgroup, entry.name),
            "source_category": " / ".join(part for part in (entry.group, entry.subgroup) if part),
            "source_keys": [listing, "volcproducts"] if provider == "volcengine" else [listing],
        }
        if entry.link:
            item["product_url"] = entry.link
        if docs.get(key):
            item["documentation_url"] = docs[key]
            item["source_keys"].append(doc_key)
        if meta := ali_meta.get(key):
            item["official_code"] = meta["code"]
            item["source_keys"].append("alimeta")
            if meta.get("defaultVersion"):
                item["api_url"] = f"https://api.aliyun.com/document/{meta['code']}/{meta['defaultVersion']}"
        if entry.name.isascii():
            item["english_name"] = entry.name
        if code in products:
            raise ValueError(f"duplicate product code generated: {provider}/{code}")
        products[code] = item

    for title, enrichment in overrides.items():
        known = [item for item in products.values() if name_key(item["name"]) == name_key(title)]
        if len(known) != 1:
            raise ValueError(f"{provider}: mapping source product ambiguous or absent: {title}")
        item = known[0]
        previous_code = item["product_code"]
        item.update(enrichment)
        if item["product_code"] != previous_code:
            if item["product_code"] in products:
                raise ValueError(f"{provider}: explicit product code is already assigned")
            del products[previous_code]
            products[item["product_code"]] = item
    return sorted(products.values(), key=lambda p: p["product_code"]), len(rows)


def capture_sources(directory):
    def get(source):
        key, (endpoint, _) = source
        headers = {"User-Agent": "Mozilla/5.0", "Accept-Language": "zh-CN,zh;q=0.9"}
        payload = None
        if key == "volcproducts":
            headers.update({"Content-Type": "application/json", "x-use-bff-version": "1", "Referer": SOURCES["volc"][0]})
            payload = json.dumps({"query": {}, "pathname": "/product/list", "referer": "",
                                  "url": SOURCES["volc"][0], "version": 2}).encode()
        with urlopen(Request(endpoint, data=payload, headers=headers), timeout=25) as response:
            content = response.read()
            modified = response.headers.get("Last-Modified")
        return key, content, parsedate_to_datetime(modified).isoformat() if modified else None

    # Only save a capture set after all of its required inputs were obtained.
    with ThreadPoolExecutor(max_workers=5) as executor:
        results = list(executor.map(get, SOURCES.items()))
    directory.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for key, content, modified in results:
        (directory / key).write_bytes(content)
        manifest[key] = {"sha256": sha256(content).hexdigest(), "source_updated_at": modified}
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("version")
    parser.add_argument("--mappings", type=Path, default=Path(__file__).with_name("cloud_catalog_mappings.json"))
    parser.add_argument("--fetch", action="store_true", help="capture the official public sources before parsing")
    args = parser.parse_args()
    if args.fetch:
        capture_sources(args.captures)
    manifest_file = args.captures / "manifest.json"
    manifest = json.loads(manifest_file.read_text()) if manifest_file.exists() else {}
    enriched = json.loads(args.mappings.read_text())
    args.out.mkdir(parents=True, exist_ok=True)
    from app.schemas.cloud_product_catalog import CatalogDataset

    generated = []
    for provider, keys in PROVIDERS.items():
        raw = {}
        sources = []
        for key in keys:
            path = args.captures / key
            content = path.read_bytes()
            raw[key] = content.decode()
            endpoint, role = SOURCES[key]
            content_hash = sha256(content).hexdigest()
            evidence = manifest.get(key, {})
            if evidence and evidence["sha256"] != content_hash:
                raise ValueError(f"{key}: capture does not match the recorded source fingerprint")
            source = {"key": key, "url": endpoint, "role": role, "sha256": content_hash,
                      "fetched_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()}
            if evidence.get("source_updated_at"):
                source["source_updated_at"] = evidence["source_updated_at"]
            sources.append(source)
        output = args.out / f"{provider}.json"
        previous = json.loads(output.read_text())["products"] if output.exists() else []
        products, raw_count = normalise(provider, raw, enriched.get(provider, {}), previous)
        snapshot = {"provider": provider, "version": args.version, "sources": sources,
                    "fetched_at": max(row["fetched_at"] for row in sources), "products": products}
        CatalogDataset.model_validate(snapshot)
        generated.append((output, snapshot, raw_count))
    for output, snapshot, raw_count in generated:
        pending = output.with_suffix(".json.tmp")
        pending.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")
        pending.replace(output)
        print(f"{snapshot['provider']}: {len(snapshot['products'])} normalized products from {raw_count} official listings")


if __name__ == "__main__":
    main()
