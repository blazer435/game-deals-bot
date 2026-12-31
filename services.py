"""Внешние API и бизнес-логика цен: Steam, CheapShark, Epic, GamerPower, курсы валют, карточки и викторина."""
import asyncio
import difflib
import io
import logging
import random
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

import aiohttp

from config import (
    AFFILIATES, ALIASES, COOP_APPS, FALLBACK_RATES, LOW_SPEC_APPS, QUIZ_GROUPS, REGIONS,
    STEAM_BG_INTERVAL, STORES, affiliate_template, format_price, steam_header_url, steam_link,
    wrap_affiliate
)

log = logging.getLogger("gamebot.services")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
}

# Восстановленные правильные URL API
CHEAPSHARK = "https://www.cheapshark.com/api/1.0"
CHEAPSHARK_REDIRECT = "https://www.cheapshark.com/redirect?dealID="
STEAM_SEARCH = "https://store.steampowered.com/api/storesearch"
STEAM_APPDETAILS = "https://store.steampowered.com/api/appdetails"
STEAM_FEATURED = "https://store.steampowered.com/api/featuredcategories"
STEAM_WISHLIST = "https://api.steampowered.com/IWishlistService/GetWishlist/v1/"
EPIC_FREE = "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions"
GAMERPOWER = "https://www.gamerpower.com/api/giveaways"
ER_API = "https://open.er-api.com/v6/latest/USD"


def new_session() -> aiohttp.ClientSession:
    return aiohttp.ClientSession(headers=HEADERS)


@dataclass
class Offer:
    game_id: str = ""
    name: str = ""
    price: float = 0.0
    store: str = ""
    link: str = ""
    steam_app_id: str = ""
    cheapest_ever: Optional[float] = None
    initial: Optional[float] = None


class Limiter:
    def __init__(self, interval: float):
        self.interval, self.last, self.lock = interval, 0.0, asyncio.Lock()

    async def wait(self):
        async with self.lock:
            delta = self.last + self.interval - time.monotonic()
            if delta > 0:
                await asyncio.sleep(delta)
            self.last = time.monotonic()


STEAM_LIMITER = Limiter(STEAM_BG_INTERVAL)


async def get_json(session, url, params=None, timeout: int = 10, retries: int = 2):
    for attempt in range(retries + 1):
        try:
            async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
                if resp.status == 200:
                    return await resp.json(content_type=None)
                if resp.status in (429, 500, 502, 503, 504):
                    await asyncio.sleep(2.0 * (attempt + 1))
                    continue
                return None
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as e:
            log.warning("HTTP error %s: %s", url, e)
            await asyncio.sleep(0.5 * (attempt + 1))
    return None


def _region_cc(region: str) -> str:
    return REGIONS.get(region, REGIONS["by"]).get("cc", "az")


# ----------------------------- Steam -----------------------------
async def get_steam_details(session, app_id, region: str = "by", background: bool = False, extra_filters: str = ""):
    if not app_id:
        return None
    if background:
        await STEAM_LIMITER.wait()
    filters = "basic,price_overview" + (f",{extra_filters}" if extra_filters else "")
    data = await get_json(session, STEAM_APPDETAILS, {
        "appids": str(app_id), "cc": _region_cc(region), "l": "russian", "filters": filters
    }, timeout=8)
    if not isinstance(data, dict):
        return None
    entry = data.get(str(app_id)) or {}
    if not entry.get("success"):
        return None
    info = entry.get("data") or {}
    po = info.get("price_overview")
    screenshots = [s.get("path_full") for s in (info.get("screenshots") or []) if s.get("path_full")]
    
    if po:
        return {"name": info.get("name"), "final": round(po.get("final", 0) / 100.0, 2),
                "initial": round(po.get("initial", 0) / 100.0, 2), "discount": int(po.get("discount_percent", 0)),
                "screenshots": screenshots}
    if info.get("is_free"):
        return {"name": info.get("name"), "final": 0.0, "initial": 0.0, "discount": 0, "screenshots": screenshots}
    return {"name": info.get("name"), "final": None, "initial": None, "discount": 0, "screenshots": screenshots}


# ----------------------------- поиск -----------------------------
BAD_WORDS = ("soundtrack", "ost", "artbook", "art book", "dlc", "demo", "season pass",
             "upgrade", "wallpaper", "bonus content", "playtest", "dedicated server")


def norm_text(s: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", s.lower()).split())


def score_name(query: str, name: str) -> float:
    q, n = norm_text(query), norm_text(name)
    if not q or not n:
        return 0.0
    ratio = difflib.SequenceMatcher(None, q, n).ratio()
    if set(q.split()) <= set(n.split()):
        ratio += 0.25
    if n == q:
        ratio += 0.3
    elif n.startswith(q):
        ratio += 0.1
    return ratio


def is_junk(query: str, name: str) -> bool:
    nl, ql = name.lower(), query.lower()
    return any(re.search(rf"\b{re.escape(w)}\b", nl) and not re.search(rf"\b{re.escape(w)}\b", ql) for w in BAD_WORDS)


def build_queries(raw: str):
    cleaned = raw.strip(' "\'«»“”').strip()
    key = re.sub(r"\s+", " ", cleaned.lower())
    queries = []
    if key in ALIASES:
        queries.append(ALIASES[key])
    else:
        close = difflib.get_close_matches(key, ALIASES.keys(), n=1, cutoff=0.86)
        if close:
            queries.append(ALIASES[close[0]])
    queries.append(cleaned)
    seen, result = set(), []
    for q in queries:
        if q and q.lower() not in seen:
            seen.add(q.lower())
            result.append(q)
    return result


async def steam_search_candidates(session, query: str, region: str):
    is_cyr = bool(re.search("[а-яА-ЯёЁ]", query))
    params = {"term": query, "l": "russian" if is_cyr else "english", "cc": _region_cc(region)}
    data = await get_json(session, STEAM_SEARCH, params, timeout=8)
    items = data.get("items", []) if isinstance(data, dict) else []
    res = []
    for it in items:
        if it.get("type", "app") != "app":
            continue
        name = it.get("name", "")
        if not name or is_junk(query, name):
            continue
        res.append((score_name(query, name), str(it.get("id", "")), name))
    res.sort(key=lambda x: -x[0])
    return res


# ----------------------------- ссылки/партнёрки -----------------------------
_RESOLVE_CACHE = {}


async def make_link(session, url: str, store: str) -> str:
    if not url or not AFFILIATES or not affiliate_template(store):
        return url
    target = url
    if url.startswith(CHEAPSHARK_REDIRECT):
        if url in _RESOLVE_CACHE:
            target = _RESOLVE_CACHE[url]
        else:
            try:
                async with session.get(url, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=8)) as r:
                    loc = r.headers.get("Location")
                    if loc:
                        _RESOLVE_CACHE[url] = target = loc
            except (aiohttp.ClientError, asyncio.TimeoutError):
                pass
    return wrap_affiliate(target, store)


