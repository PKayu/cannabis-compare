"""Tests for the dispensary, brand and size filters, price per gram and paging"""
import pytest

from models import Brand, Dispensary, Price, Product


@pytest.fixture
def catalog(db_session):
    """Create products from a list of (size, grams, prices by shop)"""
    shops = {name: Dispensary(name=name, location="Utah") for name in ("North", "South")}
    db_session.add_all(shops.values())
    db_session.flush()

    def add(name, sizes, brand="Acme", product_type="flower", in_stock=True, is_active=True):
        """Prices go on the variants"""
        row = db_session.query(Brand).filter(Brand.name == brand).first() or Brand(name=brand)
        db_session.add(row)
        db_session.flush()
        parent = Product(name=name, product_type=product_type, brand_id=row.id,
                         is_master=True, is_active=is_active)
        db_session.add(parent)
        db_session.flush()
        for weight, grams, amounts in sizes:
            variant = Product(name=name, product_type=product_type, brand_id=row.id, is_master=False,
                              master_product_id=parent.id, weight=weight, weight_grams=grams)
            db_session.add(variant)
            db_session.flush()
            for shop, amount in amounts.items():
                db_session.add(Price(product_id=variant.id, dispensary_id=shops[shop].id,
                                     amount=amount, in_stock=in_stock))
        db_session.commit()
        return parent.id
    add.shops = shops
    return add


def search(client, **params):
    """Search and return the names found"""
    response = client.get("/api/products/search", params=params)
    assert response.status_code == 200, response.text
    return [item["name"] for item in response.json()]


def test_sorts_by_best_price_per_gram_with_unknown_weights_last(client, catalog):
    catalog("Cheap Package", [("1g", 1, {"North": 12})])
    catalog("Big Bag", [("3.5g", 3.5, {"North": 45}), ("28g", 28, {"North": 200, "South": 180})])
    catalog("No Weight", [(None, None, {"North": 5})])
    assert search(client, product_type="flower", sort_by="price_per_gram") == [
        "Big Bag", "Cheap Package", "No Weight"
    ]
    best = client.get("/api/products/search", params={"q": "Big Bag"}).json()[0]
    assert (best["price_per_gram"], best["price_per_gram_size"]) == (6.43, 28)


def test_edibles_have_no_price_per_gram(client, catalog):
    catalog("Gummies", [("100mg", 0.1, {"North": 20})], product_type="edible")
    item = client.get("/api/products/search", params={"q": "gummies"}).json()[0]
    assert item["price_per_gram"] is None


def test_dispensary_filter_leaves_out_prices_elsewhere(client, catalog):
    catalog("Shared", [("3.5g", 3.5, {"North": 45, "South": 30})])
    catalog("South Only", [("3.5g", 3.5, {"South": 20})])
    north = str(catalog.shops["North"].id)
    for params in ({"dispensary_id": north}, {"dispensary_id": north, "q": "shared"}):
        items = client.get("/api/products/search", params=params).json()
        assert [(i["name"], i["min_price"], i["dispensary_count"]) for i in items] == [("Shared", 45, 1)]


def test_size_filter_prices_only_that_size(client, catalog):
    catalog("Two Sizes", [("3.5g", 3.5, {"North": 40}), ("1oz", 28.35, {"North": 210})])
    catalog("Strong Gummies", [("28g", 28, {"North": 9})], product_type="edible")
    item, = client.get("/api/products/search", params={"size": 28}).json()
    assert (item["name"], item["min_price"], item["available_weights"]) == ("Two Sizes", 210, ["1oz"])


def test_brand_filter_accepts_other_spellings(client, catalog):
    catalog("One", [("1g", 1, {"North": 10})], brand="Find")
    catalog("Two", [("1g", 1, {"North": 10})], brand="Find.")
    catalog("Three", [("1g", 1, {"North": 10})], brand="Other")
    assert sorted(search(client, brand="Find")) == ["One", "Two"]


def test_browsing_needs_a_filter_and_hides_what_cannot_be_bought(client, catalog):
    catalog("Sold Out", [("1g", 1, {"North": 10})], in_stock=False)
    catalog("Under Review", [("1g", 1, {"North": 10})], is_active=False)
    catalog("One Shop", [("1g", 1, {"North": 10})])
    catalog("Two Shops", [("1g", 1, {"North": 10, "South": 12})])
    assert client.get("/api/products/search").status_code == 422
    assert client.get("/api/products/search", params={"q": "a", "product_type": "flower"}).status_code == 422
    assert search(client, product_type="Flower") == ["Two Shops", "One Shop"]


def test_pages_do_not_overlap_and_report_the_total(client, catalog):
    for number in range(7):
        catalog(f"Strain {number}", [("1g", 1, {"North": 10})])
    params = {"product_type": "flower", "sort_by": "price_low", "limit": 3}
    pages = [search(client, offset=offset, **params) for offset in (0, 3, 6)]
    assert [len(page) for page in pages] == [3, 3, 1]
    assert len({name for page in pages for name in page}) == 7
    response = client.get("/api/products/search", params=params)
    assert response.headers["X-Total-Count"] == "7"


def test_filter_options(client, catalog):
    for number in range(5):
        catalog(f"Strain {number}", [("28g", 28, {"North": 10})], brand="Find" if number else "Find.")
    catalog("Odd Size", [("4.4g", 4.4, {"North": 10})], brand="Odd Size 4.4g HYBRID")
    catalog("Gone", [("1g", 1, {"South": 10})], in_stock=False)
    options = client.get("/api/products/filter-options").json()
    assert [d["name"] for d in options["dispensaries"]] == ["North"]
    assert options["brands"] == ["Find"]
    assert options["sizes"] == [28]


def test_related_products_are_in_stock(client, catalog):
    target = catalog("Blue Dream", [("1g", 1, {"North": 10})])
    catalog("Blue Dream Haze", [("1g", 1, {"North": 10})])
    catalog("Blue Dream Gone", [("1g", 1, {"North": 10})], in_stock=False)
    related = client.get(f"/api/products/{target}/related").json()
    assert [item["name"] for item in related] == ["Blue Dream Haze"]
