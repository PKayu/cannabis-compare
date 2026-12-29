"""Dispensary inventory must show parent details without a query per product."""
from sqlalchemy import event

from models import Brand, Dispensary, Price, Product


def test_inventory_shows_parents_in_a_fixed_number_of_queries(client, db_session) -> None:
    disp = Dispensary(name="Test Dispensary")
    db_session.add(disp)
    for i in range(5):
        brand = Brand(name=f"Brand {i}")
        db_session.add(brand)
        db_session.flush()
        parent = Product(name=f"Parent {i}", product_type="Flower", brand_id=brand.id, is_master=True)
        db_session.add(parent)
        db_session.flush()
        variant = Product(
            name=f"Variant {i}", product_type="Flower", brand_id=brand.id,
            is_master=False, master_product_id=parent.id, weight="3.5g",
        )
        db_session.add(variant)
        db_session.flush()
        db_session.add(Price(product_id=variant.id, dispensary_id=disp.id, amount=10.0 + i, in_stock=True))
    db_session.commit()
    dispensary_id = disp.id
    db_session.expunge_all()

    queries = []
    engine = db_session.get_bind()
    listener = lambda *args: queries.append(args[2])  # noqa: E731
    event.listen(engine, "before_cursor_execute", listener)
    try:
        items = client.get(f"/api/dispensaries/{dispensary_id}/inventory").json()
    finally:
        event.remove(engine, "before_cursor_execute", listener)

    assert [(i["product_name"], i["brand"], i["weight"]) for i in items] == [
        (f"Parent {n}", f"Brand {n}", "3.5g") for n in range(5)
    ]
    assert len(queries) <= 2
