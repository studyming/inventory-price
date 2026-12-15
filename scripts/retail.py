"""Recheck previously matched domestic retail product URLs; missing evidence yields no quote."""
import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

CAFE = {"sofrano.com", "sj-game.com", "playswitch.kr", "playswitch.co.kr"}
HOSTS = CAFE | {"www.29cm.co.kr", "www.11st.co.kr", "www.daewonshop.com",
                "www.game2buy.co.kr", "item.gmarket.co.kr", "itempage3.auction.co.kr",
                "www.ssg.com", "m.ssg.com", "emart.ssg.com", "shinsegaemall.ssg.com"}

# Each ID was bound to one complete seller listing in the original comparison.
# Stable title fragments guard against a seller repurposing that ID.
IDENTITIES = {
    "1000883912075": ("젤다", "40주년", "컨트롤러"),
    "4865576413": ("젤다", "40주년", "컨트롤러"),
    "1297907": ("oled", "화이트"), "4389292": ("젤다", "슬림", "파우치"),
    "3439": ("마리오", "s", "봉제"), "2923": ("루이지", "s", "봉제"),
    "2924": ("굼바", "s", "봉제"), "4214": ("키노피오", "대장", "서있는"),
    "2867": ("커비", "m", "봉제"), "2818": ("커비", "공중부양", "마스코트"),
    "189": ("스위치", "케이스", "필름"), "4984": ("젤다", "카드", "6"),
    "4980": ("젤다", "슬림", "파우치"), "8940442887": ("동물의숲", "아미보", "캠핑카"),
    "10422": ("포코피아", "하이브리드", "파우치"), "113123059": ("루이지", "s", "봉제"),
    "D779852964": ("아미보", "1탄"), "C345872262": ("아미보", "2탄"),
    "4879816882": ("아미보", "3탄"), "2118496711": ("아미보", "3탄"),
    "4879816598": ("아미보", "4탄"), "4879815903": ("아미보", "5탄"),
    "4172220796": ("oled", "화이트"), "E754173500": ("oled", "화이트"),
    "4245979591": ("케이스", "필름"), "F574370208": ("포켓몬", "카드케이스"),
    "1000860979548": ("포켓몬", "카드케이스"), "1000850234350": ("메타몽", "파우치"),
    "F574370172": ("메타몽", "파우치"), "F574370240": ("포코피아", "파우치"),
    "F452379525": ("커비", "패드"), "4644935558": ("커비", "패드"),
    "1000907310888": ("포코피아", "익스팬션"), "1000907317230": ("z-a", "메가"),
    "1000906900685": ("젤다", "카드", "6"), "F704150614": ("젤다", "슬림", "파우치"),
    "F725967466": ("일렉트릭", "오카리나"),
}


def key(url):
    if not isinstance(url, str):
        return None
    u = urlsplit(url)
    if u.scheme != "https" or u.hostname not in HOSTS or u.port not in (443, None) or u.username or u.password:
        return None
    qs = {k.lower(): v for k, v in parse_qs(u.query).items()}
    rules = {"goodscode": "/item", "itemno": "/detailview.aspx", "itemid": "/item/itemview.ssg",
             "product_no": "/product/detail.html", "goodsno": "/goods/goods_view.php"}
    for name, location in rules.items():
        if u.path.lower() == location and name in qs and len(qs[name]) == 1:
            ident = qs[name][0]
            return (u.hostname, ident) if ident in IDENTITIES else None
    matched = re.fullmatch(r"/(?:products/|product/detail/|product/[^/]+/)([0-9]+)/?", u.path)
    if matched and matched[1] in IDENTITIES:
        return u.hostname, matched[1]
    return None


class ProductRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if key(req.full_url) != key(newurl) or key(newurl) is None:
            raise ValueError("unmatched destination")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class ProductFacts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.products, self.head, self.data = [], {}, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            self.head[a.get("property") or a.get("name")] = a.get("content") or ""
        elif tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self.data = []

    def handle_data(self, data):
        if self.data is not None:
            self.data.append(data)

    def handle_endtag(self, tag):
        if tag != "script" or self.data is None:
            return
        blob, self.data = "".join(self.data), None
        try:
            obj = json.loads(blob)
        except (ValueError, TypeError):
            return
        entries = obj if isinstance(obj, list) else [obj]
        for part in entries:
            if not isinstance(part, dict):
                continue
            for entity in [part] + list(part.get("@graph") or []):
                if isinstance(entity,dict) and entity.get("@type") == "Product":
                    self.products.append(entity)


def words(s):
    return re.sub(r"[\s_\-·]+", "", str(s)).lower()


def named(ident, title):
    label = words(title)
    return all(words(t) in label for t in IDENTITIES[ident]) and not re.search(
        r"중고|리퍼|해외직구|해외구매|병행수입|렌탈", label)


def amount(value):
    s = str(value).strip().replace(",", "")
    return int(s) if re.fullmatch(r"(?:0|[1-9]\d{0,7})", s) else None


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def fee(text, price):
    t = re.sub(r"\s+", "", plain(text))
    t = re.sub(r"^배송비", "", t)
    if re.fullmatch(r"무료(?:배송)?|배송비무료", t):
        return 0
    m = re.fullmatch(r"([\d,]+)원(?:[,(]?([\d,]+)원이상(?:구매시)?무료(?:배송)?\)?)?", t)
    if not m:
        return None
    return 0 if m[2] and price >= int(m[2].replace(",", "")) else amount(m[1])


def shipping(host, offer, page, price):
    details = offer.get("shippingDetails", [])
    if isinstance(details, dict):
        details = [details]
    rates = []
    for line in details:
        if not isinstance(line, dict) or line.get("shippingDestination", {}).get("addressCountry") != "KR":
            continue
        rate = line.get("shippingRate") or {}
        if rate.get("currency") == "KRW" and amount(rate.get("value")) is not None:
            rates.append(amount(rate["value"]))
    if rates and len(set(rates)) == 1:
        return rates[0]
    if host in CAFE:
        cell = re.search(r'<span class="delv_price_[^"]+">(.*?)</td>', page, re.S)
        if cell:
            return fee(cell[1], price)
        fixed = re.findall(r"배송\s*비용\s*:\s*([^<>]+)", page)
        fees = {fee(block, price) for block in fixed}
        return fees.pop() if len(fees) == 1 else None
    if host == "www.11st.co.kr":
        line = re.search(r'<div class="delivery">\s*<dt>\s*<span[^>]*>배송비</span>\s*([^<]+)', page)
        return fee(line[1], price) if line else None
    if host == "www.daewonshop.com":
        line = re.search(r'class="delivery-infor">.{0,450}?<span>([^<]+)</span>', page, re.S)
        return fee(line[1], price) if line else None
    return None


def parse_quote(url, page):
    ident_pair = key(url)
    if not ident_pair:
        return None
    host, ident = ident_pair
    facts = ProductFacts()
    facts.feed(page)
    if host == "www.game2buy.co.kr":
        if not named(ident, facts.head.get("og:title")) or not re.search(
                r'name="goodsNo\[\]" value="' + re.escape(ident) + '"', page):
            return None
        if not re.search(r'<button\b[^>]*class="[^"]*\bbtn_add_order\b[^"]*"[^>]*>\s*(?:<[^>]+>\s*)*바로구매',page,re.I):
            return None
        price_block = re.search(r'<dl class="item_price">(.+?)</dl>', page, re.S)
        ship_block = re.search(r'<dl class="item_delivery">(.+?)</dl>', page, re.S)
        if not price_block or not ship_block:
            return None
        priced = re.fullmatch(r"판매가\s*([\d,]+)\s*원", plain(price_block[1]))
        if not priced:
            return None
        price = amount(priced[1])
        for band in re.findall(r"<li>\s*([\d,]+)원 이상(?:\s*~\s*([\d,]+)원 미만)?\s*<span>\s*([\d,]+)원\s*</span>\s*</li>", ship_block[1]):
            minimum, maximum, shipping_cost = band
            if price >= amount(minimum) and (not maximum or price < amount(maximum)):
                return price, amount(shipping_cost)
        return None
    for item in facts.products:
        if not named(ident, item.get("name")):
            continue
        quote = item.get("offers")
        if not isinstance(quote, dict) or quote.get("@type") != "Offer" or key(quote.get("url")) != ident_pair:
            continue
        if quote.get("priceCurrency") != "KRW" or quote.get("availability", "").rsplit("/",1)[-1] != "InStock":
            continue
        if quote.get("itemCondition") and not quote["itemCondition"].endswith("NewCondition"):
            continue
        price = amount(quote.get("price"))
        if not price:
            continue
        if host in CAFE and ("is_soldout_icon = 'F'" not in page or "has_option = 'F'" not in page):
            continue
        if host == "www.daewonshop.com" and not re.search(r'class="purchase btn-login" data-action="purchase">구매하기', page):
            continue
        cost = shipping(host, quote, page, price)
        if cost is not None:
            return price, cost
    return None


