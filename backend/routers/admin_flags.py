"""
Admin routes for ScraperFlag management and product normalization.

Provides endpoints for:
- Viewing pending flags in the cleanup queue
- Approving/rejecting/dismissing flag merges
- Merging and splitting products
- Finding suspicious prices
- Statistics and monitoring
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Body
from sqlalchemy.orm import Session, aliased, joinedload
from sqlalchemy import distinct, func, or_
from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel
import logging
import re

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helpers for potential-duplicate scoring
# ---------------------------------------------------------------------------

_WEIGHT_SUFFIX_RE = re.compile(r'\s+[–\-]\s+\d')


def _base_name(name: str) -> str:
    """Strip weight/type suffix for pairwise duplicate scoring only.

    Examples:
        'Cheese – 1 gr Vape Cartridge'       → 'Cheese'
        'Blue Dream – 3.5 g Indoor Flower'   → 'Blue Dream'
        'Wedding Cake – 7 g Tops Indoor'     → 'Wedding Cake'

    If no suffix is found the original name is returned unchanged.  The full
    name is still used for display — this is only for computing similarity.
    """
    m = _WEIGHT_SUFFIX_RE.search(name)
    return name[: m.start()].strip() if m else name


def _product_pair_summary(db, product_id: str) -> Optional[dict]:
    """Side-by-side summary of one product in a duplicate_pair flag:
    core fields, active variant weights, and dispensary names/URLs."""
    from models import Product as _Product, Price as _Price, Dispensary as _Dispensary

    product = db.query(_Product).filter(_Product.id == product_id).first()
    if not product:
        return None

    variants = (
        db.query(_Product)
        .filter(
            _Product.master_product_id == product_id,
            _Product.is_master.is_(False),
            _Product.is_active.is_(True),
        )
        .all()
    )
    variant_ids = [v.id for v in variants] + [product_id]

    price_rows = (
        db.query(_Price, _Dispensary.name)
        .join(_Dispensary, _Dispensary.id == _Price.dispensary_id)
        .filter(_Price.product_id.in_(variant_ids))
        .all()
    )
    dispensaries: dict = {}
    for price, disp_name in price_rows:
        entry = dispensaries.setdefault(
            disp_name, {"name": disp_name, "url": None, "price": None}
        )
        if entry["url"] is None and price.product_url:
            entry["url"] = price.product_url
        if entry["price"] is None or price.amount < entry["price"]:
            entry["price"] = price.amount

    return {
        "id": product.id,
        "name": product.name,
        "product_type": product.product_type,
        "brand": product.brand.name if product.brand else None,
        "thc_percentage": product.thc_percentage,
        "cbd_percentage": product.cbd_percentage,
        "is_active": product.is_active,
        "weights": sorted(
            {v.weight for v in variants if v.weight}, key=str
        ),
        "dispensaries": sorted(dispensaries.values(), key=lambda d: d["name"]),
    }

from database import get_db
from models import ScraperFlag, Product, Price, Brand, Dispensary, ScraperRun, User
from services.normalization.flag_processor import ScraperFlagProcessor
from services.quality.price_check import find_suspicious_prices, mark_price_correct
from services.admin.flag_analyzer import (
    compute_match_type,
    compute_data_quality,
    get_matched_product_dispensary_ids,
)
from routers.auth import verify_admin, verify_admin_id

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(verify_admin)])


# === Pydantic Schemas ===

class FlagActionRequest(BaseModel):
    """Legacy schema kept for backward compatibility."""
    notes: Optional[str] = ""


class ApproveWithEditsRequest(BaseModel):
    """Request body for approving a flag with optional field overrides."""
    notes: Optional[str] = ""
    # Parent-level overrides (applied to matched parent product)
    name: Optional[str] = None
    brand_name: Optional[str] = None
    product_type: Optional[str] = None
    # Variant-level overrides (applied to the new variant)
    thc_percentage: Optional[float] = None
    cbd_percentage: Optional[float] = None
    weight: Optional[str] = None
    price: Optional[float] = None
    # Issue tags for analytics
    issue_tags: Optional[List[str]] = None
    # Overrides for the matched (existing) product — lets admin clean both sides
    matched_product_name: Optional[str] = None
    matched_product_brand: Optional[str] = None


class RejectWithEditsRequest(BaseModel):
    """Request body for rejecting a flag with optional field overrides."""
    notes: Optional[str] = ""
    name: Optional[str] = None
    brand_name: Optional[str] = None
    product_type: Optional[str] = None
    thc_percentage: Optional[float] = None
    cbd_percentage: Optional[float] = None
    weight: Optional[str] = None
    price: Optional[float] = None
    issue_tags: Optional[List[str]] = None


class DismissRequest(BaseModel):
    """Request body for dismissing a flag without creating any product."""
    notes: Optional[str] = ""
    issue_tags: Optional[List[str]] = None


class MergeDuplicateRequest(BaseModel):
    """Request body for resolving a same-dispensary duplicate via flag."""
    kept_product_id: str
    notes: Optional[str] = ""


class MergeRequest(BaseModel):
    source_product_id: str
    target_product_id: str


class MergePairItem(BaseModel):
    winner_id: str
    loser_id: str
    flag_id: Optional[str] = None  # duplicate_pair flag to resolve


class MergeBatchRequest(BaseModel):
    merges: List[MergePairItem]


class SplitRequest(BaseModel):
    product_name: str
    brand_id: str
    product_type: Optional[str] = "Unknown"


class CleanAndActivateRequest(BaseModel):
    """Request body for cleaning and activating a flagged product."""
    notes: Optional[str] = ""
    name: Optional[str] = None
    brand_name: Optional[str] = None
    product_type: Optional[str] = None
    thc_percentage: Optional[float] = None
    cbd_percentage: Optional[float] = None
    weight: Optional[str] = None
    price: Optional[float] = None
    issue_tags: Optional[List[str]] = None
    # Other products from GET /flags/{id}/bulk-matches to fix the same way
    also_fix_product_ids: Optional[List[str]] = None


class DeleteFlaggedProductRequest(BaseModel):
    """Request body for deleting a garbage product linked to a flag."""
    notes: Optional[str] = ""


class FlagStatsResponse(BaseModel):
    pending: int
    pending_cleanup: int = 0
    pending_review: int = 0
    pending_duplicates: int = 0
    auto_merged: int = 0
    approved: int
    rejected: int
    dismissed: int
    cleaned: int = 0
    merged: int = 0
    total: int


# === Flag CRUD Endpoints ===

@router.get("/flags/pending")
async def get_pending_flags(
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
    skip: int = Query(0, ge=0),
    dispensary_id: Optional[str] = None,
    match_type: Optional[str] = Query(None, pattern="^(cross_dispensary|same_dispensary)$"),
    data_quality: Optional[str] = None,  # Comma-separated: "good", "fair", "poor"
    min_confidence: Optional[float] = Query(None, ge=0.0, le=1.0),
    max_confidence: Optional[float] = Query(None, ge=0.0, le=1.0),
    sort_by: Optional[str] = Query("created_at", pattern="^(confidence|created_at)$"),
    sort_order: Optional[str] = Query("desc", pattern="^(asc|desc)$"),
    status: str = Query("pending", pattern="^(pending|auto_merged)$"),
    flag_type: Optional[str] = Query(None, pattern="^(match_review|data_cleanup|duplicate_pair)$"),
):
    """
    Get ScraperFlags for admin review with advanced filtering and sorting.

    Returns pending flags, or with status=auto_merged the automatic matches.

    New filtering capabilities:
    - match_type: Filter by cross-dispensary vs same-dispensary matches
    - data_quality: Filter by quality score (good, fair, poor)
    - min_confidence/max_confidence: Filter by confidence score range
    - sort_by: Sort by confidence score or creation date
    - sort_order: Ascending or descending
    """
    # Build base query with DB-level filters
    query = db.query(ScraperFlag).options(
        joinedload(ScraperFlag.dispensary),
        joinedload(ScraperFlag.matched_product).joinedload(Product.brand),
    ).filter(ScraperFlag.status == status)

    if dispensary_id:
        query = query.filter(ScraperFlag.dispensary_id == dispensary_id)

    if flag_type:
        query = query.filter(ScraperFlag.flag_type == flag_type)

    if min_confidence is not None:
        query = query.filter(ScraperFlag.confidence_score >= min_confidence)
    if max_confidence is not None:
        query = query.filter(ScraperFlag.confidence_score <= max_confidence)

    # Apply DB-level sort when no Python-level filtering is needed
    if sort_by == "confidence":
        from sqlalchemy import asc, desc as sa_desc
        order_fn = sa_desc if sort_order == "desc" else asc
        query = query.order_by(order_fn(ScraperFlag.confidence_score), ScraperFlag.id)
    else:
        from sqlalchemy import asc, desc as sa_desc
        order_fn = sa_desc if sort_order == "desc" else asc
        query = query.order_by(order_fn(ScraperFlag.created_at), ScraperFlag.id)

    # When no Python-level filters are active, paginate at DB level (fast path)
    use_db_pagination = not match_type and not data_quality
    if use_db_pagination:
        all_flags = query.offset(skip).limit(limit).all()
    else:
        all_flags = query.all()

    dispensary_ids_by_product = get_matched_product_dispensary_ids(
        [f.matched_product_id for f in all_flags if f.matched_product_id], db
    )

    # Build full response list with computed fields, then filter
    flag_data = []
    for flag in all_flags:
        # Compute match type and quality
        matched_product_dispensary_ids = dispensary_ids_by_product.get(
            flag.matched_product_id, []
        )
        match_type_computed = compute_match_type(flag, matched_product_dispensary_ids)
        quality_computed = compute_data_quality(flag)

        # Apply Python-level filters
        if match_type and match_type_computed != match_type:
            continue

        if data_quality:
            quality_filters = [q.strip() for q in data_quality.split(",")]
            if quality_computed not in quality_filters:
                continue

        # Get dispensary name
        dispensary = flag.dispensary

        # Get matched product if exists
        matched_product = None
        if flag.matched_product_id:
            product = flag.matched_product
            if product:
                matched_product = {
                    "id": product.id,
                    "name": product.name,
                    "product_type": product.product_type,
                    "brand": product.brand.name if product.brand else None,
                    "brand_id": product.brand_id,
                    "thc_percentage": product.thc_percentage,
                    "cbd_percentage": product.cbd_percentage,
                }

        # duplicate_pair flags carry full side-by-side summaries of both products
        duplicate_pair = None
        if flag.flag_type == "duplicate_pair" and flag.secondary_product_id:
            duplicate_pair = {
                "product_a": _product_pair_summary(db, flag.matched_product_id),
                "product_b": _product_pair_summary(db, flag.secondary_product_id),
            }

        flag_data.append({
            "id": flag.id,
            "original_name": flag.original_name,
            "original_thc": flag.original_thc,
            "original_cbd": flag.original_cbd,
            "original_thc_content": flag.original_thc_content,
            "original_cbd_content": flag.original_cbd_content,
            "original_weight": flag.original_weight,
            "original_price": flag.original_price,
            "original_category": flag.original_category,
            "original_url": flag.original_url,
            "brand_name": flag.brand_name,
            "dispensary_id": flag.dispensary_id,
            "dispensary_name": dispensary.name if dispensary else None,
            "confidence_score": flag.confidence_score,
            "confidence_percent": f"{flag.confidence_score:.0%}",
            "matched_product_id": flag.matched_product_id,  # Needed for frontend approve button
            "secondary_product_id": flag.secondary_product_id,
            "matched_product": matched_product,
            "duplicate_pair": duplicate_pair,
            "merge_reason": flag.merge_reason,
            "status": flag.status,
            "flag_type": flag.flag_type,
            "issue_tags": flag.issue_tags,
            "created_at": flag.created_at.isoformat(),
            # NEW computed fields
            "match_type": match_type_computed,
            "data_quality": quality_computed,
            "matched_product_dispensary_ids": matched_product_dispensary_ids,
            # Keep datetime for sorting
            "_created_at_dt": flag.created_at,
        })

    # Apply sorting in Python
    if sort_by == "confidence":
        flag_data.sort(
            key=lambda x: x["confidence_score"],
            reverse=(sort_order == "desc")
        )
    else:  # sort_by == "created_at"
        flag_data.sort(
            key=lambda x: x["_created_at_dt"],
            reverse=(sort_order == "desc")
        )

    # Apply pagination in Python (only needed when Python-level filters were active)
    if use_db_pagination:
        paginated_results = flag_data  # Already paginated at DB level
    else:
        paginated_results = flag_data[skip:skip + limit]

    # Remove internal fields
    for item in paginated_results:
        item.pop("_created_at_dt", None)

    return paginated_results


@router.get("/flags/stats", response_model=FlagStatsResponse)
async def get_flag_stats(db: Session = Depends(get_db)):
    """Get statistics on ScraperFlags."""
    pending = db.query(ScraperFlag).filter(ScraperFlag.status == "pending").count()
    pending_cleanup = db.query(ScraperFlag).filter(
        ScraperFlag.status == "pending",
        ScraperFlag.flag_type == "data_cleanup"
    ).count()
    pending_review = db.query(ScraperFlag).filter(
        ScraperFlag.status == "pending",
        ScraperFlag.flag_type == "match_review"
    ).count()
    pending_duplicates = db.query(ScraperFlag).filter(
        ScraperFlag.status == "pending",
        ScraperFlag.flag_type == "duplicate_pair"
    ).count()
    auto_merged = db.query(ScraperFlag).filter(ScraperFlag.status == "auto_merged").count()
    approved = db.query(ScraperFlag).filter(ScraperFlag.status == "approved").count()
    rejected = db.query(ScraperFlag).filter(ScraperFlag.status == "rejected").count()
    dismissed = db.query(ScraperFlag).filter(ScraperFlag.status == "dismissed").count()
    cleaned = db.query(ScraperFlag).filter(ScraperFlag.status == "cleaned").count()
    merged = db.query(ScraperFlag).filter(ScraperFlag.status == "merged").count()

    return {
        "pending": pending,
        "pending_cleanup": pending_cleanup,
        "pending_review": pending_review,
        "pending_duplicates": pending_duplicates,
        "auto_merged": auto_merged,
        "approved": approved,
        "rejected": rejected,
        "dismissed": dismissed,
        "cleaned": cleaned,
        "merged": merged,
        "total": pending + auto_merged + approved + rejected + dismissed + cleaned + merged,
    }


@router.get("/flags/{flag_id}")
async def get_flag_detail(
    flag_id: str,
    db: Session = Depends(get_db)
):
    """Get detailed information about a specific flag."""
    flag = db.query(ScraperFlag).filter(ScraperFlag.id == flag_id).first()

    if not flag:
        raise HTTPException(status_code=404, detail="Flag not found")

    dispensary = db.query(Dispensary).filter(
        Dispensary.id == flag.dispensary_id
    ).first()

    matched_product = None
    if flag.matched_product_id:
        product = db.query(Product).filter(
            Product.id == flag.matched_product_id
        ).first()
        if product:
            matched_product = {
                "id": product.id,
                "name": product.name,
                "product_type": product.product_type,
                "brand": product.brand.name if product.brand else None,
                "brand_id": product.brand_id,
                "thc_percentage": product.thc_percentage,
                "cbd_percentage": product.cbd_percentage,
            }

    return {
        "id": flag.id,
        "original_name": flag.original_name,
        "original_thc": flag.original_thc,
        "original_cbd": flag.original_cbd,
        "original_url": flag.original_url,
        "brand_name": flag.brand_name,
        "dispensary_id": flag.dispensary_id,
        "dispensary_name": dispensary.name if dispensary else None,
        "confidence_score": flag.confidence_score,
        "matched_product": matched_product,
        "status": flag.status,
        "created_at": flag.created_at.isoformat(),
    }


@router.post("/flags/approve/{flag_id}")
async def approve_flag(
    flag_id: str,
    request: ApproveWithEditsRequest = Body(default=ApproveWithEditsRequest()),
    db: Session = Depends(get_db),
    admin_id: str = Depends(verify_admin_id)
):
    """Approve merging flagged product to matched product, with optional field edits."""
    try:
        product_id = ScraperFlagProcessor.approve_flag(
            db=db,
            flag_id=flag_id,
            admin_id=admin_id,
            notes=request.notes or "",
            name=request.name,
            brand_name=request.brand_name,
            product_type=request.product_type,
            thc_percentage=request.thc_percentage,
            cbd_percentage=request.cbd_percentage,
            weight=request.weight,
            price=request.price,
            issue_tags=request.issue_tags,
            matched_product_name=request.matched_product_name,
            matched_product_brand=request.matched_product_brand,
        )
        return {"status": "approved", "product_id": product_id}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/flags/reject/{flag_id}")
async def reject_flag(
    flag_id: str,
    request: RejectWithEditsRequest = Body(default=RejectWithEditsRequest()),
    db: Session = Depends(get_db),
    admin_id: str = Depends(verify_admin_id)
):
    """Reject flag and create new product, with optional field edits."""
    try:
        new_product_id = ScraperFlagProcessor.reject_flag(
            db=db,
            flag_id=flag_id,
            admin_id=admin_id,
            notes=request.notes or "",
            name=request.name,
            brand_name=request.brand_name,
            product_type=request.product_type,
            thc_percentage=request.thc_percentage,
            cbd_percentage=request.cbd_percentage,
            weight=request.weight,
            price=request.price,
            issue_tags=request.issue_tags,
        )
        return {"status": "rejected", "new_product_id": new_product_id}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/flags/dismiss/{flag_id}")
async def dismiss_flag(
    flag_id: str,
    request: DismissRequest = Body(default=DismissRequest()),
    db: Session = Depends(get_db),
    admin_id: str = Depends(verify_admin_id)
):
    """Dismiss flag without creating any product. Kept for audit/analytics."""
    try:
        ScraperFlagProcessor.dismiss_flag(
            db=db,
            flag_id=flag_id,
            admin_id=admin_id,
            notes=request.notes or "",
            issue_tags=request.issue_tags,
        )
        return {"status": "dismissed"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/flags/{flag_id}/bulk-matches")
async def get_bulk_fix_matches(
    flag_id: str,
    name: Optional[str] = Query(None, max_length=500),
    brand_name: Optional[str] = Query(None, max_length=200),
    db: Session = Depends(get_db),
):
    """Other products the same brand or name fix would also change.

    Brand: products still on the same unknown brand whose name starts with
    the new brand. Name: products with the same old name. Nothing is saved.
    """
    try:
        matches = ScraperFlagProcessor.find_bulk_matches_for_flag(
            db=db, flag_id=flag_id, name=name, brand_name=brand_name,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    ids = {m["product_id"] for m in matches["brand"]} | {m["product_id"] for m in matches["name"]}
    return {**matches, "total": len(ids)}


@router.post("/flags/clean/{flag_id}")
async def clean_and_activate_flag(
    flag_id: str,
    request: CleanAndActivateRequest = Body(default=CleanAndActivateRequest()),
    db: Session = Depends(get_db),
    admin_id: str = Depends(verify_admin_id)
):
    """Clean up a data_cleanup flag: apply edits and activate the product.

    With also_fix_product_ids, the same brand/name fix is applied to those
    products too (only ones the bulk-matches rules allow).
    """
    try:
        result = ScraperFlagProcessor.clean_and_activate_with_matches(
            db=db,
            flag_id=flag_id,
            admin_id=admin_id,
            also_fix_product_ids=request.also_fix_product_ids,
            notes=request.notes or "",
            name=request.name,
            brand_name=request.brand_name,
            product_type=request.product_type,
            thc_percentage=request.thc_percentage,
            cbd_percentage=request.cbd_percentage,
            weight=request.weight,
            price=request.price,
            issue_tags=request.issue_tags,
        )
        return {
            "status": "cleaned",
            "product_id": result["product_id"],
            "also_fixed": result["also_fixed"],
            "skipped": result["skipped"],
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/flags/delete-product/{flag_id}")
async def delete_flagged_product(
    flag_id: str,
    request: DeleteFlaggedProductRequest = Body(default=DeleteFlaggedProductRequest()),
    db: Session = Depends(get_db),
    admin_id: str = Depends(verify_admin_id)
):
    """Delete the product linked to a data_cleanup flag (garbage data)."""
    try:
        ScraperFlagProcessor.delete_flagged_product(
            db=db,
            flag_id=flag_id,
            admin_id=admin_id,
            notes=request.notes or "",
        )
        return {"status": "deleted"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/flags/merge-duplicate/{flag_id}")
async def merge_duplicate_flag(
    flag_id: str,
    request: MergeDuplicateRequest = Body(default=MergeDuplicateRequest(kept_product_id="")),
    db: Session = Depends(get_db),
    admin_id: str = Depends(verify_admin_id)
):
    """
    Resolve a same-dispensary duplicate flag by merging the loser into the winner.

    Moves all Price, Review, and Watchlist records from the loser product to the
    kept_product_id (winner), then soft-deletes the loser.
    """
    try:
        result = ScraperFlagProcessor.merge_duplicate_flag(
            db=db,
            flag_id=flag_id,
            kept_product_id=request.kept_product_id,
            admin_id=admin_id,
            notes=request.notes or "",
        )
        return {"status": "merged", **result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class RejectAutoMergeRequest(BaseModel):
    """Request body for rejecting an auto-merged flag (marking it as a bad merge)."""
    notes: Optional[str] = ""


class BulkActionRequest(BaseModel):
    """Request body for bulk flag actions."""
    flag_ids: List[str]
    action: str  # "approve", "reject", "dismiss", "clean", "delete_product", or "reject_auto_merge"
    admin_notes: Optional[str] = ""


@router.post("/flags/reject-auto-merge/{flag_id}")
async def reject_auto_merge(
    flag_id: str,
    request: RejectAutoMergeRequest,
    db: Session = Depends(get_db),
    admin_id: str = Depends(verify_admin_id)
):
    """
    Undo a wrong automatic match.

    The store's listing moves to a product of its own, and later scrapes
    do not match it to the old product again.
    """
    try:
        product_id = ScraperFlagProcessor.separate_auto_merge(
            db=db, flag_id=flag_id, admin_id=admin_id, notes=request.notes or ""
        )
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    return {"status": "separated", "flag_id": flag_id, "product_id": product_id}


@router.post("/flags/bulk-action")
async def bulk_action_flags(
    request: BulkActionRequest,
    db: Session = Depends(get_db),
    admin_id: str = Depends(verify_admin_id)
):
    """
    Approve, reject, or dismiss multiple flags at once.

    Useful for batch processing obvious duplicates or dismissing
    bad scraper runs. Note: Bulk operations do not support per-flag
    field edits; use individual endpoints for complex corrections.
    """
    if request.action not in ["approve", "reject", "dismiss", "clean", "delete_product", "reject_auto_merge"]:
        raise HTTPException(
            status_code=400,
            detail="Action must be 'approve', 'reject', 'dismiss', 'clean', 'delete_product', or 'reject_auto_merge'"
        )

    if not request.flag_ids:
        raise HTTPException(status_code=400, detail="No flag IDs provided")

    success_count = 0
    failed_count = 0
    errors = []

    for flag_id in request.flag_ids:
        try:
            if request.action == "approve":
                ScraperFlagProcessor.approve_flag(
                    db=db,
                    flag_id=flag_id,
                    admin_id=admin_id,
                    notes=request.admin_notes or "",
                )
            elif request.action == "reject":
                ScraperFlagProcessor.reject_flag(
                    db=db,
                    flag_id=flag_id,
                    admin_id=admin_id,
                    notes=request.admin_notes or "",
                )
            elif request.action == "dismiss":
                ScraperFlagProcessor.dismiss_flag(
                    db=db,
                    flag_id=flag_id,
                    admin_id=admin_id,
                    notes=request.admin_notes or "",
                )
            elif request.action == "clean":
                ScraperFlagProcessor.clean_and_activate(
                    db=db,
                    flag_id=flag_id,
                    admin_id=admin_id,
                    notes=request.admin_notes or "",
                )
            elif request.action == "delete_product":
                ScraperFlagProcessor.delete_flagged_product(
                    db=db,
                    flag_id=flag_id,
                    admin_id=admin_id,
                    notes=request.admin_notes or "",
                )
            elif request.action == "reject_auto_merge":
                ScraperFlagProcessor.separate_auto_merge(
                    db=db,
                    flag_id=flag_id,
                    admin_id=admin_id,
                    notes=request.admin_notes or "",
                )
            success_count += 1
        except Exception as e:
            failed_count += 1
            errors.append({
                "flag_id": flag_id,
                "error": str(e)
            })
            logger.error(f"Bulk action failed for flag {flag_id}: {str(e)}")

    return {
        "success_count": success_count,
        "failed_count": failed_count,
        "total_requested": len(request.flag_ids),
        "errors": errors
    }


# === Product Merge/Split Endpoints ===

@router.post("/products/merge")
async def merge_products(
    request: MergeRequest,
    db: Session = Depends(get_db),
    admin_id: str = Depends(verify_admin_id)
):
    """Merge source product into target product (target is kept)."""
    from services.product_merge import merge_product_pair

    try:
        result = merge_product_pair(
            db,
            winner_id=request.target_product_id,
            loser_id=request.source_product_id,
        )
    except ValueError as e:
        detail = str(e)
        status_code = 404 if "not found" in detail else 400
        raise HTTPException(status_code=status_code, detail=detail)

    db.commit()

    return {
        "status": "merged",
        "target_id": request.target_product_id,
        **result,
    }


@router.post("/products/merge-batch")
async def merge_products_batch(
    request: MergeBatchRequest,
    db: Session = Depends(get_db),
    admin_id: str = Depends(verify_admin_id)
):
    """
    Merge multiple product pairs in one call, each with an explicit winner.

    Each pair runs in a savepoint so one failure doesn't poison the rest.
    When a flag_id is supplied, the duplicate_pair flag is marked merged.
    Returns per-pair results.
    """
    from services.product_merge import merge_product_pair

    if not request.merges:
        raise HTTPException(status_code=400, detail="No merges provided")

    results = []
    for item in request.merges:
        savepoint = db.begin_nested()
        try:
            merge_result = merge_product_pair(
                db, winner_id=item.winner_id, loser_id=item.loser_id
            )

            if item.flag_id:
                flag = db.query(ScraperFlag).filter(
                    ScraperFlag.id == item.flag_id
                ).first()
                if flag and flag.status == "pending":
                    flag.status = "merged"
                    flag.resolved_by = admin_id
                    flag.resolved_at = datetime.utcnow()
                    flag.admin_notes = f"Batch merge: kept {item.winner_id}"

            savepoint.commit()
            results.append({**merge_result, "ok": True})
        except Exception as e:
            savepoint.rollback()
            logger.error(
                f"Batch merge failed for {item.loser_id} -> {item.winner_id}: {e}"
            )
            results.append({
                "winner_id": item.winner_id,
                "loser_id": item.loser_id,
                "ok": False,
                "error": str(e),
            })

    db.commit()

    merged_count = sum(1 for r in results if r["ok"])
    return {
        "merged": merged_count,
        "failed": len(results) - merged_count,
        "results": results,
    }


@router.post("/products/{product_id}/split")
async def split_product(
    product_id: str,
    request: SplitRequest,
    db: Session = Depends(get_db),
    admin_id: str = Depends(verify_admin_id)
):
    """Create a new product by splitting from existing."""
    source = db.query(Product).filter(Product.id == product_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Product not found")

    brand = db.query(Brand).filter(Brand.id == request.brand_id).first()
    if not brand:
        raise HTTPException(status_code=404, detail="Brand not found")

    new_product = Product(
        name=request.product_name,
        product_type=request.product_type or source.product_type,
        brand_id=request.brand_id,
        thc_percentage=source.thc_percentage,
        cbd_percentage=source.cbd_percentage,
        is_master=True,
        normalization_confidence=1.0,
    )
    db.add(new_product)
    db.commit()
    db.refresh(new_product)

    return {"status": "split", "new_product_id": new_product.id}


# === Outlier Detection Endpoints ===

@router.get("/price-check")
async def get_suspicious_prices(db: Session = Depends(get_db)):
    """Get product sizes that one store sells for at least double another's price."""
    return find_suspicious_prices(db)