# ----------------------------- цены -----------------------------
async def fetch_best_price(session, game_id, steam_app_id, region: str, only_steam: bool,
                           background: bool = False) -> Optional[Offer]:
    game_id = str(game_id)
    sid = str(steam_app_id) if steam_app_id else ""
    deals, cheapest_ever, candidates = [], None, []

    if game_id.startswith("steam_"):
        sid = game_id[6:]
    else:
        data = await get_json(session, f"{CHEAPSHARK}/games", {"id": game_id})
        if isinstance(data, dict):
            deals = data.get("deals") or []
            if not sid:
                sid = str((data.get("info") or {}).get("steamAppID") or "")
            raw = (data.get("cheapestPriceEver") or {}).get("price")
            if raw and region == "by":
                try:
                    cheapest_ever = float(raw)
                except ValueError:
                    pass

    steam_price = None
    if sid:
        d = await get_steam_details(session, sid, region, background=background)
        if d and d["final"] is not None:
            steam_price = d["final"]
            candidates.append((steam_price, "Steam", steam_link(sid), d["initial"]))

    if region == "by":
        for d in deals:
            store_id = str(d.get("storeID", ""))
            if store_id == "1" and steam_price is not None:
                continue
            if only_steam and store_id != "1":
                continue
            try:
                price = float(d.get("price"))
            except (TypeError, ValueError):
                continue
            try:
                initial = float(d.get("retailPrice"))
            except (TypeError, ValueError):
                initial = None
            candidates.append((price, STORES.get(store_id, "Магазин"), f"{CHEAPSHARK_REDIRECT}{d.get('dealID')}", initial))

    if not candidates:
        return None
    price, store, link, initial = min(candidates, key=lambda x: x[0])
    link = await make_link(session, link, store)
    return Offer(game_id=game_id, price=price, store=store, link=link, steam_app_id=sid,
                 cheapest_ever=cheapest_ever, initial=initial)


async def cheapshark_by_steam(session, app_id: str):
    data = await get_json(session, f"{CHEAPSHARK}/games", {"steamAppID": app_id})
    if isinstance(data, list) and data:
        return str(data[0].get("gameID"))
    return None


async def cheapshark_lookup(session, query: str, only_steam: bool, region: str) -> Optional[Offer]:
    data = await get_json(session, f"{CHEAPSHARK}/games", {"title": query, "limit": 25, "exact": 0})
    if not isinstance(data, list) or not data:
        return None
    scored = []
    for g in data:
        name = g.get("external", "")
        if is_junk(query, name):
            continue
        s = score_name(query, name)
        if s >= 0.65:
            scored.append((s, -len(name), g))
    if not scored:
        return None
    
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    g = scored[0][2]
    offer = await fetch_best_price(session, str(g.get("gameID")), g.get("steamAppID"), region, only_steam)
    if offer:
        offer.name = g.get("external", query)
    return offer


async def offer_from_steam_app(session, app_id: str, region: str, only_steam: bool, name_hint: str = "") -> Optional[Offer]:
    d = await get_steam_details(session, app_id, region)
    if not d or d["final"] is None:
        return None
    clean = d["name"] or name_hint
    if not only_steam and region == "by":
        cs_id = await cheapshark_by_steam(session, app_id)
        if cs_id:
            offer = await fetch_best_price(session, cs_id, app_id, region, False)
            if offer:
                offer.name = clean
                return offer
    link = await make_link(session, steam_link(app_id), "Steam")
    return Offer(game_id=f"steam_{app_id}", name=clean, price=d["final"], store="Steam", link=link,
                 steam_app_id=app_id, initial=d["initial"])


async def search_game(title: str, only_steam: bool = False, region: str = "by") -> Optional[Offer]:
    queries = build_queries(title)
    async with new_session() as session:
        tried = set()
        for q in queries:
            for score, app_id, name in (await steam_search_candidates(session, q, region))[:4]:
                if score < 0.45 or not app_id or app_id in tried:
                    continue
                tried.add(app_id)
                offer = await offer_from_steam_app(session, app_id, region, only_steam, name)
                if offer:
                    return offer
        for q in queries:
            offer = await cheapshark_lookup(session, q, only_steam, region)
            if offer:
                return offer
    return None


def verdict_code(price: float, initial: Optional[float], low: Optional[float]) -> Optional[str]:
    if price is None or price <= 0:
        return None
    if low is not None and low > 0:
        if price <= low * 1.03:
            return "best"
        if price <= low * 1.25:
            return "good"
        return "wait"
    if initial and initial > price and (1 - price / initial) >= 0.5:
        return "good"
    return None


# ----------------------------- inline-поиск и сравнение регионов -----------------------------
async def inline_search(query: str, region: str, limit: int = 3):
    async with new_session() as session:
        cands = []
        for q in build_queries(query):
            cands = [c for c in await steam_search_candidates(session, q, region) if c[0] >= 0.4]
            if cands:
                break
        top = cands[:limit + 1]
        details = await asyncio.gather(*(get_steam_details(session, aid, region) for _, aid, _ in top))
        out = []
        for (_, aid, name), d in zip(top, details):
            if d and d["final"] is not None:
                out.append({"app_id": aid, "name": d["name"] or name, "final": d["final"],
                            "initial": d["initial"], "discount": d["discount"], "url": steam_link(aid)})
            if len(out) >= limit:
                break
        return out


async def find_steam_app(query: str, region: str = "by"):
    for r in (region, "by", "kz", "ua"):
        res = await inline_search(query, r, limit=1)
        if res:
            return res[0]
    return None


_RATES = {"ts": 0.0, **FALLBACK_RATES}


async def get_rates(session):
    if time.time() - _RATES["ts"] < 43200:
        return _RATES
    data = await get_json(session, ER_API, timeout=8, retries=1)
    try:
        _RATES["RUB"] = float(data["rates"]["RUB"])
        _RATES["KZT"] = float(data["rates"]["KZT"])
        _RATES["UAH"] = float(data["rates"]["UAH"])
        _RATES["ts"] = time.time()
    except (TypeError, KeyError, ValueError):
        _RATES["ts"] = time.time() - 43200 + 600
    return _RATES