def refresh_offer(offer):
    url = offer.get("url")
    if not url or not offer.get("seller") or not key(url):
        return None
    opener = build_opener(ProductRedirect())
    req = Request(url, headers={"User-Agent": "RetailPriceMonitor/1.0", "Accept": "text/html"})
    with opener.open(req, timeout=7) as response:
        if key(response.geturl()) != key(url) or response.headers.get_content_type() != "text/html":
            return None
        data = response.read(4_000_001)
        if len(data) > 4_000_000:
            return None
        page = data.decode(response.headers.get_content_charset() or "utf-8", errors="replace")
    parsed = parse_quote(url, page)
    if not parsed:
        return None
    return {"seller":offer["seller"],"price":parsed[0],"shipping":parsed[1],"url":url}


def refresh_retail(item):
    """Return today's supported offers only. An empty list never means zero price."""
    offers = item.get("offers") or []
    def attempt(offer):
        try:
            return refresh_offer(offer)
        except (OSError, ValueError, TypeError, AttributeError, HTTPError, URLError):
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        return [quote for quote in pool.map(attempt, offers) if quote]


# Stable public direct listings supplement the catalog even when rankings change.
DIRECT_SOURCES = {
  "p023": [
    [
      "옥션 · 테크라인GAME",
      "https://itempage3.auction.co.kr/DetailView.aspx?itemno=D779852964"
    ]
  ],
  "p024": [
    [
      "옥션 · 테크라인GAME",
      "https://itempage3.auction.co.kr/DetailView.aspx?itemno=C345872262"
    ]
  ],
  "p025": [
    [
      "G마켓 · pnsshop",
      "https://item.gmarket.co.kr/Item?goodscode=4879816882"
    ],
    [
      "G마켓 · 테크라인GAME",
      "https://item.gmarket.co.kr/Item?goodscode=2118496711"
    ]
  ],
  "p026": [
    [
      "G마켓 · pnsshop",
      "https://item.gmarket.co.kr/Item?goodscode=4879816598"
    ]
  ],
  "p027": [
    [
      "11번가 · GAMMAC",
      "https://www.11st.co.kr/products/8940442887"
    ]
  ],
  "p029": [
    [
      "G마켓",
      "https://item.gmarket.co.kr/Item?goodscode=4172220796"
    ],
    [
      "옥션",
      "https://itempage3.auction.co.kr/DetailView.aspx?itemno=E754173500"
    ],
    [
      "29CM",
      "https://www.29cm.co.kr/products/1297907"
    ]
  ],
  "p031": [
    [
      "G마켓 · 플레이스위치",
      "https://item.gmarket.co.kr/Item?goodscode=4245979591"
    ],
    [
      "플레이스위치",
      "https://playswitch.kr/product/detail.html?product_no=189"
    ]
  ],
  "p032": [
    [
      "G마켓 · pnsshop",
      "https://item.gmarket.co.kr/Item?goodscode=4879815903"
    ]
  ],
  "p075": [
    [
      "옥션 · 테크라인GAME",
      "https://itempage3.auction.co.kr/DetailView.aspx?itemno=F574370208"
    ],
    [
      "SSG.COM",
      "https://m.ssg.com/item/itemView.ssg?itemId=1000860979548"
    ]
  ],
  "p076": [
    [
      "이마트몰",
      "https://emart.ssg.com/item/itemView.ssg?itemId=1000850234350&salestrNo=2037&siteNo=6001"
    ],
    [
      "옥션 · 테크라인GAME",
      "https://itempage3.auction.co.kr/DetailView.aspx?itemno=F574370172"
    ]
  ],
  "p077": [
    [
      "옥션 · 테크라인GAME",
      "https://itempage3.auction.co.kr/DetailView.aspx?itemno=F574370240"
    ],
    [
      "게임투바이",
      "https://www.game2buy.co.kr/goods/goods_view.php?goodsNo=10422"
    ]
  ],
  "p078": [
    [
      "옥션 · 플레이스위치",
      "https://itempage3.auction.co.kr/DetailView.aspx?itemno=F452379525"
    ],
    [
      "G마켓 · 플레이스위치",
      "https://item.gmarket.co.kr/Item?goodscode=4644935558"
    ]
  ],
  "p080": [
    [
      "소프라노몰",
      "https://sofrano.com/product/detail.html?product_no=3439"
    ]
  ],
  "p081": [
    [
      "소프라노몰",
      "https://sofrano.com/product/detail.html?product_no=2923"
    ],
    [
      "대원샵",
      "https://www.daewonshop.com/product/detail/113123059"
    ]
  ],
  "p082": [
    [
      "소프라노몰",
      "https://sofrano.com/product/detail.html?product_no=2924"
    ]
  ],
  "p083": [
    [
      "소프라노몰",
      "https://sofrano.com/product/detail.html?product_no=4214"
    ]
  ],
  "p084": [
    [
      "소프라노몰",
      "https://sofrano.com/product/detail.html?product_no=2867"
    ]
  ],
  "p085": [
    [
      "수정게임",
      "https://sj-game.com/product/detail.html?product_no=2818"
    ]
  ],
  "p091": [
    [
      "대원샵",
      "https://www.daewonshop.com/product/detail/136493341"
    ]
  ],
  "p098": [
    [
      "신세계라이브쇼핑",
      "https://emart.ssg.com/item/itemView.ssg?itemId=3000815733995&salestrNo=6005&siteNo=6001"
    ]
  ],
  "p099": [
    [
      "이마트몰",
      "https://emart.ssg.com/item/itemView.ssg?itemId=1000907310888&salestrNo=6005&siteNo=6001"
    ]
  ],
  "p100": [
    [
      "신세계라이브쇼핑",
      "https://emart.ssg.com/item/itemView.ssg?itemId=1000907317230&salestrNo=6005&siteNo=6001"
    ]
  ],
  "p104": [
    [
      "신세계몰 · 신세계라이브쇼핑",
      "https://shinsegaemall.ssg.com/item/itemView.ssg?itemId=1000906900685&salestrNo=6005&siteNo=6004"
    ],
    [
      "수정게임",
      "https://sj-game.com/product/detail.html?product_no=4984"
    ]
  ],
  "p105": [
    [
      "29CM",
      "https://www.29cm.co.kr/products/4389292"
    ],
    [
      "옥션 · 플레이스위치",
      "https://itempage3.auction.co.kr/DetailView.aspx?itemno=F704150614"
    ]
  ],
  "p106": [
    [
      "옥션 · 다음몰",
      "https://itempage3.auction.co.kr/DetailView.aspx?itemno=F725967466"
    ]
  ],
  "p097": [
    [
      "SSG.COM · 닌텐도 공식 브랜드관",
      "https://www.ssg.com/item/itemView.ssg?itemId=1000883912075"
    ],
    [
      "G마켓",
      "https://item.gmarket.co.kr/Item?goodsCode=4865576413"
    ]
  ]
}
