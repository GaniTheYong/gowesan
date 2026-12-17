"""Marketplace Listing routes."""
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from flask_login import login_required, current_user

from app.extensions import db
from app.models.listing import Listing, ListingPhoto, ListingLike, ListingReport, SellerRating, PaymentReceipt
from app.models.credit import CreditTransaction
from app.middleware import verified_required, admin_required
from app.services.r2 import upload_to_r2, get_allowed_folder, get_r2_client

listing_bp = Blueprint("listing", __name__)

CATEGORIES = ["Sepeda", "Sparepart", "Aksesoris", "Pakaian", "Angkutan"]
DISPLAY_CATEGORIES = ["Sepeda", "Sparepart", "Aksesoris", "Pakaian", "Angkutan"]
CONDITIONS = ["Baru", "Bekas"]
CONDITION_FILTERS = ["Baru/Bekas", "Baru", "Bekas"]  # for search filter dropdown


# ── HTML Routes ──

@listing_bp.route("")
def list_listings():
    """Browse marketplace listings."""
    page = request.args.get("page", 1, type=int)
    per_page = current_app.config["ITEMS_PER_PAGE"]
    category = request.args.get("category", "")
    location = request.args.get("locations", "").strip()
    selected_locations = [l.strip() for l in location.split(",") if l.strip()] if location else []
    # Backward compat: also support single ?location= query param
    single_loc = request.args.get("location", "").strip()
    if single_loc and single_loc not in selected_locations:
        selected_locations.append(single_loc)
        location = ",".join(selected_locations) if selected_locations else single_loc
    sort = request.args.get("sort", "newest")
    q = request.args.get("q", "").strip()
    condition = request.args.get("condition", "")  # Baru, Bekas, or empty (Baru/Bekas = all)

    # Treat "Semua" as no category filter
    if category == "Semua":
        category = ""

    # Published + recently sold/habis (within 10 days)
    from datetime import timedelta
    cutoff = datetime.now(timezone.utc) - timedelta(days=10)
    query = Listing.query.filter(
        db.or_(
            Listing.status == "published",
            db.and_(Listing.status.in_(["sold", "habis"]), db.or_(Listing.sold_at == None, Listing.sold_at >= cutoff))
        )
    )

    if category and category in CATEGORIES:
        query = query.filter_by(category=category)
    if selected_locations:
        # Support multi-city listings (comma-separated): use OR with LIKE
        from sqlalchemy import or_
        location_filters = []
        for loc in selected_locations:
            location_filters.append(Listing.location.ilike(f"%{loc}%"))
        query = query.filter(or_(*location_filters))
    if condition and condition in CONDITIONS:
        query = query.filter_by(condition=condition)
    if q:
        query = query.filter(
            db.or_(
                Listing.title.ilike(f"%{q}%"),
                Listing.description.ilike(f"%{q}%"),
            )
        )

    if sort == "cheapest":
        query = query.order_by(Listing.price.asc())
    elif sort == "expensive":
        query = query.order_by(Listing.price.desc())
    else:
        query = query.order_by(db.desc("published_at"))

    listings = query.paginate(page=page, per_page=per_page, error_out=False)

    # Collect unique cities for the dropdown
    from sqlalchemy import func as sa_func
    city_rows = db.session.query(Listing.location).filter(
        Listing.location.isnot(None),
        Listing.location != "",
        Listing.status.in_(["published", "sold", "habis"])
    ).distinct().order_by(Listing.location).all()
    city_list = sorted(set(row[0].strip() for row in city_rows if row[0] and row[0].strip()))

    # Fallback: if filtered by city but no results, show random all listings
    all_listings = None
    if selected_locations and listings.total == 0:
        q2 = Listing.query.filter(
            db.or_(
                Listing.status == "published",
                db.and_(Listing.status.in_(["sold", "habis"]), db.or_(Listing.sold_at == None, Listing.sold_at >= cutoff))
            )
        )
        if category and category in CATEGORIES:
            q2 = q2.filter_by(category=category)
        if sort == "cheapest":
            q2 = q2.order_by(Listing.price.asc())
        elif sort == "expensive":
            q2 = q2.order_by(Listing.price.desc())
        else:
            q2 = q2.order_by(db.func.random())
        all_listings = q2.all()

    return render_template(
        "listing/browse.html",
        listings=listings,
        all_listings=all_listings,
        searched_city=location,
        categories=CATEGORIES,
        display_categories=DISPLAY_CATEGORIES,
        current_category=category,
        current_condition=condition,
        current_sort=sort,
        current_q=q,
        city_list=city_list,
        condition_filters=CONDITION_FILTERS,
    )


