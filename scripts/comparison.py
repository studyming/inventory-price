"""Refresh pinned Korean retail comparison pages with the Python standard library.

Reads public catalog data, never an inventory workbook. Unknown records remain for
independent matching. A missing update does not
mean a product is free, or that its last observed selling price has changed.
"""
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

# Public product titles were checked when these catalog links were matched.
EXPECTED_TITLES = {
    "D122696836": "[다나와] 피트니스 복싱 3: 유어 퍼스널 트레이너 한글판 SWITCH2, 패키지칩",
    "D122685783": "[다나와] 닌텐도 스위치2 메타몽 데코레이션 커스텀 파우치",
    "D124504086": "[다나와] 포켓몬 포코피아 + 익스팬션 패스 합본팩 SWITCH2, 패키지키카드",
    "D124504082": "[다나와] 포켓몬 레전드 Z-A + 메가 차원 러시 합본팩 SWITCH2, 패키지칩",
    "E75078582": "Nintendo 닌텐도 스위치 캐링 케이스 [OLED 화이트] - 에누리 가격비교",
    "E63520453": "Nintendo 동물의 숲 아미보 플러스 카드 [1팩] - 에누리 가격비교",
    "E15521801": "Nintendo 동물의 숲 아미보 카드 제 1탄 한글판 [1팩] - 에누리 가격비교",
    "E81092702": "Nintendo 동물의 숲 아미보 카드 제 2탄 한글판 [1팩] - 에누리 가격비교",
    "D14678867": "[다나와] 닌텐도 스위치 OLED 화이트",
    "D102907349": "[다나와] 포켓몬 레전드 Z-A 메가 차원 러시 SWITCH, 패키지코드",
    "D103519769": "[다나와] 마리오 테니스 피버 한글판 SWITCH2, 패키지칩",
    "D103879937": "[다나와] 닌텐도 스위치2 조이콘2 (L)/(R) 라이트 퍼플/라이트 그린",
    "D106726307": "[다나와] 슈퍼 마리오브라더스 원더 + 다 함께 방울파크 SWITCH2, 패키지칩",
    "D108352118": "[다나와] 친구모아 아일랜드 두근두근 라이프 SWITCH, 패키지칩",
    "D12199541": "[다나와] 슈퍼 마리오 3D 월드 + 퓨리 월드 한글판 SWITCH, 패키지칩",
    "D122626893": "[다나와] 요시와 신기한 도감 SWITCH2, 패키지칩",
    "D122682987": "[다나와] 스타폭스 SWITCH2, 패키지칩",
    "D122688691": "[다나와] 스플래툰 레이더스 SWITCH2, 패키지칩",
    "D122705105": "[다나와] 닌텐도 스위치2 조이콘2 (L)/(R) 블루/라이트 옐로",
    "D122719910": "[다나와] 제노블레이드 크로니클스 디피니티브 에디션 한글판 SWITCH2, 패키지칩",
    "D123723635": "[다나와] 오비탈스 SWITCH2, 패키지칩",
    "D123803052": "[다나와] 귀멸의 칼날 히노카미 혈풍담 2 + 무한성편 제1장 캐릭터 패스 SWITCH2, 패키지칩",
    "D123961293": "[다나와] 파이어 엠블렘 만자천홍 SWITCH2, 패키지칩",
    "D124076666": "[다나와] 제노블레이드 크로니클스 2 SWITCH2, 패키지칩",
    "D124101267": "[다나와] 마인크래프트 던전스 2 SWITCH2, 패키지키카드",
    "D124182561": "[다나와] 닌텐도 스위치 스포츠 리조트 SWITCH2, 패키지칩",
    "D124249620": "[다나와] 스텔라 블레이드: 컴플리트 에디션 SWITCH2, 패키지칩",
    "D124289082": "[다나와] 닌텐도 스위치 2 닌텐도 스위치 스포츠 리조트 세트 본체",
    "D124350588": "[다나와] 마인크래프트 SWITCH2, 패키지키카드",
    "D124363052": "[다나와] 젤다의 전설 시간의 오카리나 SWITCH2, 패키지칩",
    "D124490919": "[다나와] 피크민 4 + 누구나 도전! 계획력 테스트 SWITCH2, 패키지칩",
    "D124493417": "[다나와] 헬로키티 파티 랜드 SWITCH2, 패키지키카드",
    "D124699774": "[다나와] 제노블레이드 크로니클스 3 SWITCH2, 패키지칩",
    "D124767443": "[다나와] 무선 호리패드 TURBO 젤다의 전설",
    "D125016599": "[다나와] 닌텐도 스위치 2 셀렉트 원 세트 본체",
    "D13439255": "[다나와] 스플래툰 3 한글판 SWITCH, 패키지칩",
    "D13480271": "[다나와] 포켓몬 레전드 아르세우스 한글판 SWITCH, 패키지칩",
    "D14488058": "[다나와] 젤다의 전설 티어스 오브 더 킹덤 한글판 SWITCH, 패키지칩",
    "D15458141": "[다나와] 모여봐요 동물의 숲: 해피 홈 파라다이스 한글판 SWITCH, 패키지코드",
    "D16094810": "[다나와] 별의 커비 디스커버리 한글판 SWITCH, 패키지칩",
    "D16397405": "[다나와] 닌텐도 스위치 스포츠 한글판 SWITCH, 패키지칩",
    "D16557134": "[다나와] 포켓몬스터 스칼렛 한글판 SWITCH, 패키지칩",
    "D16770566": "[다나와] 마리오 카트 8 디럭스 확장팩: 부스터 코스 패스 한글판 SWITCH, 패키지코드",
    "D18755504": "[다나와] 별의 커비 wii 디럭스 한글판 SWITCH, 패키지칩",
    "D20569121": "[다나와] 피크민 4 한글판 SWITCH, 패키지칩",
    "D27661775": "[다나와] 슈퍼 마리오브라더스 원더 한글판 SWITCH, 패키지칩",
    "D42943523": "[다나와] 닌텐도 스위치 조이콘 파스텔핑크",
    "D5505221": "[다나와] 슈퍼 마리오 오디세이 한글판 SWITCH, 패키지칩",
    "D5505387": "[다나와] 마리오 카트 8 디럭스 한글판 SWITCH, 패키지칩",
    "D5620113": "[다나와] 닌텐도 스위치 프로 컨트롤러 블랙",
    "D5707952": "[다나와] 별의 커비 스타 얼라이즈 SWITCH 한글판",
    "D61438454": "[다나와] 슈퍼 마리오 파티 잼버리 한글판 SWITCH, 패키지칩",
    "D6467425": "[다나와] 뉴 슈퍼 마리오브라더스 U 디럭스 한글판 SWITCH, 패키지칩",
    "D6467428": "[다나와] 모여봐요 동물의 숲 한글판 SWITCH, 패키지칩",
    "D6467433": "[다나와] 루이지 맨션 3 한글판 SWITCH, 패키지칩",
    "D6804538": "[다나와] 닌텐도 스위치 조이콘 네온그린/네온핑크",
    "D7350679": "[다나와] 포켓몬스터 실드 한글판 SWITCH, 패키지칩",
    "D88136987": "[다나와] 마리오 카트 월드 SWITCH2, 패키지칩",
    "D88205516": "[다나와] 젤다의 전설 브레스 오브 더 와일드 한글판 SWITCH2, 패키지칩",
    "D88205561": "[다나와] 젤다의 전설 티어스 오브 더 킹덤 한글판 SWITCH2, 패키지칩",
    "D88206467": "[다나와] 닌텐도 스위치2 프로 컨트롤러 블랙",
    "D88206581": "[다나와] 닌텐도 스위치2 조이콘2 (L)/(R) 라이트 블루/라이트 레드",
    "D88207013": "[다나와] 닌텐도 스위치2 조이콘2 핸들 2개 세트 정품",
    "D88207049": "[다나와] 스위치2 조이콘2 충전 그립 블랙",
    "D88207100": "[다나와] 스위치2 카메라 정품",
    "D88207118": "[다나와] 닌텐도 스위치2 휴대용 케이스 블랙",
    "D88207145": "[다나와] 닌텐도 스위치2 AC 어댑터 정품",
    "D91559972": "[다나와] 동키콩 바난자 SWITCH2, 패키지칩",
    "D92627342": "[다나와] 슈퍼 마리오 파티 잼버리 + 잼버리 TV SWITCH2, 패키지칩",
    "D93015251": "[다나와] 닌텐도 스위치 2 마리오 카트 월드 세트 본체",
    "D94080416": "[다나와] 세계 게임전집 51 한글판 SWITCH, 패키지칩",
    "D94633916": "[다나와] 별의 커비 디스커버리 + 스타리 월드 SWITCH2, 패키지칩",
    "D9566103": "[다나와] 링 피트 어드벤처 한글판 SWITCH, 패키지칩",
    "D9652128": "[다나와] 닌텐도 스위치 조이콘 네온퍼플/네온오렌지",
    "D96710822": "[다나와] 포켓몬 레전드 Z-A SWITCH2, 패키지칩",
    "D96710858": "[다나와] 포켓몬 레전드 Z-A SWITCH, 패키지칩",
    "D98085659": "[다나와] 슈퍼 마리오 갤럭시 + 슈퍼 마리오 갤럭시 2 SWITCH, 패키지칩",
    "D98613284": "[다나와] 젤다무쌍 봉인 전기 SWITCH2, 패키지칩",
    "D99125915": "[다나와] 커비의 에어 라이더 한글판 SWITCH2, 패키지칩",
    "E148596230": "Nintendo 닌텐도 스위치 2 닌텐도 스위치 스포츠 리조트 세트 [본체] - 에누리 가격비교",
    "E149061864": "캡콤 몬스터 헌터 와일즈 디럭스 에디션 [SWITCH2, 패키지키카드] - 에누리 가격비교",
    "E149119363": "Nintendo 닌텐도 스위치 2 몬스터 헌터 와일즈 세트 [본체] - 에누리 가격비교",
    "E149139721": "Nintendo 닌텐도 스위치 2 셀렉트 원 세트 [본체] - 에누리 가격비교",
    "E149212727": "코에이 테크모 진격의 거인 3 [SWITCH2, 패키지키카드] - 에누리 가격비교"
}
# A second, independently matched source for the same physical bundle.
ADDITIONAL = {
    "https://prod.danawa.com/info/?pcode=124289082": "https://price.enuri.com/catalog/148596230",
    "https://prod.danawa.com/info/?pcode=125016599": "https://price.enuri.com/catalog/149139721",
}
MAX_PAGE_BYTES = 6 * 1024 * 1024
VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
BAD_LABEL = re.compile(
    r"중고|中古|리퍼|리퍼비시|렌탈|대여|해외|일본판|북미판|유럽판|영문판|"
    r"일본발매|일본내수|정발아님|직구|병행수입|개봉품|개봉중|오픈박스|벌크|"
    r"품절|판매종료|품절임박|예약금|케이스만|칩없|공박스|빈박스|소프트미포함|"
    r"포장박스만|호환용|겜맥|조이트론|비정품|색상랜덤|랜덤색상|수리용|"
    r"카드전용|특정카드|카드할인적용|멤버십전용|회원전용가|추가금|랜덤발송.*색상",
    re.IGNORECASE,
)
BAD_RUNTIME = re.compile(r"<title[^>]*>\s*(Access Denied|Just a moment|로봇 확인|접속 제한)", re.I)
NUMBER = re.compile(r"(?:\d{1,3}(?:,\d{3})+|\d+)")
SEPARATOR = re.compile(r"[\W_]+", re.UNICODE)