@router.post("/price-check/{variant_id}/correct")
async def mark_suspicious_price_correct(
    variant_id: str,
    db: Session = Depends(get_db),
    admin_id: str = Depends(verify_admin_id),
):
    """Mark a size's prices as checked and correct, so it leaves the price check."""
    checked = mark_price_correct(db, variant_id, admin_id)
    if checked is None:
        raise HTTPException(status_code=404, detail="This size is no longer on the price check")
    return {"status": "correct", "variant_id": variant_id, **checked}


@router.get("/products/cross-dispensary")
async def get_cross_dispensary_products(
    db: Session = Depends(get_db),
    min_dispensaries: int = Query(2, ge=2, le=10),
    limit: int = Query(200, ge=1, le=500),
):
    """
    Get all active parent products that have prices at multiple dispensaries.

    Returns products sorted by dispensary count descending, useful for auditing
    what the ConfidenceScorer has auto-merged across dispensaries.

    Uses ORM-based queries to stay compatible with both SQLite (dev) and
    PostgreSQL (production).
    """
    from sqlalchemy import distinct as sa_distinct
    from sqlalchemy.orm import aliased
    from collections import defaultdict

    Variant = aliased(Product)

    # Query 1: parent products with >=N distinct dispensaries
    rows = (
        db.query(
            Product.id,
            Product.name,
            Product.product_type,
            Brand.name.label("brand_name"),
            func.count(sa_distinct(Price.dispensary_id)).label("disp_count"),
            func.count(sa_distinct(Variant.id)).label("variant_count"),
        )
        .outerjoin(Brand, Brand.id == Product.brand_id)
        .join(Variant, Variant.master_product_id == Product.id)
        .join(Price, Price.product_id == Variant.id)
        .filter(
            Product.is_master.is_(True),
            Product.is_active.is_(True),
            Variant.is_master.is_(False),
            Price.in_stock.is_(True),
        )
        .group_by(Product.id, Product.name, Product.product_type, Brand.name)
        .having(func.count(sa_distinct(Price.dispensary_id)) >= min_dispensaries)
        .order_by(func.count(sa_distinct(Price.dispensary_id)).desc(), Product.name)
        .limit(limit)
        .all()
    )

    parent_ids = [r.id for r in rows]

    # Query 2: dispensary names for these parents (separate query avoids array_agg)
    disp_map: dict = defaultdict(list)
    if parent_ids:
        VariantD = aliased(Product)
        disp_rows = (
            db.query(VariantD.master_product_id, Dispensary.name)
            .join(Price, Price.product_id == VariantD.id)
            .join(Dispensary, Dispensary.id == Price.dispensary_id)
            .filter(
                VariantD.master_product_id.in_(parent_ids),
                VariantD.is_master.is_(False),
                Price.in_stock.is_(True),
            )
            .distinct()
            .order_by(VariantD.master_product_id, Dispensary.name)
            .all()
        )
        for parent_id, disp_name in disp_rows:
            disp_map[parent_id].append(disp_name)

    products = [
        {
            "id": r.id,
            "name": r.name,
            "product_type": r.product_type,
            "brand": r.brand_name,
            "dispensary_count": r.disp_count,
            "variant_count": r.variant_count,
            "dispensaries": disp_map.get(r.id, []),
        }
        for r in rows
    ]

    return {"products": products, "total": len(products)}