@listing_bp.route("/<listing_id>")
def detail_listing(listing_id):
    """View listing detail."""
    listing = Listing.query.get_or_404(listing_id)
    if listing.status not in ("published", "sold", "habis") and (
        not current_user.is_authenticated
        or (listing.user_id != current_user.id and not current_user.is_admin)
    ):
        flash("Listing tidak ditemukan.", "warning")
        return redirect(url_for("listing.list_listings"))
    return render_template("listing/detail.html", listing=listing)


@listing_bp.route("/create", methods=["GET", "POST"])
@login_required
def create_listing():
    """Create new listing."""
    if not current_user.phone:
        flash("Anda perlu mengisi nomor WhatsApp dan upload foto profil untuk membuat listing.", "warning")
        return redirect(url_for("auth.profile"))
    if not current_user.avatar_url:
        flash("Anda perlu upload foto profil dan mengisi nomor WhatsApp untuk membuat listing.", "warning")
        return redirect(url_for("auth.profile"))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "Angkutan")
        condition = request.form.get("condition", "Bekas")
        location = request.form.get("location", "").strip()
        # Normalize: "batam, jakarta" → "Batam, Jakarta"
        if location:
            location = ", ".join(p.strip().title() for p in location.split(",") if p.strip())
        online_store_url = request.form.get("online_store_url", "").strip()
        # Normalize URL: add https:// if missing
        if online_store_url and not online_store_url.startswith(("http://", "https://")):
            online_store_url = "https://" + online_store_url
        price = request.form.get("price", "").strip()

        if not title:
            flash("Judul wajib diisi.", "danger")
            # Get city list for the dropdown
            city_rows = db.session.query(Listing.location).filter(
                Listing.location.isnot(None), Listing.location != "",
                Listing.status.in_(["published", "sold", "habis"])
            ).distinct().order_by(Listing.location).all()
            city_list = sorted(set(row[0].strip() for row in city_rows if row[0] and row[0].strip()))
            return render_template("listing/create.html", categories=CATEGORIES, conditions=CONDITIONS, city_list=city_list)

        listing = Listing(
            id=str(uuid.uuid4()),
            user_id=current_user.id,
            title=title,
            description=description,
            category=category,
            condition=condition,
            location=location,
            online_store_url=online_store_url,
            price=price if price else None,
            listing_fee=current_app.config["MARKETPLACE_FEE_PER_LISTING"],
        )
        db.session.add(listing)
        db.session.flush()

        # Upload photos concurrently via R2 (reuse one boto3 client)
        r2_client = get_r2_client()
        r2_bucket = current_app.config["R2_BUCKET"]
        r2_public = current_app.config["R2_PUBLIC_URL"]
        folder = get_allowed_folder("listing")
        upload_tasks = []

        photos = request.files.getlist("photos")
        for i, photo in enumerate(photos[:4]):
            if photo and photo.filename:
                upload_tasks.append(("photo", i, photo, folder, r2_client, r2_bucket, r2_public))

        if upload_tasks:
            def _do_upload(task):
                kind, idx, file_data, folder, client, bucket, public_base = task
                url = upload_to_r2(file_data, folder, client=client, bucket=bucket, public_base=public_base)
                return ("photo", idx, url)

            with ThreadPoolExecutor(max_workers=5) as executor:
                futures = [executor.submit(_do_upload, t) for t in upload_tasks]
                for future in as_completed(futures):
                    result = future.result()
                    _, idx, url = result
                    db.session.add(ListingPhoto(
                        listing_id=listing.id, photo_url=url, sort_order=idx,
                        is_primary=(idx == 0)
                    ))

        db.session.commit()
        flash("Listing berhasil disimpan sebagai draft. Klik Publish di dashboard untuk mempublikasikan.", "success")
        return redirect(url_for("auth.dashboard", tab="listings"))

    # GET request - add city list
    city_rows = db.session.query(Listing.location).filter(
        Listing.location.isnot(None), Listing.location != "",
        Listing.status.in_(["published", "sold", "habis"])
    ).distinct().order_by(Listing.location).all()
    city_list = sorted(set(row[0].strip() for row in city_rows if row[0] and row[0].strip()))
    return render_template("listing/create.html", categories=CATEGORIES, conditions=CONDITIONS, city_list=city_list)