def norm(value):
    return SEPARATOR.sub("", value).casefold()


def source_key(url):
    try:
        u = urllib.parse.urlsplit(url)
        if u.scheme != "https" or u.username or u.password or u.port or u.fragment:
            return None
        if u.hostname == "prod.danawa.com" and u.path.rstrip("/") == "/info":
            codes = urllib.parse.parse_qs(u.query).get("pcode", [])
            if len(codes) == 1 and codes[0].isdigit():
                return "D" + codes[0]
        if u.hostname == "price.enuri.com" and re.fullmatch(r"/catalog/\d+/?", u.path):
            return "E" + u.path.strip("/").split("/")[-1]
    except (ValueError, TypeError):
        pass
    return None


def canonical(key):
    return ("https://prod.danawa.com/info/?pcode=" if key[0] == "D" else "https://price.enuri.com/catalog/") + key[1:]


def seller_href(url, key):
    try:
        u = urllib.parse.urlsplit(url)
        if u.scheme != "https" or u.username or u.password or u.port:
            return False
        q = urllib.parse.parse_qs(u.query)
        if key[0] == "D":
            return (u.hostname == "prod.danawa.com" and u.path == "/bridge/loadingBridge.html"
                    and q.get("pcode") == [key[1:]] and bool(q.get("link_pcode")))
        return (u.hostname == "www.enuri.com" and u.path == "/move/Redirect.jsp"
                and q.get("modelno") == [key[1:]] and bool(q.get("pl_no")))
    except (ValueError, TypeError):
        return False


class SameCatalogRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        newurl = urllib.parse.urljoin(req.full_url, newurl)
        if source_key(req.full_url) != source_key(newurl):
            raise ValueError("catalog redirected to an unrelated page")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(key):
    # Keep the standard urllib identity. Do not retry access restrictions.
    opener = urllib.request.build_opener(SameCatalogRedirect())
    for attempt in range(2):
        try:
            with opener.open(canonical(key), timeout=17) as response:
                if source_key(response.geturl()) != key or response.status != 200:
                    raise ValueError("unrelated source")
                if response.headers.get_content_type() != "text/html":
                    raise ValueError("no catalog HTML")
                raw = response.read(MAX_PAGE_BYTES + 1)
                if len(raw) > MAX_PAGE_BYTES:
                    raise ValueError("unexpectedly large catalog page")
                html = raw.decode(response.headers.get_content_charset() or "utf-8")
                if BAD_RUNTIME.search(html[:16000]):
                    raise ValueError("access restriction")
                return html
        except (TimeoutError, urllib.error.URLError) as exc:
            if isinstance(exc, urllib.error.HTTPError) and exc.code not in (502, 503, 504):
                raise
            if attempt:
                raise
            time.sleep(1)


class Element:
    def __init__(self, tag, attrs):
        self.tag = tag
        self.attrs = dict(attrs)
        self.children = []

    def descendants(self, tag):
        for child in self.children:
            if isinstance(child, Element):
                if child.tag == tag:
                    yield child
                yield from child.descendants(tag)

    def text(self):
        return "".join(part if isinstance(part, str) else part.text() for part in self.children).strip()