async def compare_regions(app_id: str):
    """Возвращает полный список по всем регионам REGIONS (включая недоступные), с пересчётом в USD."""
    async with new_session() as session:
        regs = list(REGIONS.keys())
        details, rates = await asyncio.gather(
            asyncio.gather(*(get_steam_details(session, app_id, r) for r in regs)), get_rates(session))
        out = []
        game_name = next((d["name"] for d in details if d and d.get("name")), "")
        for r, d in zip(regs, details):
            if d and d["final"] is not None and d["final"] > 0:
                if r == "by":
                    usd = d["final"]
                elif r == "ru":
                    usd = d["final"] / rates["RUB"]
                elif r == "kz":
                    usd = d["final"] / rates["KZT"]
                else:
                    usd = d["final"] / rates["UAH"]
                out.append({
                    "region": r, "available": True, "price": d["final"],
                    "initial": d.get("initial") or d["final"], "discount": d.get("discount") or 0,
                    "usd": round(usd, 2), "name": d["name"] or game_name,
                })
            else:
                out.append({
                    "region": r, "available": False, "price": None, "initial": None,
                    "discount": 0, "usd": None, "name": game_name,
                })
        return out


# ----------------------------- топ скидок и подборки -----------------------------
_TOP_CACHE = {}

async def fetch_top_deals(region: str = "by"):
    cached = _TOP_CACHE.get(region)
    if cached and time.time() - cached[0] < 900 and len(cached[1]) >= 16:
        return random.sample(cached[1], 8)

    async with new_session() as session:
        page = random.randint(0, 4)
        data = await get_json(session, f"{CHEAPSHARK}/deals", {
            "storeID": "1",
            "onSale": 1,
            "sortBy": random.choice(["DealRating", "Savings", "Metacritic"]),
            "steamRating": 75,
            "pageNumber": page,
            "pageSize": 60,
        })
        if not isinstance(data, list):
            data = []
        random.shuffle(data)

        apps, seen = [], set()
        for d in data:
            aid = str(d.get("steamAppID") or "")
            if aid and aid not in seen:
                seen.add(aid)
                apps.append((aid, d))
            if len(apps) >= 30:
                break

        sem = asyncio.Semaphore(4)

        async def one(aid, d):
            async with sem:
                det = await get_steam_details(session, aid, region)
            if det and det["final"] is not None:
                if det["discount"] < 30 or det["final"] <= 0:
                    return None
                return {
                    "title": det["name"] or d.get("title", ""),
                    "final": det["final"],
                    "initial": det["initial"],
                    "discount": det["discount"],
                    "app_id": aid,
                    "url": steam_link(aid),
                }
            if region == "by":
                try:
                    final = float(d.get("salePrice") or 0)
                    initial = float(d.get("normalPrice") or 0)
                    disc = int(round(float(d.get("savings") or 0)))
                except (TypeError, ValueError):
                    return None
                if final > 0 and disc >= 30:
                    return {
                        "title": d.get("title", ""),
                        "final": final,
                        "initial": initial,
                        "discount": disc,
                        "app_id": aid,
                        "url": steam_link(aid),
                    }
            return None

        results = [r for r in await asyncio.gather(*(one(a, d) for a, d in apps)) if r]

        # Запасной широкий пул из Steam Store (парсим app_id из results_html)
        if len(results) < 16:
            srch_url = "https://steampowered.com" + "/search/results/"
            srch = await get_json(session, srch_url, {
                "query": "",
                "start": random.choice([0, 25, 50, 75, 100, 125]),
                "count": 50,
                "specials": 1,
                "filter": "topsellers",
                "cc": _region_cc(region),
                "l": "russian",
                "infinite": 1,
            })
            html_blob = (srch or {}).get("results_html") or ""
            extra_ids = []
            for m in re.finditer(r'data-ds-appid="(\d+)"', html_blob):
                aid = m.group(1)
                if aid not in seen:
                    seen.add(aid)
                    extra_ids.append(aid)
            random.shuffle(extra_ids)
            for aid in extra_ids[:20]:
                det = await get_steam_details(session, aid, region)
                if det and det["final"] and det["final"] > 0 and det["discount"] >= 30:
                    results.append({
                        "title": det["name"] or f"App {aid}",
                        "final": det["final"],
                        "initial": det["initial"],
                        "discount": det["discount"],
                        "app_id": aid,
                        "url": steam_link(aid),
                    })

        # Второй запасной источник (featuredcategories + обязательное перемешивание)
        if len(results) < 8:
            feat_url = "https://steampowered.com" + "/api/featuredcategories"
            feat = await get_json(session, feat_url, {"cc": _region_cc(region), "l": "russian"})
            for it in ((feat or {}).get("specials") or {}).get("items") or []:
                disc = int(it.get("discount_percent") or 0)
                final = round((it.get("final_price") or 0) / 100.0, 2)
                initial = round((it.get("original_price") or 0) / 100.0, 2)
                aid = str(it.get("id") or "")
                if aid and aid not in seen and disc >= 30 and final > 0:
                    seen.add(aid)
                    results.append({
                        "title": it.get("name", ""),
                        "final": final,
                        "initial": initial,
                        "discount": disc,
                        "app_id": aid,
                        "url": steam_link(aid),
                    })

    random.shuffle(results)
    if results:
        _TOP_CACHE[region] = (time.time(), results)
        return random.sample(results, min(8, len(results)))
    return []


async def fetch_curated_deals(kind: str, region: str = "by"):
    """Подборки 'coop' (С другом) и 'lowpc' (Слабый ПК) с проверкой живых скидок."""
    source = COOP_APPS if kind == "coop" else LOW_SPEC_APPS
    sample = random.sample(source, min(22, len(source)))
    sem = asyncio.Semaphore(4)
    
    async with new_session() as session:
        async def check(aid, hint):
            async with sem:
                det = await get_steam_details(session, aid, region)
                if not det or det["final"] is None or det["final"] <= 0:
                    return None
                return {
                    "title": det["name"] or hint, "final": det["final"],
                    "initial": det["initial"] or det["final"], "discount": det["discount"] or 0,
                    "app_id": aid, "url": steam_link(aid),
                }
                
        items = [x for x in await asyncio.gather(*(check(a, h) for a, h in sample)) if x]
        on_sale = [x for x in items if x["discount"] >= 20]
        on_sale.sort(key=lambda x: -x["discount"])
        if len(on_sale) >= 8:
            return on_sale[:8]
        others = [x for x in items if x["discount"] < 20]
        return (on_sale + others)[:8]


# ----------------------------- раздачи -----------------------------
_FREE_CACHE = {"ts": 0.0, "items": []}