@listing_bp.route("/<listing_id>/edit", methods=["GET", "POST"])
@login_required
def edit_listing(listing_id):
    """Edit listing (owner only, draft only)."""
    listing = Listing.query.get_or_404(listing_id)
    if listing.user_id != current_user.id:
        flash("Akses ditolak.", "danger")
        return redirect(url_for("listing.list_listings"))
    if listing.status not in ("draft", "rejected", "published", "habis", "sold"):
        flash("Hanya listing yang bisa diedit.", "warning")
        return redirect(url_for("auth.profile"))

    if request.method == "POST":
        listing.title = request.form.get("title", listing.title)
        listing.description = request.form.get("description", listing.description)
        listing.category = request.form.get("category", listing.category)
        listing.condition = request.form.get("condition", listing.condition)
        location_raw = request.form.get("location", listing.location)
        if location_raw:
            listing.location = ", ".join(p.strip().title() for p in location_raw.split(",") if p.strip())
        else:
            listing.location = location_raw
        store_url = request.form.get("online_store_url", listing.online_store_url or "")
        if store_url and not store_url.startswith(("http://", "https://")):
            store_url = "https://" + store_url
        listing.online_store_url = store_url
        price = request.form.get("price")
        if price:
            listing.price = price

        # Delete photos marked for removal
        remove_ids = request.form.getlist("remove_photos")
        if remove_ids:
            ListingPhoto.query.filter(
                ListingPhoto.id.in_(remove_ids),
                ListingPhoto.listing_id == listing.id
            ).delete(synchronize_session=False)

        # Set primary photo
        primary_id = request.form.get("primary_photo", "").strip()
        ListingPhoto.query.filter_by(listing_id=listing.id).update({"is_primary": False})
        if primary_id:
            primary = ListingPhoto.query.filter_by(id=primary_id, listing_id=listing.id).first()
            if primary:
                primary.is_primary = True
        else:
            first = ListingPhoto.query.filter_by(listing_id=listing.id).order_by(ListingPhoto.sort_order).first()
            if first:
                first.is_primary = True

        # Additional photos (add to existing, up to 4 total)
        existing_count = ListingPhoto.query.filter_by(listing_id=listing.id).count()
        r2_client = get_r2_client()
        r2_bucket = current_app.config["R2_BUCKET"]
        r2_public = current_app.config["R2_PUBLIC_URL"]
        folder = get_allowed_folder("listing")
        upload_tasks = []

        photos = request.files.getlist("photos")
        for i, photo in enumerate(photos[:4 - existing_count]):
            if photo and photo.filename:
                upload_tasks.append(("photo", existing_count + i, photo, folder, r2_client, r2_bucket, r2_public))

        if upload_tasks:
            def _do_upload(task):
                kind, idx, file_data, folder, client, bucket, public_base = task
                url = upload_to_r2(file_data, folder, client=client, bucket=bucket, public_base=public_base)
                return ("photo", idx, url)

            with ThreadPoolExecutor(max_workers=5) as executor:
                futures = [executor.submit(_do_upload, t) for t in upload_tasks]
                for future in as_completed(futures):
                    result = future.result()
                    _, idx, url = result
                    db.session.add(ListingPhoto(
                        listing_id=listing.id, photo_url=url, sort_order=idx
                    ))

        db.session.commit()
        flash("Listing berhasil diperbarui.", "success")
        return redirect(url_for("auth.dashboard", tab="listings"))

    # Get city list for the dropdown
    city_rows = db.session.query(Listing.location).filter(
        Listing.location.isnot(None), Listing.location != "",
        Listing.status.in_(["published", "sold", "habis"])
    ).distinct().order_by(Listing.location).all()
    city_list = sorted(set(row[0].strip() for row in city_rows if row[0] and row[0].strip()))
    return render_template("listing/edit.html", listing=listing, categories=CATEGORIES, conditions=CONDITIONS, city_list=city_list)


