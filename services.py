"""Внешние API и бизнес-логика цен: Steam, CheapShark, Epic, GamerPower, курсы валют, карточки."""
import asyncio
import io
import logging
import random
import re
import time
import difflib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

import aiohttp

from config import (STORES, ALIASES, REGIONS, STEAM_BG_INTERVAL, FALLBACK_RATES, AFFILIATES,
                    affiliate_template, wrap_affiliate, steam_link, steam_header_url)

log = logging.getLogger("gamebot.services")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
}
CHEAPSHARK = "https://www.cheapshark.com/api/1.0"
CHEAPSHARK_REDIRECT = "https://www.cheapshark.com/redirect?dealID="
STEAM_SEARCH = "https://store.steampowered.com/api/storesearch"
STEAM_APPDETAILS = "https://store.steampowered.com/api/appdetails"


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


# ----------------------------- HTTP + лимитер Steam -----------------------------
class Limiter:
    """Ограничитель частоты для ФОНОВЫХ запросов к Steam (у Steam мягкий лимит ~200 запросов / 5 минут)."""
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


# ----------------------------- Steam -----------------------------
async def get_steam_details(session, app_id, region: str = "by", background: bool = False):
    """-> {'name','final','initial','discount'} либо None. final=None, если цены нет (не вышла/недоступна)."""
    if not app_id:
        return None
    if background:
        await STEAM_LIMITER.wait()
    data = await get_json(session, STEAM_APPDETAILS, {
        "appids": str(app_id), "cc": region, "l": "russian", "filters": "basic,price_overview"
    }, timeout=8)
    if not isinstance(data, dict):
        return None
    entry = data.get(str(app_id)) or {}
    if not entry.get("success"):
        return None
    info = entry.get("data") or {}
    po = info.get("price_overview")
    if po:
        return {"name": info.get("name"), "final": round(po.get("final", 0) / 100.0, 2),
                "initial": round(po.get("initial", 0) / 100.0, 2), "discount": int(po.get("discount_percent", 0))}
    if info.get("is_free"):
        return {"name": info.get("name"), "final": 0.0, "initial": 0.0, "discount": 0}
    return {"name": info.get("name"), "final": None, "initial": None, "discount": 0}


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
    params = {"term": query, "l": "russian" if is_cyr else "english", "cc": region if region in ("ru", "kz") else "us"}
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
    """Оборачивает ссылку в партнёрский шаблон. Для CheapShark сначала раскрывает редирект до магазина,
    иначе партнёрская сеть не засчитает переход."""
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
    """Лучшая цена. Для RU/KZ учитывается только Steam (в этих регионах цена в местной валюте)."""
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
    """Steam-приложение -> Offer. Для региона СНГ (без «только Steam») привязывает игру к CheapShark,
    чтобы цены сравнивались по всем магазинам."""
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
    """'best' | 'good' | 'wait' | None — оценка «стоит ли брать сейчас»."""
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
    res = await inline_search(query, region, limit=1)
    return res[0] if res else None


_RATES = {"ts": 0.0, **FALLBACK_RATES}


async def get_rates(session):
    if time.time() - _RATES["ts"] < 43200:
        return _RATES
    data = await get_json(session, "https://open.er-api.com/v6/latest/USD", timeout=8, retries=1)
    try:
        _RATES["RUB"], _RATES["KZT"] = float(data["rates"]["RUB"]), float(data["rates"]["KZT"])
        _RATES["ts"] = time.time()
    except (TypeError, KeyError, ValueError):
        _RATES["ts"] = time.time() - 43200 + 600  # повторить через 10 минут, пока — запасные курсы
    return _RATES


async def compare_regions(app_id: str):
    """-> [{'region','price','usd'}] по доступным регионам, цены приведены к USD."""
    async with new_session() as session:
        regs = list(REGIONS.keys())
        details, rates = await asyncio.gather(
            asyncio.gather(*(get_steam_details(session, app_id, r) for r in regs)), get_rates(session))
    out = []
    for r, d in zip(regs, details):
        if d and d["final"] is not None and d["final"] > 0:
            usd = d["final"] if r == "by" else d["final"] / rates["RUB" if r == "ru" else "KZT"]
            out.append({"region": r, "price": d["final"], "usd": round(usd, 2), "name": d["name"]})
    return out


# ----------------------------- топ скидок -----------------------------
_TOP_CACHE = {}