@router.get("/products/dispensary-coverage")
async def get_dispensary_coverage(db: Session = Depends(get_db)):
    """
    Summary of how many active parent products are covered by how many dispensaries.

    Counts in-stock listings: 0 dispensaries (sold out), 1, 2, 3, 4+ dispensaries.
    Useful for understanding how much cross-dispensary linking has occurred.
    """
    from sqlalchemy import text

    row = db.execute(text("""
        SELECT
            COUNT(*) FILTER (WHERE disp_count = 0) AS sold_out,
            COUNT(*) FILTER (WHERE disp_count = 1) AS single_dispensary,
            COUNT(*) FILTER (WHERE disp_count = 2) AS two_dispensaries,
            COUNT(*) FILTER (WHERE disp_count = 3) AS three_dispensaries,
            COUNT(*) FILTER (WHERE disp_count >= 4) AS four_plus_dispensaries,
            COUNT(*) AS total_active
        FROM (
            SELECT
                p.id,
                COUNT(DISTINCT pr.dispensary_id) AS disp_count
            FROM products p
            LEFT JOIN products v ON v.master_product_id = p.id AND v.is_master = false
            LEFT JOIN prices pr ON pr.product_id = v.id AND pr.in_stock = true
            WHERE p.is_master = true AND p.is_active = true
            GROUP BY p.id
        ) sub
    """)).fetchone()

    return {
        "total_active": row.total_active,
        "sold_out": row.sold_out,
        "single_dispensary": row.single_dispensary,
        "two_dispensaries": row.two_dispensaries,
        "three_dispensaries": row.three_dispensaries,
        "four_plus_dispensaries": row.four_plus_dispensaries,
        "multi_dispensary": row.two_dispensaries + row.three_dispensaries + row.four_plus_dispensaries,
    }