class CatalogParser(HTMLParser):
    """Collect visible retailer rows and public page metadata only."""
    def __init__(self, key):
        super().__init__(convert_charrefs=True)
        self.key = key
        self.title = ""
        self.page_url = ""
        self.rows = []
        self.stack = []

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "meta" and attr.get("property") == "og:title":
            self.title = attr.get("content", "")
        if tag == "link" and attr.get("rel") == "canonical":
            self.page_url = attr.get("href", "")
        wanted = (self.key[0] == "D" and tag == "div" and attr.get("data-testid") == "MallItemRow"
                  or self.key[0] == "E" and tag == "tr")
        if not self.stack and not wanted:
            return
        element = Element(tag, attrs)
        if self.stack:
            self.stack[-1].children.append(element)
        if tag not in VOID:
            self.stack.append(element)

    def handle_endtag(self, tag):
        for pos in range(len(self.stack) - 1, -1, -1):
            if self.stack[pos].tag == tag:
                if pos == 0:
                    self.rows.append(self.stack[0])
                del self.stack[pos:]
                return

    def handle_data(self, data):
        if self.stack:
            self.stack[-1].children.append(data)


def won(text):
    m = NUMBER.fullmatch(text.strip().removesuffix("원").strip())
    return int(m[0].replace(",", "")) if m else None


def delivery(text):
    compact = re.sub(r"\s+", "", text).strip("()")
    if compact in ("무료배송", "배송비무료", "배송비0원"):
        return 0
    return won(compact.removeprefix("배송비"))


def danawa_row(row, key):
    links = list(row.descendants("a"))
    name_link = next((a for a in links if "line-clamp" in a.attrs.get("class", "")), None)
    if not name_link:
        return None
    url = name_link.attrs.get("href", "")
    if not seller_href(url, key):
        return None
    price_tags = [em for a in links for em in a.descendants("em")]
    if not price_tags or not links:
        return None
    img = next(links[0].descendants("img"), None)
    seller = img.attrs.get("alt", "") if img else links[0].text()
    postage = next((delivery(t) for e in row.descendants("span")
                    if (t := e.text()).startswith(("(배송비", "(무료배송", "(무료 배송"))
                    and delivery(t) is not None), None)
    return seller, won(price_tags[0].text()), postage, name_link.text(), url


def enuri_row(row, key):
    cells = [e for e in row.children if isinstance(e, Element) and e.tag == "td"]
    if len(cells) != 7:
        return None
    url = next((a.attrs.get("href") for a in cells[-1].descendants("a")
                if seller_href(a.attrs.get("href", ""), key)), None)
    logo = next(cells[1].descendants("img"), None)
    label = next(cells[0].descendants("img"), None)
    if not (url and logo and label):
        return None
    amount = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get("showPrice", [""])[0]
    visible = re.match(r"([\d,]+)원", cells[3].text().strip())
    if not amount.isdigit() or not visible or won(visible[0]) != int(amount):
        return None
    return (logo.attrs.get("alt", "").removesuffix(" 로고"), int(amount), delivery(cells[4].text()),
            label.attrs.get("alt", ""), url)