@listing_bp.route("/<listing_id>/delete", methods=["POST"])
@login_required
def delete_listing(listing_id):
    """Delete listing (owner only)."""
    listing = Listing.query.get_or_404(listing_id)
    if listing.user_id != current_user.id:
        return jsonify({"error": "Akses ditolak"}), 403
    db.session.delete(listing)
    db.session.commit()
    flash("Listing dihapus.", "info")
    return redirect(url_for("auth.profile", tab="listings"))


@listing_bp.route("/<listing_id>/habis", methods=["POST"])
@login_required
def mark_habis(listing_id):
    """Mark listing as sold out / habis (owner only)."""
    listing = Listing.query.get_or_404(listing_id)
    if listing.user_id != current_user.id:
        return jsonify({"error": "Akses ditolak"}), 403
    listing.status = "habis"
    listing.sold_at = datetime.now(timezone.utc)
    db.session.commit()
    flash("Listing ditandai habis.", "info")
    return redirect(url_for("auth.profile", tab="listings"))


@listing_bp.route("/bulk-publish", methods=["POST"])
@login_required
def bulk_publish():
    """Move selected listings from draft to waiting_payment and generate invoice."""
    listing_ids = request.form.getlist("listing_ids")
    if not listing_ids:
        flash("Pilih minimal satu listing.", "warning")
        return redirect(url_for("auth.profile"))

    listings = Listing.query.filter(
        Listing.id.in_(listing_ids),
        Listing.user_id == current_user.id,
        Listing.status == "draft",
    ).all()

    for listing in listings:
        listing.status = "waiting_payment"
        listing.generate_payment_code()

    db.session.commit()

    # Redirect ke halaman invoice
    return redirect(url_for("listing.invoice", ids=",".join([l.id for l in listings])))


@listing_bp.route("/<listing_id>/publish-with-credit", methods=["POST"])
@login_required
def publish_with_credit(listing_id):
    """Publish a single listing using credits. Deduct credits, set status to waiting_approval."""
    listing = Listing.query.get_or_404(listing_id)
    if listing.user_id != current_user.id:
        return jsonify({"error": "Akses ditolak"}), 403
    if listing.status != "draft":
        return jsonify({"error": "Hanya listing draft yang bisa dipublish"}), 400

    days = request.form.get("listing_days", type=int)
    if not days or days < 1:
        return jsonify({"error": "Jumlah hari harus minimal 1"}), 400
    if days > current_user.credits:
        return jsonify({"error": f"Credit tidak cukup. Anda punya {current_user.credits}, butuh {days}."}), 400

    from datetime import timedelta
    start_str = request.form.get("start_date", "").strip()
    if start_str:
        from dateutil.parser import parse as dateparse
        start = dateparse(start_str)
    else:
        start = datetime.now(timezone.utc)
    listing.start_date = start
    listing.listing_days = days
    listing.credits_deducted = days
    listing.expiry_date = start + timedelta(days=days)
    if current_user.auto_approve_listings:
        listing.status = "published"
        listing.approval_status = "approved"
    else:
        listing.status = "waiting_approval"

    current_user.credits -= days

    # Log transaction
    tx = CreditTransaction(
        user_id=current_user.id,
        type="deduction",
        amount=days,
        listing_id=listing.id,
        description=f"Pasang listing: {listing.title} ({days} hari)"
    )
    db.session.add(tx)
    db.session.commit()

    if current_user.auto_approve_listings:
        flash(f"Listing berhasil dipublish! {days} credit dipotong. Sisa credit: {current_user.credits}", "success")
    else:
        flash(f"Listing telah dikirim dan menunggu approval. {days} credit dipotong. Sisa credit: {current_user.credits}", "success")
    return redirect(url_for("auth.profile", tab="listings"))


