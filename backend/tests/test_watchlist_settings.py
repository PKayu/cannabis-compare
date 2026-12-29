"""Focused coverage for in-place watchlist alert updates."""
from models import Brand, Product, Watchlist


def _saved_product(db_session, user_id: str):
    brand = Brand(name="Example Grower")
    db_session.add(brand)
    db_session.flush()
    product = Product(name="Blue Dream", product_type="flower", is_master=True, brand_id=brand.id)
    db_session.add(product)
    db_session.flush()
    item = Watchlist(
        user_id=user_id,
        product_id=product.id,
        alert_on_stock=True,
        alert_on_price_drop=True,
        price_drop_threshold=10,
    )
    db_session.add(item)
    db_session.commit()
    return product, item.id


def test_updates_threshold_without_recreating_item(client, authenticated_user, auth_headers, db_session):
    user, _ = authenticated_user
    product, watchlist_id = _saved_product(db_session, user.id)

    response = client.patch(
        f"/api/watchlist/{product.id}",
        json={"price_drop_threshold": 20},
        headers=auth_headers,
    )

    assert response.status_code == 200
    item = db_session.query(Watchlist).filter(Watchlist.id == watchlist_id).one()
    assert item.price_drop_threshold == 20
    assert item.id == watchlist_id


def test_rejects_invalid_or_missing_update(client, authenticated_user, auth_headers, db_session):
    user, _ = authenticated_user
    product, _ = _saved_product(db_session, user.id)

    invalid = client.patch(
        f"/api/watchlist/{product.id}",
        json={"price_drop_threshold": 0},
        headers=auth_headers,
    )
    empty = client.patch(f"/api/watchlist/{product.id}", json={}, headers=auth_headers)

    assert invalid.status_code == 422
    assert empty.status_code == 400


def test_requires_existing_saved_product(client, auth_headers):
    response = client.patch(
        "/api/watchlist/missing",
        json={"price_drop_threshold": 15},
        headers=auth_headers,
    )
    assert response.status_code == 404