async def fetch_top_deals(region: str = "by"):
    cached = _TOP_CACHE.get(region)
    if cached and time.time() - cached[0] < 1800:
        return cached[1]
    async with new_session() as session:
        data = await get_json(session, f"{CHEAPSHARK}/deals", {
            "storeID": "1", "onSale": 1, "sortBy": "DealRating", "steamRating": 80, "pageSize": 60
        })
        if not isinstance(data, list):
            log.warning("CheapShark /deals returned %s", type(data).__name__)
            data = []

        apps, seen = [], set()
        for d in data:
            aid = str(d.get("steamAppID") or "")
            if aid and aid not in seen:
                seen.add(aid)
                apps.append((aid, d))
            if len(apps) >= 35:
                break

        sem = asyncio.Semaphore(2)

        async def one(aid, d):
            async with sem:
                det = await get_steam_details(session, aid, region)
            try:
                rating = int(d.get("steamRatingPercent") or 0)
            except (TypeError, ValueError):
                rating = 0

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
                    "rating": rating,
                }

            # Фолбэк для региона СНГ ($), если Steam appdetails не ответил (429 / таймаут)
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
                        "rating": rating,
                    }
            return None

        results = [r for r in await asyncio.gather(*(one(a, d) for a, d in apps)) if r]

        # Запасной источник: витрина скидок Steam напрямую, если CheapShark ничего не вернул
        if not results:
            cc = region if region in ("ru", "kz") else "us"
            feat = await get_json(session, "https://store.steampowered.com/api/featuredcategories",
                                  {"cc": cc, "l": "russian"})
            for it in ((feat or {}).get("specials") or {}).get("items") or []:
                disc = int(it.get("discount_percent") or 0)
                final = round((it.get("final_price") or 0) / 100.0, 2)
                initial = round((it.get("original_price") or 0) / 100.0, 2)
                aid = str(it.get("id") or "")
                if aid and disc >= 30 and final > 0:
                    results.append({
                        "title": it.get("name", ""),
                        "final": final,
                        "initial": initial,
                        "discount": disc,
                        "app_id": aid,
                        "url": steam_link(aid),
                        "rating": 0,
                    })

    strong = [r for r in results if r["discount"] >= 50]
    pool = strong if len(strong) >= 8 else results
    chosen = random.sample(pool, min(8, len(pool))) if pool else []
    if chosen:
        _TOP_CACHE[region] = (time.time(), chosen)
    return chosen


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
    data = await get_json(session, "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions",
                          {"locale": "ru", "country": "RU", "allowCountries": "RU"})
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
    """GamerPower покрывает Prime Gaming, GOG, itch.io, Ubisoft, Steam и др."""
    data = await get_json(session, "https://www.gamerpower.com/api/giveaways", {"platform": "pc", "type": "game", "sort-by": "date"})
    out = []
    if not isinstance(data, list):
        return out
    for g in data:
        if g.get("status") != "Active" or g.get("type") != "Game":
            continue
        title = re.sub(r"\s*\([^()]*\)\s*giveaway\s*$|\s*giveaway\s*$", "", g.get("title", ""), flags=re.I).strip()
        plats = [p.strip() for p in (g.get("platforms") or "").split(",") if p.strip() and p.strip().lower() != "pc"]
        worth, end = g.get("worth") or "", g.get("end_date") or ""
        out.append({"title": title, "worth": "" if worth == "N/A" else worth, "store": ", ".join(plats) or "PC",
                    "url": g.get("open_giveaway_url") or g.get("gamerpower_url") or "",
                    "image": g.get("image") or g.get("thumbnail"), "end": "" if end == "N/A" else end})
    return out


async def _steam_free(session):
    """Steam-акции «бесплатно навсегда» (скидка 100%) из витрины."""
    data = await get_json(session, "https://store.steampowered.com/api/featuredcategories", {"cc": "us", "l": "english"})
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
    for res in results:  # приоритет: Epic -> Steam -> GamerPower -> CheapShark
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
    """-> (games, error_key, total). games = [(priority, app_id, name, price)]; error_key — ключ i18n."""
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

        data = await get_json(session, "https://api.steampowered.com/IWishlistService/GetWishlist/v1/", {"steamid": steam_id64}, timeout=12)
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


# ----------------------------- карточки-картинки (Pillow, опционально) -----------------------------
try:
    from PIL import Image, ImageDraw, ImageFont
    HAS_PIL = True
except ImportError:  # без Pillow бот просто шлёт обычную обложку Steam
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
    """Фирменная карточка скидки. None, если Pillow не установлен или обложку не удалось скачать."""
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