@listing_bp.route("/<listing_id>/update-credit-days", methods=["POST"])
@login_required
def update_credit_days(listing_id):
    """Update listing days for a waiting_approval listing. Refund old credits, deduct new ones."""
    listing = Listing.query.get_or_404(listing_id)
    if listing.user_id != current_user.id:
        return jsonify({"error": "Akses ditolak"}), 403
    if listing.status != "waiting_approval":
        return jsonify({"error": "Hanya listing waiting approval yang bisa diubah harinya"}), 400

    new_days = request.form.get("listing_days", type=int)
    if not new_days or new_days < 1:
        return jsonify({"error": "Jumlah hari harus minimal 1"}), 400

    old_deducted = listing.credits_deducted or 0
    diff = new_days - old_deducted
    available = current_user.credits + old_deducted  # refund old first conceptually

    if new_days > available:
        return jsonify({"error": f"Credit tidak cukup. Anda punya {current_user.credits} (+{old_deducted} refund = {available}), butuh {new_days}."}), 400

    # Refund old credits, deduct new
    current_user.credits += old_deducted
    current_user.credits -= new_days

    from datetime import timedelta
    start_str = request.form.get("start_date", "").strip()
    if start_str:
        from dateutil.parser import parse as dateparse
        start = dateparse(start_str)
    else:
        start = listing.start_date or datetime.now(timezone.utc)

    listing.start_date = start
    listing.listing_days = new_days
    listing.credits_deducted = new_days
    listing.expiry_date = start + timedelta(days=new_days)

    tx = CreditTransaction(
        user_id=current_user.id,
        type="adjustment",
        amount=diff,
        listing_id=listing.id,
        description=f"Ubah durasi: {old_deducted}→{new_days} hari untuk {listing.title}"
    )
    db.session.add(tx)
    db.session.commit()

    flash(f"Durasi listing diubah: {old_deducted}→{new_days} hari. Sisa credit: {current_user.credits}", "success")
    return redirect(url_for("auth.profile", tab="listings"))


@listing_bp.route("/<listing_id>/stop", methods=["POST"])
@login_required
def stop_listing(listing_id):
    """Stop a published listing early, refund unused days as credits."""
    listing = Listing.query.get_or_404(listing_id)
    if listing.user_id != current_user.id:
        return jsonify({"error": "Akses ditolak"}), 403
    if listing.status not in ("published", "waiting_approval"):
        return jsonify({"error": "Hanya listing aktif yang bisa distop"}), 400

    used_days = 0
    if listing.start_date:
        elapsed = datetime.now(timezone.utc) - listing.start_date.replace(tzinfo=timezone.utc)
        used_days = max(1, elapsed.days + (1 if elapsed.seconds > 0 else 0))
    else:
        used_days = 1  # minimal 1 day if no start date

    total_days = listing.listing_days or listing.credits_deducted or 0
    remaining = max(0, total_days - used_days)

    if remaining > 0:
        current_user.credits += remaining
        tx = CreditTransaction(
            user_id=current_user.id,
            type="refund",
            amount=remaining,
            listing_id=listing.id,
            description=f"Refund stop listing: {listing.title} ({remaining}/{total_days} hari tersisa)"
        )
        db.session.add(tx)

    listing.status = "draft"
    listing.sold_at = None
    listing.expiry_date = None
    listing.credits_deducted = used_days
    db.session.commit()

    flash(f"Listing distop. {remaining} credit dikembalikan. Bisa diedit dan dipublish ulang kapan saja. Sisa credit: {current_user.credits}", "success")
    return redirect(url_for("auth.profile", tab="listings"))


@listing_bp.route("/invoice")
@login_required
def invoice():
    """Invoice page showing items to publish with payment details."""
    ids = request.args.get("ids", "").split(",")
    listings = Listing.query.filter(
        Listing.id.in_(ids),
        Listing.user_id == current_user.id,
        Listing.status == "waiting_payment",
    ).all()

    if not listings:
        flash("Tidak ada listing yang perlu dibayar.", "info")
        return redirect(url_for("auth.profile"))

    total = sum(int(l.listing_fee or 0) + int(l.payment_code or 0) for l in listings)
    fee_only = sum(int(l.listing_fee or 0) for l in listings)

    return render_template(
        "listing/invoice.html",
        listings=listings,
        total=total,
        fee_only=fee_only,
    )


