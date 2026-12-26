import json

import httpx
import pytest

from sapo.precios import Offer, listing, offers, same, sure, verdict


def amazon(*rows):
    return "".join(f'<div data-component-type="s-search-result"><h2 class="a"><span>{n}</span></h2><span class="a-price" data-a-size="xl"><span class="a-offscreen">${p}</span></span></div>' for n, p in rows)


def walmart(*rows):
    items = [{"name": n, "price": p, "availabilityStatusV2": {"value": s}} for n, p, s in rows]
    data = {"props": {"pageProps": {"initialData": {"searchResult": {"itemStacks": [{"items": items}]}}}}}
    return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'


def liverpool(*rows):
    return "".join(json.dumps(f'{{"title":"{n}","priceInfo":{{"salePrice":{p},"listPrice":{{"price":9999}},"promoPrice":{{"price":{q}}}}}}}') for n, p, q in rows)


def net(**pages):
    async def get(url, params=None, kind="json"):
        for name, page in pages.items():
            if name in url:
                if isinstance(page, Exception):
                    raise page
                return page
        return ""

    return get


@pytest.mark.parametrize(
    ("product", "title", "ok"),
    [
        ("Sony WH-1000XM5", "Audífonos Over-Ear WH1000XM5 Sony", True),
        ("Sony WH-1000XM5", "Sony WH-1000XM4 Audífonos", False),
        ("Sony WH-1000XM5", "Funda para Sony WH-1000XM5", False),
        ("iPhone 16 128 GB", "APPLE IPHONE 16 128GB - WHITE", True),
        ("iPhone 16 128 GB", "Apple iPhone 16e 128GB", False),
        ("PlayStation 5 Slim", "PlayStation 4 Slim 500GB", False),
        ("ASUS TUF A15 FA506NC", "Altavoz portátil para ASUS TUF A15 FA506NC", False),
        ("Logitech G502 Hero", "Mouse Alámbrico g502 hero", True),
        ("", "lo que sea", False),
    ],
)
def test_same_product(product, title, ok):
    assert bool(same(product, title)) is ok


async def test_compares_the_three_stores():
    get = net(
        amazon=amazon(("Logitech G502 Hero Negro", "954.71"), ("Logitech G502 X", "896.66"), ("Logitech G502 Hero reacondicionado", "700.00")),
        walmart=walmart(("Logitech G502 Hero", 1121.39, "IN_STOCK"), ("Logitech G502 Hero agotado", 500, "OUT_OF_STOCK")),
        liverpool=liverpool(("Mouse Alámbrico g502 hero", 1999, 1879)),
    )
    found = await offers(get, "Logitech G502 Hero", 1099)
    assert [(o.store, o.price) for o in found] == [("Amazon", 896.66), ("Amazon", 954.71), ("Walmart", 1121.39), ("Liverpool", 1879)]


async def test_a_blocked_store_does_not_break_the_rest():
    get = net(amazon=httpx.ConnectError("x"), walmart="<html>verifica que no eres un robot</html>", liverpool=liverpool(("Consola Nintendo Switch 2", 12999, 11992.67)))
    assert listing(await offers(get, "Nintendo Switch 2", 12999), 12999) == "Liverpool: $11,992.67 ($1,006.33 menos), Consola Nintendo Switch 2"
    assert await offers(net(), "Nintendo Switch 2") == [] and await offers(get, "  ") == []


async def test_far_prices_are_something_else():
    get = net(amazon=amazon(("Animal Crossing Nintendo Switch 2", "999.00"), ("Nintendo Switch 2 Consola", "11,544.00")))
    assert [o.price for o in await offers(get, "Nintendo Switch 2", 12999)] == [11544.0]


@pytest.mark.parametrize(
    ("product", "title", "ok"),
    [
        ("Audífonos Sony WH-1000XM5", "Audífonos Inalámbricos con Noise Cancelling Sony WH1000XM5 Negro", True),
        ("Apple iPhone 16 128 GB", "APPLE IPHONE 16 128GB - WHITE", True),
        ("Apple iPhone 16 128 GB", "Apple iPhone 16 Plus 128 GB", False),
        ("Apple iPhone 16", "Apple iPhone 16 256GB", False),
        ("Apple AirPods Pro 2", "Apple AirPods Pro 3 con AppleCare (2 años)", False),
        ("Xiaomi Redmi Note 14 Pro 256 GB", "Xiaomi Redmi Note 14 Pro+ 5G 256GB", False),
        ("Laptop ASUS TUF A15 FA506NC", "Laptop ASUS TUF Gaming A15 FA506NCQ-HN016W", False),
        ("Mouse Logitech G502 Hero", "Logitech G502 Lightspeed Mouse Gamer, Hero 25K", False),
        ("Consola Nintendo Switch 2 256 GB", "Consola Nintendo Switch 2 256 GB edición bundle", False),
    ],
)
def test_only_the_identical_model_is_sure(product, title, ok):
    assert sure(product, title) is ok


def test_the_code_answers_when_the_model_is_identical():
    rows = [Offer("Walmart", "Logitech G502 Hero", 899), Offer("Amazon", "Logitech G502 Hero reacondicionado", 700, used=True), Offer("Liverpool", "Mouse g502 hero", 1500, match=0.7)]
    told = verdict("Logitech G502 Hero", 1099, "Tecno", rows)
    assert "Walmart está en 899 pesos" in told and "ahorras 200 pesos" in told
    assert "101 pesos más" in verdict("Logitech G502 Hero", 798, "Tecno", rows)
    assert "casi lo mismo" in verdict("Logitech G502 Hero", 900, "Tecno", rows)
    both = [Offer("Amazon", "Logitech G502 Hero", 899), rows[0]]
    assert "En Amazon y en Walmart está" in verdict("Logitech G502 Hero", 1099, "Tecno", both)


def test_in_doubt_the_code_says_nothing():
    fine = Offer("Walmart", "Logitech G502 Hero", 899)
    assert verdict("Logitech G502 Hero", 0, "Tecno", [fine]) == ""
    assert verdict("Logitech G502 Hero", 1099, "Walmart México", [fine]) == ""
    assert verdict("Logitech G502 Hero", 1099, "Tecno", [fine, Offer("Amazon", "Logitech G502 X", 800)]) == ""