def _compute_duplicate_pairs(db: Session) -> list:
    """
    Pairwise fuzzy scan for potential duplicate products across all active
    master products within the same product_type.

    Includes both cross-dispensary pairs and same-dispensary pairs (the latter
    marked with same_dispensary=True so the admin can filter).

    Returns pairs with 65–84% confidence: those in stock on both sides first,
    then by confidence descending. Only call on demand.
    """
    from collections import defaultdict
    from rapidfuzz import fuzz, process
    from services.normalization.matcher import ProductMatcher

    # Load all active master products with brands
    masters = (
        db.query(Product)
        .outerjoin(Brand, Brand.id == Product.brand_id)
        .filter(Product.is_master.is_(True), Product.is_active.is_(True))
        .all()
    )

    master_ids = [m.id for m in masters]

    # Build dispensary ID map upfront for ALL master products.
    # This lets us skip same-dispensary pairs during the pairwise loop
    # without an extra per-pair DB hit.
    VariantD = aliased(Product)
    all_disp_rows = (
        db.query(
            VariantD.master_product_id, Price.dispensary_id, Price.product_url, Price.in_stock
        )
        .join(Price, Price.product_id == VariantD.id)
        .filter(
            VariantD.master_product_id.in_(master_ids),
            VariantD.is_master.is_(False),
        )
        .all()
    )
    product_disp_ids: dict = defaultdict(set)
    # (master_product_id, dispensary_id) → first non-null product_url found
    product_disp_urls: dict = {}
    in_stock_ids: set = set()
    for pid, did, url, in_stock in all_disp_rows:
        product_disp_ids[pid].add(did)
        if in_stock:
            in_stock_ids.add(pid)
        if url and (pid, did) not in product_disp_urls:
            product_disp_urls[(pid, did)] = url

    # Also build a name map for display (dispensary_id → dispensary name)
    disp_name_map: dict = {}
    disp_name_rows = db.query(Dispensary.id, Dispensary.name).all()
    for did, dname in disp_name_rows:
        disp_name_map[did] = dname

    candidates = [
        {
            "id": m.id,
            "name": m.name,
            # base_name strips the weight/type format suffix (e.g. "– 1 gr Vape Cartridge")
            # so that fuzzy scoring compares only the meaningful strain/product name.
            # Full name is preserved for display; base_name is only used in score_match.
            "base_name": _base_name(m.name),
            "brand": m.brand.name if m.brand else "",
            "product_type": (m.product_type or "").lower(),
            "thc_percentage": m.thc_percentage,
            "disp_ids": product_disp_ids.get(m.id, set()),
        }
        for m in masters
    ]

    # The full comparison is slow, so prepare what a quick check needs to rule
    # out nearly all pairs first. It computes the same name and brand score.
    for c in candidates:
        c["sorted_name"] = " ".join(
            sorted(ProductMatcher.normalize_product_name(c["base_name"]).split())
        )
        c["sorted_brand"] = " ".join(
            sorted(ProductMatcher.normalize_brand_name(c["brand"]).split())
        )
    brand_scores: dict = {}
    needed = ProductMatcher.REVIEW_THRESHOLD * (
        ProductMatcher.NAME_WEIGHT + ProductMatcher.BRAND_WEIGHT
    )
    # What the names must score even when the brands are identical
    lowest_name_score = (
        needed - ProductMatcher.BRAND_WEIGHT
    ) / ProductMatcher.NAME_WEIGHT * 100 - 0.001

    # Group candidates by product_type to minimize O(n²) comparisons
    type_groups: dict = defaultdict(list)
    for c in candidates:
        pt = c["product_type"]
        if pt and pt not in ("other", "unknown"):
            type_groups[pt].append(c)

    # Run pairwise comparison within each type group
    pairs = []
    for group in type_groups.values():
        names = [c["sorted_name"] for c in group]
        for i, a in enumerate(group):
            similar = process.extract(
                a["sorted_name"], names[i + 1:], scorer=fuzz.ratio,
                score_cutoff=lowest_name_score, limit=None,
            )
            for _, name_score, offset in similar:
                b = group[i + 1 + offset]

                brands = (a["sorted_brand"], b["sorted_brand"])
                brand_score = brand_scores.get(brands)
                if brand_score is None:
                    brand_score = brand_scores[brands] = fuzz.ratio(*brands) / 100
                needed_name = (
                    needed - brand_score * ProductMatcher.BRAND_WEIGHT
                ) / ProductMatcher.NAME_WEIGHT * 100
                # The small margin absorbs floating-point rounding
                if name_score < needed_name - 0.001:
                    continue

                # Pairs sharing a dispensary are still candidates (intra-store
                # duplicates were previously invisible) — just marked so the
                # admin can filter them.
                same_dispensary = bool(a["disp_ids"] & b["disp_ids"])

                score, _ = ProductMatcher.score_match(
                    # Use base_name (suffix-stripped) so that shared weight/type
                    # strings like "– 1 gr Vape Cartridge" don't inflate the score.
                    scraped_name=a["base_name"],
                    master_name=b["base_name"],
                    scraped_brand=a["brand"],
                    master_brand=b["brand"],
                )
                if ProductMatcher.REVIEW_THRESHOLD <= score < ProductMatcher.AUTO_MERGE_THRESHOLD:
                    pairs.append({
                        "product_a_id": a["id"],
                        "product_a_name": a["name"],
                        "product_a_brand": a["brand"],
                        "product_a_dispensaries": sorted(
                            disp_name_map.get(did, did) for did in a["disp_ids"]
                        ),
                        "product_a_dispensary_urls": {
                            disp_name_map.get(did, str(did)): product_disp_urls[(a["id"], did)]
                            for did in a["disp_ids"]
                            if (a["id"], did) in product_disp_urls
                        },
                        "product_b_id": b["id"],
                        "product_b_name": b["name"],
                        "product_b_brand": b["brand"],
                        "product_b_dispensaries": sorted(
                            disp_name_map.get(did, did) for did in b["disp_ids"]
                        ),
                        "product_b_dispensary_urls": {
                            disp_name_map.get(did, str(did)): product_disp_urls[(b["id"], did)]
                            for did in b["disp_ids"]
                            if (b["id"], did) in product_disp_urls
                        },
                        "product_type": a["product_type"],
                        "confidence": round(score, 3),
                        "same_dispensary": same_dispensary,
                    })

    pairs.sort(
        key=lambda x: (
            x["product_a_id"] in in_stock_ids and x["product_b_id"] in in_stock_ids,
            x["confidence"],
        ),
        reverse=True,
    )

    # Deduplicate pairs by both product-ID pair and product name pair.
    # ID-based: guards against the same two masters appearing more than once
    # (defensive — the i<j loop already prevents it within a type group, but
    # this is a belt-and-suspenders safeguard).
    # Name-based: multiple near-identical masters (e.g. one per Curaleaf location)
    # that each pair against WholesomeCo would otherwise produce N rows with the
    # same visible names. Keep only the highest-confidence entry per name-set.
    seen_id_pairs: set = set()
    seen_name_pairs: set = set()
    deduped: list = []
    for pair in pairs:
        id_key = frozenset({pair["product_a_id"], pair["product_b_id"]})
        name_key = frozenset({
            pair["product_a_name"].lower().strip(),
            pair["product_b_name"].lower().strip(),
        })
        if id_key not in seen_id_pairs and name_key not in seen_name_pairs:
            seen_id_pairs.add(id_key)
            seen_name_pairs.add(name_key)
            deduped.append(pair)

    return deduped