@listing_bp.route("/invoice/<batch_id>/upload-receipt", methods=["POST"])
@login_required
def upload_receipt(batch_id):
    """Upload payment receipt for batch."""
    ids = [i for i in batch_id.split(",") if i.strip()]
    if not ids:
        ids = request.form.getlist("listing_ids")
    listings = Listing.query.filter(
        Listing.id.in_(ids), Listing.user_id == current_user.id
    ).all()

    if not listings:
        flash("Listing tidak ditemukan.", "danger")
        return redirect(url_for("auth.profile"))

    receipt = request.files.get("receipt")
    if not receipt or not receipt.filename:
        flash("Upload bukti bayar.", "danger")
        return redirect(url_for("listing.invoice", ids=batch_id))

    url = upload_to_r2(receipt, get_allowed_folder("receipt"))

    for listing in listings:
        db.session.add(PaymentReceipt(
            listing_id=listing.id,
            receipt_url=url,
        ))

    db.session.commit()
    flash("Bukti bayar berhasil diupload. Admin akan verifikasi pembayaran Anda.", "success")
    return redirect(url_for("auth.profile", tab="listings"))


# ── API Routes ──

@listing_bp.route("/api/listings")
def api_list_listings():
    page = request.args.get("page", 1, type=int)
    per_page = current_app.config["ITEMS_PER_PAGE"]
    category = request.args.get("category")
    location = request.args.get("location")
    sort = request.args.get("sort", "newest")

    from datetime import timedelta
    cutoff = datetime.now(timezone.utc) - timedelta(days=10)
    query = Listing.query.filter(
        db.or_(
            Listing.status == "published",
            db.and_(Listing.status.in_(["sold", "habis"]), db.or_(Listing.sold_at == None, Listing.sold_at >= cutoff))
        )
    )
    if category:
        query = query.filter_by(category=category)
    if location:
        query = query.filter(Listing.location.ilike(f"%{location}%"))

    if sort == "cheapest":
        query = query.order_by(Listing.price.asc())
    else:
        query = query.order_by(db.desc("published_at"))

    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    return jsonify({
        "listings": [l.to_dict() for l in pagination.items],
        "page": page,
        "pages": pagination.pages,
        "total": pagination.total,
    })


@listing_bp.route("/api/listings/<listing_id>")
def api_detail_listing(listing_id):
    listing = Listing.query.get_or_404(listing_id)
    return jsonify({"listing": listing.to_dict(include_owner=True)})


@listing_bp.route("/api/listings", methods=["POST"])
@login_required
def api_create_listing():
    if not current_user.phone:
        return jsonify({"error": "Nomor WhatsApp diperlukan"}), 403

    data = request.get_json() or {}
    title = data.get("title", "").strip()
    if not title:
        return jsonify({"error": "Judul wajib diisi"}), 400

    store_url = (data.get("online_store_url") or "").strip()
    if store_url and not store_url.startswith(("http://", "https://")):
        store_url = "https://" + store_url

    listing = Listing(
        id=str(uuid.uuid4()),
        user_id=current_user.id,
        title=title,
        description=data.get("description", ""),
        category=data.get("category", "Angkutan"),
        condition=data.get("condition", "Bekas"),
        location=data.get("location"),
        online_store_url=store_url,
        price=data.get("price"),
        listing_fee=current_app.config["MARKETPLACE_FEE_PER_LISTING"],
    )
    db.session.add(listing)
    db.session.commit()

    return jsonify({"success": True, "listing": listing.to_dict()}), 201


@listing_bp.route("/api/listings/<listing_id>", methods=["PUT"])
@login_required
def api_edit_listing(listing_id):
    listing = Listing.query.get_or_404(listing_id)
    if listing.user_id != current_user.id:
        return jsonify({"error": "Akses ditolak"}), 403
    if listing.status not in ("draft", "rejected"):
        return jsonify({"error": "Hanya listing draft yang bisa diedit"}), 400

    data = request.get_json() or {}
    for field in ["title", "description", "category", "condition", "location"]:
        if field in data:
            setattr(listing, field, data[field])
    if "online_store_url" in data:
        store_url = (data["online_store_url"] or "").strip()
        if store_url and not store_url.startswith(("http://", "https://")):
            store_url = "https://" + store_url
        listing.online_store_url = store_url
    if "price" in data:
        listing.price = data["price"]

    db.session.commit()
    return jsonify({"success": True, "listing": listing.to_dict()})