def is_variant_match(title, label, name):
    l, t, product = norm(label), norm(title), norm(name)
    if not l or BAD_LABEL.search(l):
        return False
    if re.search(r"\d+(?:팩묶음|개묶음|인게임패키지)|[3-9]개세트|(?:2|3|5|10|25|50)팩세트", l):
        return False
    if ("한정판" in l or "컬렉터즈" in l or "트레져박스" in l) and not re.search(r"한정판|컬렉터즈|트레져박스", t):
        return False
    if "데이원" in product and not re.search(r"데이원|dayone", l):
        return False
    if "디럭스에디션" in product and "디럭스" not in l and "deluxe" not in l:
        return False
    if re.search(r"패키지(?:칩|키카드)", t) and re.search(r"업그레이드패스만|다운로드코드만|디지털코드만", l):
        return False
    # A first-generation package can explicitly advertise compatibility with Switch 2.
    if "switch패키지" in t and re.search(r"스위치2(?:에디션|전용)|switch2edition", l):
        return False
    return True


def select_offers(rows):
    by_offer = {}
    for o in rows:
        k = o["seller"], o["price"], o["shipping"]
        by_offer.setdefault(k, o)
    ordered = sorted(by_offer.values(), key=lambda o: (o["price"] + o["shipping"], o["price"], o["seller"]))
    by_price = sorted(ordered, key=lambda o: (o["price"], o["shipping"], o["seller"]))
    if not ordered:
        return []
    low_total = ordered[0]["price"] + ordered[0]["shipping"]
    low_item = by_price[0]["price"]
    candidates = ([o for o in ordered if o["price"] + o["shipping"] == low_total]
                  + [o for o in by_price if o["price"] == low_item] + ordered)
    seen, selected = set(), []
    for o in candidates:
        k = o["seller"], o["price"], o["shipping"]
        if k not in seen:
            selected.append(o)
            seen.add(k)
        if len(selected) == 12:
            break
    return selected


def extract(key, html, name):
    page = CatalogParser(key)
    page.feed(html)
    page.close()
    titles = {norm(EXPECTED_TITLES[key])}
    if key == "D103519769":
        # The same Korean-supported Switch 2 package is also listed without 한글판.
        titles.add(norm("[다나와] 마리오 테니스 피버 SWITCH2, 패키지칩"))
    if source_key(page.page_url) != key or norm(page.title) not in titles:
        raise ValueError("catalog identity or edition changed")
    convert = danawa_row if key[0] == "D" else enuri_row
    offers = []
    for row in page.rows:
        entry = convert(row, key)
        if not entry:
            continue
        seller, price, shipping, label, url = entry
        if not seller or len(seller) > 120 or not price or not 100 <= price <= 20_000_000:
            continue
        if shipping is None or not 0 <= shipping <= 100_000:
            continue
        if is_variant_match(page.title, label, name):
            offers.append(dict(seller=seller, price=price, shipping=shipping, url=url))
    return offers


EXTRA_PINS = {"p023":"E15521801","p024":"E81092702","p029":"D14678867","p073":"D122696836","p076":"D122685783","p099":"D124504086","p100":"D124504082","p031":"E75078582","p027":"E63520453"}

def candidate(item):
    return source_key(item.get("compareUrl")) or EXTRA_PINS.get(item["id"])

def read_catalogs(item):
    """Return current offers and the source IDs we were able to verify."""
    first = candidate(item)
    if first not in EXPECTED_TITLES:
        return [], set()
    keys = [first]
    if canonical(first) in ADDITIONAL:
        keys.append(source_key(ADDITIONAL[canonical(first)]))
    found, available = [], set()
    for key in keys:
        try:
            offers = extract(key, download(key), item["name"])
        except (OSError, ValueError, RecursionError) as exc:
            # Only log public catalog IDs and failure categories.
            cause = getattr(exc, "reason", exc)
            detail = type(cause).__name__
            if isinstance(exc, urllib.error.HTTPError):
                detail = f"HTTP {exc.code}"
            elif isinstance(exc, ValueError) and str(exc) in {
                "catalog redirected to an unrelated page", "unrelated source",
                "no catalog HTML", "unexpectedly large catalog page",
                "access restriction", "catalog identity or edition changed",
            }:
                detail = str(exc)
            print(f"{key}: {detail}", flush=True)
            continue
        if not offers:
            print(f"{key}: no matching seller quotes", flush=True)
        if offers:
            found.extend(offers)
            available.add(key)
    return found, available