def _parse_iso(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


async def _epic_free(session):
    data = await get_json(session, EPIC_FREE, {"locale": "ru", "country": "RU", "allowCountries": "RU"})
    out = []
    try:
        elements = data["data"]["Catalog"]["searchStore"]["elements"]
    except (TypeError, KeyError):
        return out
    now = datetime.now(timezone.utc)
    
    for el in elements:
        try:
            for grp in (el.get("promotions") or {}).get("promotionalOffers") or []:
                for offer in grp.get("promotionalOffers") or []:
                    if (offer.get("discountSetting") or {}).get("discountPercentage") != 0:
                        continue
                    start, end = _parse_iso(offer.get("startDate")), _parse_iso(offer.get("endDate"))
                    if (start and start > now) or (end and end < now):
                        continue
                    
                    slug = el.get("productSlug") or next(
                        (m.get("pageSlug") for m in (el.get("offerMappings") or []) if m.get("pageSlug")), None
                    ) or next((m.get("pageSlug") for m in ((el.get("catalogNs") or {}).get("mappings") or [])
                               if m.get("pageSlug")), None)
                    
                    url = f"https://store.epicgames.com/ru/p/{slug}" if slug else "https://store.epicgames.com/ru/free-games"
                    image = next((i.get("url") for i in (el.get("keyImages") or [])
                                  if i.get("type") in ("OfferImageWide", "Thumbnail")), None)
                    worth = (((el.get("price") or {}).get("totalPrice") or {}).get("fmtPrice") or {}).get("originalPrice", "")
                    
                    out.append({"title": el.get("title", ""), "worth": worth, "store": "Epic Games Store",
                                "url": await make_link(session, url, "Epic Games Store"), "image": image,
                                "end": end.strftime("%d.%m %H:%M UTC") if end else ""})
        except Exception as e:
            log.warning("Epic parse error: %s", e)
    return out


async def _gamerpower_free(session):
    data = await get_json(session, GAMERPOWER, {"platform": "pc", "type": "game", "sort-by": "date"})
    out = []
    if not isinstance(data, list):
        return out
    for g in data:
        if g.get("status") != "Active" or g.get("type") != "Game":
            continue
        title = re.sub(r"\s*\([^()]*\)\sgiveaway\s*$|\sgiveaway\s*$", "", g.get("title", ""), flags=re.I).strip()
        plats = [p.strip() for p in (g.get("platforms") or "").split(",") if p.strip() and p.strip().lower() != "pc"]
        worth, end = g.get("worth") or "", g.get("end_date") or ""
        out.append({"title": title, "worth": "" if worth == "N/A" else worth, "store": ", ".join(plats) or "PC",
                    "url": g.get("open_giveaway_url") or g.get("gamerpower_url") or "",
                    "image": g.get("image") or g.get("thumbnail"), "end": "" if end == "N/A" else end})
    return out


async def _steam_free(session):
    data = await get_json(session, STEAM_FEATURED, {"cc": "us", "l": "english"})
    out = []
    try:
        items = data["specials"]["items"]
    except (TypeError, KeyError):
        return out
    for it in items:
        if it.get("discount_percent") == 100 and it.get("final_price") == 0 and it.get("id"):
            orig = (it.get("original_price") or 0) / 100.0
            out.append({"title": it.get("name", ""), "worth": f"{orig}$" if orig else "", "store": "Steam",
                        "url": steam_link(it["id"]), "image": it.get("large_capsule_image") or steam_header_url(it["id"]), "end": ""})
    return out


async def _cheapshark_free(session):
    data = await get_json(session, f"{CHEAPSHARK}/deals", {"upperPrice": 0, "pageSize": 25})
    out = []
    if not isinstance(data, list):
        return out
    for d in data:
        try:
            if float(d.get("salePrice", 1)) != 0 or float(d.get("normalPrice", 0)) <= 0:
                continue
        except ValueError:
            continue
        out.append({"title": d.get("title", ""), "worth": f"{d.get('normalPrice')}$",
                    "store": STORES.get(str(d.get("storeID", "")), "Магазин"),
                    "url": f"{CHEAPSHARK_REDIRECT}{d.get('dealID')}", "image": d.get("thumb"), "end": ""})
    return out


async def fetch_free_games(force: bool = False):
    if not force and time.time() - _FREE_CACHE["ts"] < 600 and _FREE_CACHE["items"]:
        return _FREE_CACHE["items"]
    async with new_session() as session:
        results = await asyncio.gather(_epic_free(session), _steam_free(session), _gamerpower_free(session),
                                       _cheapshark_free(session), return_exceptions=True)
        merged, seen = [], set()
        for res in results:
            if isinstance(res, Exception):
                log.warning("Источник раздач упал: %s", res)
                continue
            for it in res:
                key = re.sub(r"[^a-z0-9а-я]", "", it["title"].lower())
                if key and key not in seen:
                    seen.add(key)
                    it["id"] = f"free:{key}"
                    merged.append(it)
        _FREE_CACHE.update(ts=time.time(), items=merged)
        return merged


# ----------------------------- вишлист Steam -----------------------------
async def parse_steam_wishlist(profile_url: str, region: str, skip_ids: set, limit: int, background: bool = False):
    cleaned = profile_url.strip().rstrip("/")
    steam_id64, vanity = None, None
    m_profile = re.search(r"steamcommunity\.com/profiles/(\d+)", cleaned)
    m_id = re.search(r"steamcommunity\.com/id/([^/?#]+)", cleaned)
    
    if m_profile:
        steam_id64 = m_profile.group(1)
    elif m_id:
        vanity = m_id.group(1)
    elif cleaned.isdigit() and len(cleaned) >= 15:
        steam_id64 = cleaned
    else:
        vanity = cleaned

    async with new_session() as session:
        if not steam_id64 and vanity:
            try:
                async with session.get(f"https://steamcommunity.com/id/{vanity}/?xml=1", timeout=aiohttp.ClientTimeout(total=8)) as resp:
                    if resp.status == 200:
                        m = re.search(r"<steamID64>(\d+)</steamID64>", await resp.text())
                        if m:
                            steam_id64 = m.group(1)
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                log.warning("Ошибка резолва профиля Steam: %s", e)

        if not steam_id64:
            return None, "wish_err_profile", 0

        data = await get_json(session, STEAM_WISHLIST, {"steamid": steam_id64}, timeout=12)
        if not isinstance(data, dict):
            return None, "wish_err_private", 0
            
        items = (data.get("response") or {}).get("items") or []
        if not items:
            return None, "wish_err_empty", 0

        prepared = []
        for idx, it in enumerate(items):
            pr = int(it.get("priority", 0) or 0)
            prepared.append((pr if pr > 0 else 10 ** 6 + idx, str(it.get("appid"))))
            
        prepared.sort(key=lambda x: x[0])
        total = len(prepared)
        todo = [(p, aid) for p, aid in prepared if aid not in skip_ids][:limit]
        
        sem = asyncio.Semaphore(5)
        
        async def one(pr, aid):
            async with sem:
                d = await get_steam_details(session, aid, region, background=background)
                return (pr, aid, (d or {}).get("name") or f"App {aid}", (d or {}).get("final"))
                
        games = sorted(await asyncio.gather(*(one(p, aid) for p, aid in todo)), key=lambda x: x[0])
        return games, None, total


# ----------------------------- карточки-картинки (Pillow) -----------------------------
try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


_CARD_CACHE = {}


def _font(size):
    for p in ("DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def _draw_card(header_bytes: bytes, price_text: str, old_text: str, discount: int, store: str) -> bytes:
    img = Image.open(io.BytesIO(header_bytes)).convert("RGBA")
    img = img.resize((img.width * 2, img.height * 2))
    w, h = img.size
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rectangle([0, h - 120, w, h], fill=(10, 14, 20, 215))
    
    if discount:
        od.rectangle([0, h - 120, 170, h], fill=(76, 175, 80, 255))
        
    img = Image.alpha_composite(img, overlay)
    d = ImageDraw.Draw(img)
    x = 24
    
    if discount:
        d.text((24, h - 92), f"-{discount}%", font=_font(52), fill=(255, 255, 255, 255))
        x = 196
        
    d.text((x, h - 100), price_text, font=_font(54), fill=(255, 255, 255, 255))
    
    if old_text:
        ow = d.textlength(price_text, font=_font(54))
        ox = x + ow + 22
        d.text((ox, h - 82), old_text, font=_font(32), fill=(150, 160, 170, 255))
        d.line([(ox, h - 64), (ox + d.textlength(old_text, font=_font(32)), h - 64)], fill=(150, 160, 170, 255), width=3)
        
    if store:
        sw = d.textlength(store, font=_font(28))
        d.text((w - sw - 20, h - 64), store, font=_font(28), fill=(190, 200, 210, 255))
        
    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=88)
    return out.getvalue()


async def render_card(app_id: str, price_text: str, old_text: str, discount: int, store: str) -> Optional[bytes]:
    if not HAS_PIL or not app_id:
        return None
    key = (app_id, price_text, old_text, discount, store)
    if key in _CARD_CACHE:
        return _CARD_CACHE[key]
    try:
        async with new_session() as session:
            async with session.get(steam_header_url(app_id), timeout=aiohttp.ClientTimeout(total=8)) as r:
                if r.status != 200:
                    return None
                header = await r.read()
                data = await asyncio.to_thread(_draw_card, header, price_text, old_text, discount, store)
    except Exception as e:
        log.warning("render_card failed: %s", e)
        return None
        
    if len(_CARD_CACHE) > 200:
        _CARD_CACHE.clear()
    _CARD_CACHE[key] = data
    return data


def _draw_regions_table(header_bytes: bytes, title: str, rows_data: list) -> bytes:
    """Генерирует витрину SteamDB с обложкой сверху и таблицей на 4 колонки снизу."""
    W = 920
    header_h = 330
    row_h = 64
    head_row_h = 54
    top_pad = 24
    bot_pad = 36
    H = header_h + top_pad + head_row_h + row_h * len(rows_data) + bot_pad
    canvas = Image.new("RGB", (W, H), (23, 33, 45))
    draw = ImageDraw.Draw(canvas)

    # Обложка игры сверху
    if header_bytes:
        hdr = Image.open(io.BytesIO(header_bytes)).convert("RGB").resize((W, header_h))
        canvas.paste(hdr, (0, 0))
        
    # Затемнение внизу обложки под заголовок
    overlay = Image.new("RGBA", (W, 110), (14, 20, 28, 225))
    canvas.paste(Image.alpha_composite(canvas.crop((0, header_h - 110, W, header_h)).convert("RGBA"), overlay).convert("RGB"),
                 (0, header_h - 110))
                 
    # Скидка и название игры
    avail_rows = [r for r in rows_data if r["available"]]
    disc = avail_rows[0]["discount"] if avail_rows else 0
    base_txt = ""
    if avail_rows and avail_rows[0]["initial"] > avail_rows[0]["price"]:
        base_txt = f"Базовая цена: {format_price(avail_rows[0]['initial'], avail_rows[0]['region'])}"
    short_title = title[:34] + ("..." if len(title) > 34 else "")
    draw.text((28, header_h - 92), short_title, font=_font(34), fill=(255, 255, 255))
    sub = f"Скидка: -{disc}%  |  {base_txt}" if disc else (base_txt or "Сравнение цен SteamDB")
    draw.text((28, header_h - 46), sub, font=_font(22), fill=(160, 210, 120) if disc else (175, 190, 205))

    # Таблица на 4 колонки
    y0 = header_h + top_pad
    cols = [28, 270, 520, 730]
    headers = ["Регион", "Цена", "В долларах", "Разница"]
    draw.rectangle([18, y0, W - 18, y0 + head_row_h], fill=(32, 47, 65))
    
    for cx, htxt in zip(cols, headers):
        draw.text((cx, y0 + 13), htxt, font=_font(23), fill=(143, 185, 225))

    base_usd = next((r["usd"] for r in avail_rows if r["region"] == "by"), avail_rows[0]["usd"] if avail_rows else 0)
    best_usd = min((r["usd"] for r in avail_rows), default=0)
    
    for idx, r in enumerate(rows_data):
        ry = y0 + head_row_h + idx * row_h
        bg = (27, 40, 56) if idx % 2 == 0 else (22, 32, 46)
        draw.rectangle([18, ry, W - 18, ry + row_h - 2], fill=bg)
        reg_label = {"by": "СНГ (CIS)", "ru": "Россия", "kz": "Казахстан", "ua": "Украина"}.get(r["region"], r["region"])
        draw.text((cols[0], ry + 18), reg_label, font=_font(24), fill=(235, 242, 248))
        
        if not r["available"]:
            draw.text((cols[1], ry + 18), "Недоступно", font=_font(23), fill=(130, 142, 155))
            draw.text((cols[2], ry + 18), "—", font=_font(23), fill=(130, 142, 155))
            draw.text((cols[3], ry + 18), "—", font=_font(23), fill=(130, 142, 155))
        else:
            p_str = format_price(r["price"], r["region"])
            u_str = f"${r['usd']:.2f}"
            is_best = r["usd"] == best_usd and len(avail_rows) > 1
            draw.text((cols[1], ry + 18), p_str, font=_font(24), fill=(135, 225, 95) if is_best else (255, 255, 255))
            draw.text((cols[2], ry + 18), u_str, font=_font(24), fill=(210, 222, 232))
            
            if r["region"] == "by":
                diff_txt, diff_col = "база", (165, 180, 195)
            elif base_usd > 0:
                pct = round((r["usd"] / base_usd - 1) * 100)
                if pct < 0:
                    diff_txt, diff_col = f"{pct}%", (110, 225, 90)
                elif pct > 0:
                    diff_txt, diff_col = f"+{pct}%", (245, 110, 110)
                else:
                    diff_txt, diff_col = "0%", (165, 180, 195)
            else:
                diff_txt, diff_col = "—", (165, 180, 195)
            draw.text((cols[3], ry + 18), diff_txt, font=_font(24), fill=diff_col)

    draw.text((W - 265, H - 28), "@LoviSkidkuNowBot", font=_font(19), fill=(115, 135, 155))
    out = io.BytesIO()
    canvas.save(out, "JPEG", quality=90)
    return out.getvalue()


async def render_regions_card(app_id: str, title: str, rows_data: list) -> Optional[bytes]:
    if not HAS_PIL or not app_id or not rows_data:
        return None
    header = b""
    try:
        async with new_session() as session:
            async with session.get(steam_header_url(app_id), timeout=aiohttp.ClientTimeout(total=8)) as r:
                if r.status == 200:
                    header = await r.read()
        return await asyncio.to_thread(_draw_regions_table, header, title, rows_data)
    except Exception as e:
        log.warning("render_regions_card failed: %s", e)
        return None


# ----------------------------- хардкорная викторина -----------------------------
def _crop_screenshot(img_bytes: bytes) -> bytes:
    """Вырезает центрально-случайный фрагмент скриншота (60% размера), обрезая HUD по краям."""
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    w, h = img.size
    cw, ch = int(w * 0.62), int(h * 0.62)
    x0 = random.randint(int(w * 0.12), max(int(w * 0.12), w - cw - int(w * 0.12)))
    y0 = random.randint(int(h * 0.12), max(int(h * 0.12), h - ch - int(h * 0.12)))
    cropped = img.crop((x0, y0, x0 + cw, y0 + ch)).resize((960, 540))
    out = io.BytesIO()
    cropped.save(out, "JPEG", quality=88)
    return out.getvalue()


async def fetch_quiz_round():
    """-> {'app_id','title','options':[(aid,title),...],'photo':bytes} или None."""
    if not HAS_PIL:
        return None
    group = random.choice(QUIZ_GROUPS)
    options = random.sample(group, min(4, len(group)))
    target_id, target_title = random.choice(options)
    async with new_session() as session:
        det = await get_steam_details(session, target_id, "by", extra_filters="screenshots")
        shots = (det or {}).get("screenshots") or []
        if not shots:
            return None
        shot_url = random.choice(shots[:8])
        try:
            async with session.get(shot_url, timeout=aiohttp.ClientTimeout(total=10)) as r:
                if r.status != 200:
                    return None
                raw = await r.read()
        except Exception:
            return None
        photo = await asyncio.to_thread(_crop_screenshot, raw)
        random.shuffle(options)
        return {"app_id": target_id, "title": target_title, "options": options, "photo": photo}
        
# ----------------------------- генератор TikTok-карусели (6 слайдов x 6 регионов) -----------------------------
CAROUSEL_REGIONS = [
    ("by", "CIS", "$", False),
    ("ru", "RU", "₽", True),
    ("de", "EU", "€", True),
    ("br", "BR", "R$", True),
    ("ua", "UA", "₴", True),
    ("kz", "KZ", "₸", True),
]


def _fmt_carousel_price(val: Optional[float], sym: str, after: bool) -> str:
    if val is None or val <= 0:
        return "No data"
    if sym in ("₽", "₸", "₴"):
        num = f"{int(round(val)):,}".replace(",", " ")
    else:
        num = f"{val:.2f}".replace(".", ",")
    return f"{num} {sym}" if after else f"{sym} {num}"


def _make_winter_bg(W: int = 1080, H: int = 1920):
    base = Image.new("RGB", (W, H), (22, 34, 52))
    draw = ImageDraw.Draw(base)
    for y in range(H):
        t = y / H
        r = int(20 + 18 * (1 - t))
        g = int(32 + 26 * (1 - t))
        b = int(50 + 38 * (1 - t))
        draw.line([(0, y), (W, y)], fill=(r, g, b))
    rng = random.Random(42)
    for _ in range(180):
        sx = rng.randint(0, W)
        sy = rng.randint(0, H)
        rad = rng.choice([2, 2, 3, 4, 5])
        col = rng.choice([(185, 205, 230), (215, 230, 245), (140, 165, 195)])
        draw.ellipse([sx - rad, sy - rad, sx + rad, sy + rad], fill=col)
    return base

def _draw_carousel_slides(date_label: str, items: list) -> list:
    """Рисует 7 слайдов карусели: обложка + 3×(2 игры) + CTA.
    Секретная игра (is_secret=True) сильно размывается и затемняется,
    чтобы название нельзя было прочитать."""
    W, H = 1080, 1920
    bg = _make_winter_bg(W, H)
    slides = []

    # ============================================================
    # СЛАЙД 1: ОБЛОЖКА (БЕЗ РЕКЛАМЫ)
    # ============================================================
    s1 = bg.copy().convert("RGBA")
    ov1 = Image.new("RGBA", (W, H), (10, 16, 26, 70))
    s1 = Image.alpha_composite(s1, ov1)
    d1 = ImageDraw.Draw(s1)

    t1 = "СКИДКИ STEAM"
    tw1 = d1.textlength(t1, font=_font(96))
    d1.text(((W - tw1) / 2, 330), t1, font=_font(96), fill=(255, 255, 255, 255))

    t2 = "ЛУЧШИЕ ПРЕДЛОЖЕНИЯ ДНЯ • 6 РЕГИОНОВ"
    tw2 = d1.textlength(t2, font=_font(32))
    d1.text(((W - tw2) / 2, 465), t2, font=_font(32), fill=(225, 235, 245, 255))

    cx, cy, rad = W // 2, 930, 235
    d1.ellipse([cx - rad, cy - rad, cx + rad, cy + rad],
               fill=(24, 58, 92, 245), outline=(110, 165, 215, 255), width=8)
    d1.ellipse([cx + 25, cy - 105, cx + 145, cy + 15], fill=(255, 255, 255, 255))
    d1.ellipse([cx + 50, cy - 80, cx + 120, cy - 10], fill=(24, 58, 92, 255))
    d1.ellipse([cx + 65, cy - 65, cx + 105, cy - 25], fill=(255, 255, 255, 255))
    d1.ellipse([cx - 55, cy + 25, cx + 45, cy + 125], fill=(255, 255, 255, 255))
    d1.ellipse([cx - 35, cy + 45, cx + 25, cy + 105], fill=(24, 58, 92, 255))
    d1.line([(cx + 80, cy - 45), (cx - 5, cy + 75)], fill=(255, 255, 255, 255), width=42)
    d1.line([(cx - 210, cy + 15), (cx - 10, cy + 80)], fill=(255, 255, 255, 255), width=36)

    discs = sorted(
        {f"-{it['discount']}%" for it in items if it.get("discount")},
        key=lambda s: int(s.strip("-%")), reverse=True
    )[:4]
    while len(discs) < 4:
        discs.append("-75%")

    badge_coords = [(130, 660), (745, 765), (125, 1140), (745, 1185)]
    for (bx, by), btxt in zip(badge_coords, discs):
        d1.rounded_rectangle([bx, by, bx + 205, by + 76], radius=12, fill=(104, 159, 56, 255))
        bw = d1.textlength(btxt, font=_font(44))
        d1.text((bx + (205 - bw) / 2, by + 13), btxt, font=_font(44), fill=(255, 255, 255, 255))

    dt = date_label.upper()
    dtw = d1.textlength(dt, font=_font(70))
    d1.text(((W - dtw) / 2, 1365), dt, font=_font(70), fill=(255, 255, 255, 255))

    sub1 = "ЛИСТАЙ ДО КОНЦА  •  СЮРПРИЗ НА 6 СЛАЙДЕ ★"
    sw1 = d1.textlength(sub1, font=_font(28))
    d1.text(((W - sw1) / 2, 1460), sub1, font=_font(28), fill=(165, 230, 120, 255))

    out1 = io.BytesIO()
    s1.convert("RGB").save(out1, "JPEG", quality=92)
    slides.append(out1.getvalue())

    # ============================================================
    # СЛАЙДЫ 2-6: ПО 2 ИГРЫ НА СЛАЙД
    # ============================================================
    for pair_idx in range(0, len(items), 2):
        pair = items[pair_idx:pair_idx + 2]
        sl = bg.copy().convert("RGBA")
        ov = Image.new("RGBA", (W, H), (10, 15, 24, 55))
        sl = Image.alpha_composite(sl, ov)
        dr = ImageDraw.Draw(sl)

        dr.text((70, 95), "СКИДКИ STEAM", font=_font(28), fill=(225, 235, 245, 255))
        rt = dt[:14]
        dr.text((W - 70 - dr.textlength(rt, font=_font(28)), 95),
                rt, font=_font(28), fill=(225, 235, 245, 255))

        y_slots = [220, 990]
        for idx_in_slide, it in enumerate(pair):
            y0 = y_slots[idx_in_slide]
            card_w, card_h = 940, 440
            x0 = (W - card_w) // 2
            is_secret = it.get("secret", False)

            # --- 1. Обложка игры ---
            hdr = Image.open(io.BytesIO(it["header"])).convert("RGBA").resize((card_w, card_h))

            if is_secret:
                # РАЗМЫВАЕМ и ЗАТЕМНЯЕМ обложку, чтобы название не читалось
                hdr = hdr.filter(ImageFilter.GaussianBlur(radius=45))
                dark = Image.new("RGBA", hdr.size, (8, 12, 20, 225))
                hdr = Image.alpha_composite(hdr, dark)

                # Дополнительно скрываем центр широкой тёмной полосой
                band_h = int(card_h * 0.60)
                band_y = (card_h - band_h) // 2
                band = Image.new("RGBA", (card_w, band_h), (8, 12, 20, 190))
                hdr.paste(band, (0, band_y), band)

            sl.paste(hdr, (x0, y0), hdr)   # <--- пастим УЖЕ размытую/затемнённую

            # --- 2. Секретная игра: плашка с замком ---
            if is_secret:
                box_w, box_h = 760, 155
                bx0 = x0 + (card_w - box_w) // 2
                by0 = y0 + (card_h - box_h) // 2 - 20
                dr.rounded_rectangle([bx0, by0, bx0 + box_w, by0 + box_h],
                                     radius=18, fill=(16, 24, 38, 235),
                                     outline=(104, 159, 56, 255), width=4)

                # Векторная иконка замка слева от заголовка
                lx, ly = bx0 + 82, by0 + 26
                dr.arc([lx + 4, ly, lx + 26, ly + 22], start=180, end=360,
                       fill=(255, 215, 64, 255), width=4)
                dr.rounded_rectangle([lx, ly + 11, lx + 30, ly + 33], radius=4,
                                     fill=(255, 215, 64, 255))
                dr.ellipse([lx + 12, ly + 18, lx + 18, ly + 24], fill=(16, 24, 38, 255))

                st1 = "НАЗВАНИЕ СКРЫТО (БАГ ЦЕНЫ)"
                st2 = "УЖЕ ВЫЛОЖИЛИ В ТГ: @LoviSkidkuChannel"
                dr.text((lx + 46, by0 + 28), st1, font=_font(30), fill=(255, 255, 255, 255))
                dr.text((bx0 + (box_w - dr.textlength(st2, font=_font(28))) / 2, by0 + 86),
                        st2, font=_font(28), fill=(165, 230, 120, 255))

            # --- 3. Бейдж скидки ---
            disc_txt = f"-{it['discount']}%"
            bx, by = x0 + 230, y0 + card_h - 32
            dr.rounded_rectangle([bx, by, bx + 175, by + 68], radius=10,
                                 fill=(104, 159, 56, 255))
            bw = dr.textlength(disc_txt, font=_font(40))
            dr.text((bx + (175 - bw) / 2, by + 11), disc_txt, font=_font(40),
                    fill=(255, 255, 255, 255))

            # --- 4. Подпись под обложкой ---
            if is_secret:
                dr.rounded_rectangle([x0, y0 + card_h + 68, x0 + 395, y0 + card_h + 126],
                                     radius=10, fill=(104, 159, 56, 255))
                dr.text((x0 + 28, y0 + card_h + 78), "?  ИГРА В ТГ-КАНАЛЕ",
                        font=_font(28), fill=(255, 255, 255, 255))
            else:
                gtitle = it["title"][:18] + ("..." if len(it["title"]) > 18 else "")
                dr.text((x0, y0 + card_h + 75), gtitle, font=_font(36),
                        fill=(255, 255, 255, 255))

            # --- 5. Панель цен по регионам ---
            px0, py0 = x0 + 425, y0 + card_h - 75
            px1, py1 = x0 + card_w - 18, py0 + 286
            panel = Image.new("RGBA", (px1 - px0, py1 - py0), (14, 22, 34, 215))
            sl.paste(Image.alpha_composite(sl.crop((px0, py0, px1, py1)), panel),
                     (px0, py0))

            for r_i, (code, label, p_str) in enumerate(it["prices"]):
                ry = py0 + 14 + r_i * 44
                dr.rounded_rectangle([px0 + 18, ry + 5, px0 + 74, ry + 35],
                                     radius=6, fill=(45, 68, 98, 255))
                lw = dr.textlength(label, font=_font(20))
                dr.text((px0 + 18 + (56 - lw) / 2, ry + 8), label,
                        font=_font(20), fill=(185, 215, 245, 255))
                col = (145, 160, 175, 255) if p_str == "No data" else (255, 255, 255, 255)
                dr.text((px0 + 92, ry + 2), p_str, font=_font(30), fill=col)

        out_s = io.BytesIO()
        sl.convert("RGB").save(out_s, "JPEG", quality=90)
        slides.append(out_s.getvalue())

    # ============================================================
    # СЛАЙД 7: ЕДИНСТВЕННЫЙ ПРИЗЫВ (CTA)
    # ============================================================
    s7 = bg.copy().convert("RGBA")
    ov7 = Image.new("RGBA", (W, H), (10, 16, 26, 85))
    s7 = Image.alpha_composite(s7, ov7)
    d7 = ImageDraw.Draw(s7)

    h1 = "УЗНАТЬ СКРЫТУЮ ИГРУ"
    d7.text(((W - d7.textlength(h1, font=_font(62))) / 2, 360),
            h1, font=_font(62), fill=(255, 255, 255, 255))

    lines_cta = [
        "В нашем ТГ-канале уже лежит пост с ней, а также:",
        "• Скрытые скидки до -95% и баги цен",
        "• Бесплатные раздачи игр за $0 (Steam / EGS)",
        "• Сравнение цен в СНГ, РФ и Казахстане",
    ]
    for i, ln in enumerate(lines_cta):
        col = (175, 225, 135, 255) if i == 0 else (230, 238, 248, 255)
        fnt = _font(34) if i == 0 else _font(32)
        d7.text(((W - d7.textlength(ln, font=fnt)) / 2, 500 + i * 75),
                ln, font=fnt, fill=col)

    d7.rounded_rectangle([110, 890, W - 110, 1080], radius=24, fill=(104, 159, 56, 255))
    c1 = "ЗАБРАТЬ СКРЫТУЮ ИГРУ В ТГ:"
    c2 = "@LoviSkidkuChannel"
    d7.text(((W - d7.textlength(c1, font=_font(30))) / 2, 920),
            c1, font=_font(30), fill=(235, 250, 225, 255))
    d7.text(((W - d7.textlength(c2, font=_font(54))) / 2, 980),
            c2, font=_font(54), fill=(255, 255, 255, 255))

    d7.rounded_rectangle([110, 1140, W - 110, 1330], radius=24,
                         fill=(32, 54, 82, 245), outline=(110, 165, 215, 255), width=4)
    b1 = "ПРОВЕРИТЬ ЦЕНУ СВОЕЙ ИГРЫ:"
    b2 = "@LoviSkidkuNowBot"
    d7.text(((W - d7.textlength(b1, font=_font(30))) / 2, 1170),
            b1, font=_font(30), fill=(185, 215, 245, 255))
    d7.text(((W - d7.textlength(b2, font=_font(54))) / 2, 1230),
            b2, font=_font(54), fill=(255, 255, 255, 255))

    out7 = io.BytesIO()
    s7.convert("RGB").save(out7, "JPEG", quality=92)
    slides.append(out7.getvalue())

    return slides


async def build_tiktok_carousel(date_label: str = ""):
    """Собирает 7-слайдовую карусель для TikTok: обложка + 3×(2 игры) + CTA.
    Возвращает (list[bytes] | None, caption: str)."""
    if not HAS_PIL:
        return None, ""
    if not date_label:
        date_label = datetime.now(timezone.utc).strftime("%d %B")

    deals = await fetch_top_deals("by")
    extra = await fetch_curated_deals("coop", "by")
    seen = {d["app_id"] for d in deals}
    for e in extra:
        if e["app_id"] not in seen and e.get("discount", 0) >= 25:
            deals.append(e)
            seen.add(e["app_id"])
    picked = deals[:14]
    if not picked:
        return None, ""

    sem = asyncio.Semaphore(5)

    async with new_session() as session:
        async def fetch_one(d):
            aid = d["app_id"]
            async with sem:
                # --- Обложка: пробуем несколько CDN ---
                hdr_bytes = b""
                cdn1 = f"https://cdn.akamai.steamstatic.com/steam/apps/{aid}/header.jpg"
                cdn2 = f"https://cdn.cloudflare.steamstatic.com/steam/apps/{aid}/header.jpg"
                for url_try in (steam_header_url(aid), cdn1, cdn2):
                    try:
                        async with session.get(url_try, timeout=aiohttp.ClientTimeout(total=8)) as r:
                            if r.status == 200:
                                hdr_bytes = await r.read()
                                if hdr_bytes:
                                    break
                    except Exception:
                        pass
                if not hdr_bytes:
                    return None

                # --- Цены по 6 регионам ---
                prices = []
                cis_ok = False
                for cc, label, sym, after in CAROUSEL_REGIONS:
                    api_cc = _region_cc(cc) if cc in REGIONS else cc
                    data = await get_json(session, STEAM_APPDETAILS, {
                        "appids": str(aid),
                        "cc": api_cc,
                        "l": "russian" if cc in ("ru", "by", "ua", "kz") else "english",
                        "filters": "price_overview",
                    }, timeout=7)
                    po = (((data or {}).get(str(aid)) or {}).get("data") or {}).get("price_overview")
                    val = round(po.get("final", 0) / 100.0, 2) if po else None
                    if cc == "by" and val and val > 0:
                        cis_ok = True
                    prices.append((cc, label, _fmt_carousel_price(val, sym, after)))

                if not cis_ok:
                    return None

                return {
                    "app_id": aid,
                    "title": d["title"],
                    "discount": d["discount"],
                    "header": hdr_bytes,
                    "prices": prices,
                    "secret": False,
                }

        raw_res = await asyncio.gather(*(fetch_one(d) for d in picked))

    enriched = [x for x in raw_res if x][:10]
    if not enriched:
        return None, ""

    # Секретной делаем игру с максимальной скидкой — её выносим в конец
    top_candidates = [i for i, x in enumerate(enriched) if x["discount"] >= 70] or list(range(len(enriched)))
    best_idx = random.choice(top_candidates)
    secret_item = enriched.pop(best_idx)
    secret_item["secret"] = True
    enriched.append(secret_item)

    slides = await asyncio.to_thread(_draw_carousel_slides, date_label, enriched)

    lines = [f"Зимняя распродажа Steam ({date_label}) 🎮\n\n9 хитов со скидками из подборки:\n"]
    for it in enriched[:-1]:
        lines.append(f"• {it['title']} — -{it['discount']}%")
    lines.append(
        f"• ❓ СЕКРЕТНАЯ ИГРА (-{secret_item['discount']}%) — "
        f"название и прямая ссылка уже в нашем ТГ: @LoviSkidkuChannel"
    )
    lines.append(
        "\n🤖 Проверить цену своей игры по регионам: @LoviSkidkuNowBot\n"
        "#steam #игры #скидки #распродажа #гейминг #steamsale"
    )
    lines.append(
        f"\n---\n💡 Подсказка для тебя (не копируй в TikTok): "
        f"скрытая 10-я игра — {secret_item['title']} (-{secret_item['discount']}%): "
        f"steampowered.com/app/{secret_item['app_id']}/"
    )
    return slides, "\n".join(lines)