@listing_bp.route("/api/listings/<listing_id>", methods=["DELETE"])
@login_required
def api_delete_listing(listing_id):
    listing = Listing.query.get_or_404(listing_id)
    if listing.user_id != current_user.id:
        return jsonify({"error": "Akses ditolak"}), 403
    db.session.delete(listing)
    db.session.commit()
    return jsonify({"success": True})


@listing_bp.route("/api/listings/bulk-publish", methods=["POST"])
@login_required
def api_bulk_publish():
    data = request.get_json() or {}
    ids = data.get("listing_ids", [])
    if not ids:
        return jsonify({"error": "Pilih minimal satu listing"}), 400

    listings = Listing.query.filter(
        Listing.id.in_(ids), Listing.user_id == current_user.id, Listing.status == "draft"
    ).all()

    for listing in listings:
        listing.status = "waiting_payment"
        listing.generate_payment_code()

    db.session.commit()

    return jsonify({
        "success": True,
        "invoice": {
            "listings": [l.to_dict() for l in listings],
            "total": sum(int(l.listing_fee or 0) + int(l.payment_code or 0) for l in listings),
            "fee_only": sum(int(l.listing_fee or 0) for l in listings),
        }
    })


@listing_bp.route("/api/listings/my")
@login_required
def api_my_listings():
    listings = current_user.listings.order_by(db.desc("created_at")).all()
    return jsonify({"listings": [l.to_dict() for l in listings]})


@listing_bp.route("/api/listings/<listing_id>/like", methods=["POST"])
@login_required
def api_toggle_like(listing_id):
    Listing.query.get_or_404(listing_id)
    data = request.get_json() or {}
    like_type = data.get("type", "like")

    existing = ListingLike.query.filter_by(
        user_id=current_user.id, listing_id=listing_id
    ).first()

    if existing:
        if existing.type == like_type:
            db.session.delete(existing)
            db.session.commit()
            return jsonify({"success": True, "action": "removed"})
        existing.type = like_type
    else:
        db.session.add(ListingLike(
            user_id=current_user.id, listing_id=listing_id, type=like_type
        ))

    db.session.commit()
    return jsonify({"success": True, "action": like_type})


@listing_bp.route("/api/listings/<listing_id>/report", methods=["POST"])
def api_report_listing(listing_id):
    Listing.query.get_or_404(listing_id)
    data = request.get_json() or {}

    report = ListingReport(
        reporter_name=data.get("reporter_name", "Anonim"),
        contact=data.get("contact", ""),
        description=data.get("description", ""),
        listing_id=listing_id,
    )
    db.session.add(report)
    db.session.commit()
    return jsonify({"success": True, "message": "Laporan terkirim"})


@listing_bp.route("/api/listings/<listing_id>/rate-seller", methods=["POST"])
@login_required
def api_rate_seller(listing_id):
    listing = Listing.query.get_or_404(listing_id)
    if listing.user_id == current_user.id:
        return jsonify({"error": "Tidak bisa rating diri sendiri"}), 400

    data = request.get_json() or {}
    rating = data.get("rating")
    if not rating or rating < 1 or rating > 5:
        return jsonify({"error": "Rating harus 1-5"}), 400

    rating = SellerRating(
        rater_id=current_user.id,
        seller_id=listing.user_id,
        listing_id=listing_id,
        rating=rating,
        testimoni=data.get("testimoni", ""),
    )
    db.session.add(rating)
    db.session.commit()
    return jsonify({"success": True})


# ── Admin API ──

@listing_bp.route("/api/admin/listings")
@admin_required
def api_admin_listings():
    status = request.args.get("status", "waiting_payment")
    listings = Listing.query.filter_by(status=status).order_by(db.desc("created_at")).all()
    return jsonify({"listings": [l.to_dict(include_owner=True) for l in listings]})