@router.post("/products/duplicate-scan")
def run_duplicate_scan(
    db: Session = Depends(get_db),
    admin_id: str = Depends(verify_admin_id),
    limit: int = Query(500, ge=1, le=1000),
):
    """
    Run the pairwise duplicate scan and persist results as duplicate_pair
    ScraperFlags (status=pending) for review in the cleanup queue.

    Pairs that already have a flag in ANY status (pending, dismissed, merged)
    are skipped — dismissing a pair permanently keeps it out of future scans.
    At most `limit` new pairs are saved; "remaining" says how many are left
    for the next scan.
    """
    # Not async: the scan would block every other request
    pairs = _compute_duplicate_pairs(db)

    # Existing pair keys (sorted id tuples) across all statuses
    existing_keys = {
        tuple(sorted((f.matched_product_id, f.secondary_product_id)))
        for f in db.query(ScraperFlag)
        .filter(
            # An undone automatic match is also a "not the same" decision
            or_(ScraperFlag.flag_type == "duplicate_pair", ScraperFlag.status == "rejected"),
            ScraperFlag.matched_product_id.isnot(None),
            ScraperFlag.secondary_product_id.isnot(None),
        )
        .all()
    }

    created = 0
    skipped_existing = 0
    remaining = 0
    for pair in pairs:
        # Canonical pair key: matched_product_id < secondary_product_id
        low_id, high_id = sorted((pair["product_a_id"], pair["product_b_id"]))
        if (low_id, high_id) in existing_keys:
            skipped_existing += 1
            continue
        if created == limit:
            remaining += 1
            continue

        a_is_low = pair["product_a_id"] == low_id
        low_name = pair["product_a_name"] if a_is_low else pair["product_b_name"]
        low_brand = pair["product_a_brand"] if a_is_low else pair["product_b_brand"]

        flag = ScraperFlag(
            original_name=low_name,
            brand_name=low_brand or "Unknown",
            dispensary_id=None,  # pairs span dispensaries
            matched_product_id=low_id,
            secondary_product_id=high_id,
            confidence_score=pair["confidence"],
            status="pending",
            flag_type="duplicate_pair",
            merge_reason=(
                f"Potential duplicate at {pair['confidence']:.0%} similarity "
                f"({'same' if pair['same_dispensary'] else 'cross'}-dispensary)"
            ),
            original_category=pair["product_type"],
            issue_tags=(
                ["same_dispensary_pair"] if pair["same_dispensary"] else None
            ),
        )
        db.add(flag)
        existing_keys.add((low_id, high_id))
        created += 1

    db.commit()
    logger.info(
        f"Duplicate scan by {admin_id}: {len(pairs)} pairs, "
        f"{created} flags created, {skipped_existing} already flagged"
    )
    return {
        "total_pairs": len(pairs),
        "created": created,
        "skipped_existing": skipped_existing,
        "remaining": remaining,
    }


@router.get("/dashboard")
async def get_admin_dashboard(db: Session = Depends(get_db)):
    """Get admin dashboard summary."""
    Variant = aliased(Product)
    in_stock = (
        db.query(Product.is_active, func.count(distinct(Product.id)))
        .join(Variant, Variant.master_product_id == Product.id)
        .join(Price, Price.product_id == Variant.id)
        .filter(Product.is_master.is_(True), Price.in_stock.is_(True))
        .group_by(Product.is_active)
        .all()
    )
    counts = {bool(is_active): count for is_active, count in in_stock}

    return {
        "flags": {"pending": ScraperFlagProcessor.get_flag_count(db, "pending")},
        "products": {"in_stock": counts.get(True, 0), "hidden_in_stock": counts.get(False, 0)},
        "prices": {"suspicious": len(find_suspicious_prices(db))},
    }