@listing_bp.route("/api/admin/listings/<listing_id>/publish", methods=["PUT"])
@admin_required
def api_admin_publish(listing_id):
    listing = Listing.query.get_or_404(listing_id)
    listing.status = "published"
    listing.payment_confirmed = True
    listing.payment_confirmed_at = datetime.now(timezone.utc)
    listing.published_at = datetime.now(timezone.utc)
    db.session.commit()

    from app.services.notifications import notify_member_listing_published
    notify_member_listing_published(listing)

    return jsonify({"success": True, "listing": listing.to_dict()})


@listing_bp.route("/api/admin/listings/batch-approve", methods=["PUT"])
@admin_required
def api_admin_batch_approve():
    data = request.get_json(force=True)
    ids = data.get("ids", [])
    if not ids:
        return jsonify({"success": False, "error": "No listing IDs provided"}), 400

    listings = Listing.query.filter(Listing.id.in_(ids)).all()
    count = 0
    for listing in listings:
        listing.status = "published"
        listing.payment_confirmed = True
        listing.payment_confirmed_at = datetime.now(timezone.utc)
        listing.published_at = datetime.now(timezone.utc)
        count += 1

    db.session.commit()

    from app.services.notifications import notify_member_listing_published
    for listing in listings:
        notify_member_listing_published(listing)

    return jsonify({"success": True, "count": count})


@listing_bp.route("/api/admin/listings/<listing_id>/reject", methods=["PUT"])
@admin_required
def api_admin_reject(listing_id):
    listing = Listing.query.get_or_404(listing_id)
    listing.status = "rejected"
    db.session.commit()
    return jsonify({"success": True})


@listing_bp.route("/api/admin/listings/<listing_id>/confirm-payment", methods=["PUT"])
@admin_required
def api_admin_confirm_payment(listing_id):
    """Admin confirms payment received for a listing."""
    listing = Listing.query.get_or_404(listing_id)
    listing.payment_confirmed = True
    listing.payment_confirmed_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify({"success": True, "listing": listing.to_dict()})


@listing_bp.route("/api/admin/listings/<listing_id>/unconfirm-payment", methods=["PUT"])
@admin_required
def api_admin_unconfirm_payment(listing_id):
    """Admin marks payment as not received."""
    listing = Listing.query.get_or_404(listing_id)
    listing.payment_confirmed = False
    listing.payment_confirmed_at = None
    db.session.commit()
    return jsonify({"success": True})


@listing_bp.route("/api/seller/<user_id>/listing-count")
def api_seller_listing_count(user_id):
    """Return total listing count for a seller (published + sold/habis)."""
    from app.models.user import User
    seller = db.session.get(User, user_id)
    if not seller:
        return jsonify({"error": "User tidak ditemukan"}), 404

    count = Listing.query.filter(
        Listing.user_id == user_id,
        Listing.status.in_(["published", "sold", "habis"]),
    ).count()

    return jsonify({"count": count})


@listing_bp.route("/seller/<user_id>/listings")
def seller_listings(user_id):
    """Show all listings from a seller – active (published) then sold/habis."""
    from app.models.user import User
    seller = db.session.get(User, user_id)
    if not seller:
        abort(404)

    search = request.args.get("q", "").strip()

    # Active listings
    active_q = Listing.query.filter_by(user_id=user_id, status="published")
    if search:
        active_q = active_q.filter(Listing.title.ilike(f"%{search}%"))

    active_listings = active_q.order_by(Listing.published_at.desc()).all()

    # Sold/habis listings (only search if no search or same terms apply)
    sold_q = Listing.query.filter(
        Listing.user_id == user_id,
        Listing.status.in_(["sold", "habis"]),
    )
    if search:
        sold_q = sold_q.filter(Listing.title.ilike(f"%{search}%"))

    sold_listings = sold_q.order_by(Listing.sold_at.desc()).all()

    total_count = len(active_listings) + len(sold_listings)

    return render_template(
        "listing/seller_listings.html",
        seller=seller,
        active_listings=active_listings,
        sold_listings=sold_listings,
        total_count=total_count,
        search=search,
    )
