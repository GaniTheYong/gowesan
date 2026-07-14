"""Place & POI routes."""
import uuid
import requests

from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from flask_login import login_required, current_user

from app.extensions import db
from app.models.place import Place, PlacePhoto, PlaceLike, PlaceReport, PlaceReview, PlaceComment
from app.middleware import admin_required
from app.services.r2 import upload_to_r2, get_allowed_folder

place_bp = Blueprint("place", __name__)

PLACE_CATEGORIES = [
    "Cafe & Resto", "Bengkel Sepeda", "Homestay", "Spot Foto",
    "Spot Cycling", "Taman & Alam", "Toko Sepeda", "Lainnya"
]


@place_bp.route("")
def list_places():
    page = request.args.get("page", 1, type=int)
    per_page = current_app.config["ITEMS_PER_PAGE"]
    category = request.args.get("category", "")
    location = request.args.get("location", "").strip()

    query = Place.query.filter_by(status="published")
    query = query.filter(Place.approval_status == "approved")
    if category and category in PLACE_CATEGORIES:
        query = query.filter_by(category=category)
    if location:
        query = query.filter(Place.city.ilike(f"%{location}%"))

    places = query.order_by(db.desc("created_at")).paginate(page=page, per_page=per_page, error_out=False)

    # Fallback: if filter by city returned nothing, show random all places
    all_places = None
    if location and places.total == 0:
        q2 = Place.query.filter_by(status="published").filter(Place.approval_status == "approved")
        if category and category in PLACE_CATEGORIES:
            q2 = q2.filter_by(category=category)
        all_places = q2.order_by(db.func.random()).all()

    places_data = [{"id": p.id, "title": p.title, "lat": p.lat, "lng": p.lng, "category": p.category} for p in (places.items if not (location and places.total == 0) else all_places) if p.lat and p.lng]
    return render_template("place/browse.html", places=places, places_data=places_data, categories=PLACE_CATEGORIES, all_places=all_places, searched_city=location)


@place_bp.route("/<place_id>")
def detail_place(place_id):
    place = Place.query.get_or_404(place_id)
    return render_template("place/detail.html", place=place)


@place_bp.route("/create", methods=["GET", "POST"])
def create_place():
    """Buat tempat baru — GET redirect ke dashboard, POST proses form."""
    if request.method == "GET":
        if not current_user.is_authenticated:
            flash("Untuk membuat tempat, silakan login terlebih dahulu, lalu buka menu Tempat di area member.", "warning")
            return redirect(url_for("auth.login"))
        return redirect(url_for("auth.profile", tab="places"))

    # POST — butuh login
    if not current_user.is_authenticated:
        flash("Silakan login terlebih dahulu.", "warning")
        return redirect(url_for("auth.login"))


    title = request.form.get("title", "").strip()
    action = request.form.get("action", "save_draft")

    if not title:
        flash("Judul wajib diisi.", "danger")
        return redirect(url_for("auth.profile", tab="places"))

    place = Place(
        id=str(uuid.uuid4()),
        user_id=current_user.id,
        title=title,
        description=request.form.get("description", "").strip(),
        category=request.form.get("category", "Cafe & Resto"),
        lat=float(request.form["lat"]) if request.form.get("lat") else None,
        lng=float(request.form["lng"]) if request.form.get("lng") else None,
        google_maps_url=request.form.get("google_maps_url", "").strip(),
        province=request.form.get("place_province", "").strip(),
        city=request.form.get("place_city", "").strip(),
        address=request.form.get("address", "").strip(),
        is_poi=False,
        status="draft",
        approval_status="pending",
    )

    if action == "publish":
        place.approval_status = "submitted"

    db.session.add(place)
    db.session.flush()

    # Upload photos
    photos = request.files.getlist("photos")
    photos = [p for p in photos if p and p.filename]
    for i, photo in enumerate(photos[:4]):
        url = upload_to_r2(photo, get_allowed_folder("place"))
        db.session.add(PlacePhoto(place_id=place.id, photo_url=url, sort_order=i))

    # Upload video
    video = request.files.get("video")
    if video and video.filename:
        video_url = upload_to_r2(video, get_allowed_folder("place_video"))
        place.video_url = video_url
        # Add video_url column if not exists — handled below

    db.session.commit()

    if action == "publish":
        flash("Tempat dikirim dan menunggu approval admin.", "success")
    else:
        flash("Tempat disimpan sebagai draft.", "success")

    return redirect(url_for("auth.profile", tab="places"))

    return render_template("place/create.html", categories=PLACE_CATEGORIES)


@place_bp.route("/edit/<place_id>", methods=["GET", "POST"])
@login_required
def edit_place(place_id):
    place = Place.query.get_or_404(place_id)
    if place.user_id != current_user.id:
        flash("Tidak diizinkan.", "danger")
        return redirect(url_for("auth.profile", tab="places"))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        action = request.form.get("action", "save_draft")

        if not title:
            flash("Judul wajib diisi.", "danger")
            return redirect(url_for("auth.profile", tab="places"))

        place.title = title
        place.description = request.form.get("description", "").strip()
        place.category = request.form.get("category", "Cafe & Resto")
        place.google_maps_url = request.form.get("google_maps_url", "").strip()
        place.province = request.form.get("place_province", "").strip()
        place.city = request.form.get("place_city", "").strip()
        place.address = request.form.get("address", "").strip()
        if request.form.get("lat"):
            place.lat = float(request.form["lat"])
        if request.form.get("lng"):
            place.lng = float(request.form["lng"])

        if action == "publish":
            place.approval_status = "submitted"

        # Delete photos marked for removal
        remove_ids = request.form.getlist("remove_photos")
        if remove_ids:
            PlacePhoto.query.filter(
                PlacePhoto.id.in_(remove_ids),
                PlacePhoto.place_id == place.id
            ).delete(synchronize_session=False)

        # Set primary photo
        primary_id = request.form.get("primary_photo", "").strip()
        # Mark all photos as not primary first
        PlacePhoto.query.filter_by(place_id=place.id).update({"is_primary": False})
        if primary_id:
            primary = PlacePhoto.query.filter_by(id=primary_id, place_id=place.id).first()
            if primary:
                primary.is_primary = True
        else:
            # If no primary selected, make first photo primary
            first = PlacePhoto.query.filter_by(place_id=place.id).order_by(PlacePhoto.sort_order).first()
            if first:
                first.is_primary = True

        # Upload new photos (add to existing up to 4)
        existing_count = PlacePhoto.query.filter_by(place_id=place.id).count()
        photos = request.files.getlist("photos")
        photos = [p for p in photos if p and p.filename]
        for i, photo in enumerate(photos[:4 - existing_count]):
            url = upload_to_r2(photo, get_allowed_folder("place"))
            is_first_addition = (existing_count == 0 and i == 0)
            db.session.add(PlacePhoto(
                place_id=place.id,
                photo_url=url,
                sort_order=existing_count + i,
                is_primary=is_first_addition
            ))

        video = request.files.get("video")
        if video and video.filename:
            video_url = upload_to_r2(video, get_allowed_folder("place_video"))
            place.video_url = video_url

        db.session.commit()

        if action == "publish":
            flash("Tempat dikirim dan menunggu approval admin.", "success")
        else:
            flash("Draft tempat diperbarui.", "success")

        return redirect(url_for("auth.profile", tab="places"))

    return render_template("place/edit.html", place=place, categories=PLACE_CATEGORIES)


@place_bp.route("/delete/<place_id>", methods=["POST"])
@login_required
def delete_place(place_id):
    place = Place.query.get_or_404(place_id)
    if place.user_id != current_user.id and not current_user.is_admin:
        flash("Tidak diizinkan.", "danger")
        return redirect(url_for("auth.profile", tab="places"))
    db.session.delete(place)
    db.session.commit()
    flash("Tempat dihapus.", "success")
    return redirect(url_for("auth.profile", tab="places"))


@place_bp.route("/submit/<place_id>", methods=["POST"])
@login_required
def submit_draft_place(place_id):
    place = Place.query.get_or_404(place_id)
    if place.user_id != current_user.id:
        flash("Tidak diizinkan.", "danger")
        return redirect(url_for("auth.profile", tab="places"))
    if place.approval_status != "pending":
        flash("Hanya draft yang bisa dikirim.", "warning")
        return redirect(url_for("auth.profile", tab="places"))
    place.approval_status = "submitted"
    db.session.commit()
    flash("Tempat dikirim dan menunggu approval admin.", "success")
    return redirect(url_for("auth.profile", tab="places"))


# ── API ──

@place_bp.route("/api/places")
def api_list_places():
    page = request.args.get("page", 1, type=int)
    per_page = current_app.config["ITEMS_PER_PAGE"]
    category = request.args.get("category")
    is_poi = request.args.get("poi")

    query = Place.query.filter_by(status="published")
    if category:
        query = query.filter_by(category=category)
    if is_poi is not None:
        query = query.filter_by(is_poi=is_poi == "true")

    pagination = query.order_by(
        db.desc("is_featured"), db.desc("created_at")
    ).paginate(page=page, per_page=per_page, error_out=False)

    return jsonify({
        "places": [p.to_dict() for p in pagination.items],
        "page": page, "pages": pagination.pages, "total": pagination.total,
    })


@place_bp.route("/api/places/<place_id>")
def api_detail_place(place_id):
    place = Place.query.get_or_404(place_id)
    return jsonify({"place": place.to_dict()})


@place_bp.route("/api/places", methods=["POST"])
@login_required
def api_create_place():
    data = request.get_json() or {}
    title = data.get("title", "").strip()
    if not title:
        return jsonify({"error": "Judul wajib diisi"}), 400

    place = Place(
        id=str(uuid.uuid4()), user_id=current_user.id,
        title=title, description=data.get("description", ""),
        category=data.get("category", "spotted"),
        lat=data.get("lat"), lng=data.get("lng"),
        google_maps_url=data.get("google_maps_url"),
        province=data.get("province"),
        city=data.get("city"),
        address=data.get("address"),
        is_poi=data.get("is_poi", False),
        status="draft",
    )
    db.session.add(place)
    db.session.commit()
    return jsonify({"success": True, "place": place.to_dict()}), 201


@place_bp.route("/api/places/<place_id>", methods=["PUT"])
@login_required
def api_edit_place(place_id):
    place = Place.query.get_or_404(place_id)
    if place.user_id != current_user.id:
        return jsonify({"error": "Akses ditolak"}), 403
    data = request.get_json() or {}
    for field in ["title", "description", "category", "google_maps_url", "province", "city", "address"]:
        if field in data:
            setattr(place, field, data[field])
    for field in ["lat", "lng"]:
        if field in data:
            setattr(place, field, data[field])
    db.session.commit()
    return jsonify({"success": True, "place": place.to_dict()})


@place_bp.route("/api/places/<place_id>", methods=["DELETE"])
@login_required
def api_delete_place(place_id):
    place = Place.query.get_or_404(place_id)
    if place.user_id != current_user.id and not current_user.is_admin:
        return jsonify({"error": "Akses ditolak"}), 403
    db.session.delete(place)
    db.session.commit()
    return jsonify({"success": True})


@place_bp.route("/api/places/<place_id>/like", methods=["POST"])
@login_required
def api_toggle_place_like(place_id):
    Place.query.get_or_404(place_id)
    data = request.get_json() or {}
    like_type = data.get("type", "like")

    existing = PlaceLike.query.filter_by(user_id=current_user.id, place_id=place_id).first()
    if existing:
        if existing.type == like_type:
            db.session.delete(existing)
            db.session.commit()
            return jsonify({"success": True, "action": "removed"})
        existing.type = like_type
    else:
        db.session.add(PlaceLike(user_id=current_user.id, place_id=place_id, type=like_type))
    db.session.commit()
    return jsonify({"success": True, "action": like_type})


@place_bp.route("/api/places/<place_id>/report", methods=["POST"])
def api_report_place(place_id):
    Place.query.get_or_404(place_id)
    data = request.get_json() or {}
    db.session.add(PlaceReport(
        reporter_name=data.get("reporter_name", "Anonim"),
        contact=data.get("contact", ""),
        description=data.get("description", ""),
        place_id=place_id,
    ))
    db.session.commit()
    return jsonify({"success": True})


@place_bp.route("/api/places/<place_id>/review", methods=["POST"])
@login_required
def api_review_place(place_id):
    Place.query.get_or_404(place_id)
    data = request.get_json() or {}
    rating = data.get("rating")
    if not rating or rating < 1 or rating > 5:
        return jsonify({"error": "Rating harus 1-5"}), 400

    existing = PlaceReview.query.filter_by(user_id=current_user.id, place_id=place_id).first()
    if existing:
        existing.rating = rating
        existing.comment = data.get("comment", existing.comment)
    else:
        db.session.add(PlaceReview(user_id=current_user.id, place_id=place_id, rating=rating, comment=data.get("comment")))
    db.session.commit()
    return jsonify({"success": True})


@place_bp.route("/api/places/<place_id>/comment", methods=["POST"])
@login_required
def api_comment_place(place_id):
    Place.query.get_or_404(place_id)
    data = request.get_json() or {}
    body = (data.get("body") or "").strip()
    if not body:
        return jsonify({"error": "Komentar tidak boleh kosong."}), 400

    comment = PlaceComment(user_id=current_user.id, place_id=place_id, body=body)
    db.session.add(comment)
    db.session.commit()

    return jsonify({
        "success": True,
        "comment": {
            "id": comment.id,
            "body": comment.body,
            "user_name": current_user.display_name,
            "user_avatar": current_user.avatar_url or "",
            "created_at": comment.created_at.strftime("%d %b %Y, %H:%M"),
        },
    })


@place_bp.route("/api/places/my")
@login_required
def api_my_places():
    places = current_user.places.order_by(db.desc("created_at")).all()
    return jsonify({"places": [p.to_dict() for p in places]})


@place_bp.route("/api/geo/reverse")
def api_reverse_geocode():
    """Auto-detect province & city from coordinates or GMaps URL."""
    lat = request.args.get("lat", type=float)
    lng = request.args.get("lng", type=float)
    url = request.args.get("url", "").strip()

    # If URL provided without coordinates, try to resolve shortened URL
    place_name_from_url = ""
    if url and (not lat or not lng):
        try:
            # Follow redirect to get full URL (maps.app.goo.gl → full URL)
            import re
            head = requests.head(url, allow_redirects=True, timeout=8,
                                headers={"User-Agent": "Mozilla/5.0"})
            resolved_url = head.url
            # Extract coordinates from resolved URL
            m = re.search(r'@(-?\d+\.\d+),(-?\d+\.\d+)', resolved_url)
            if not m:
                m = re.search(r'[?&]q=(-?\d+\.\d+),(-?\d+\.\d+)', resolved_url)
            if not m:
                m = re.search(r'!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)', resolved_url)
            if m:
                lat = float(m.group(1))
                lng = float(m.group(2))
            else:
                # Extract nama tempat dari path /place/NAMA/
                pm = re.search(r'/place/([^/]+)', resolved_url)
                if pm:
                    from urllib.parse import unquote
                    place_name_from_url = unquote(pm.group(1)).replace('+', ' ')
        except Exception:
            pass  # fall through — lat/lng still None

    # If still no coordinates, try forward geocode from place name
    if (not lat or not lng) and place_name_from_url:
        try:
            def _forward_geocode(query):
                nom = requests.get(
                    "https://nominatim.openstreetmap.org/search",
                    params={"q": query, "format": "json", "limit": 1},
                    headers={"User-Agent": "Gowesan/2.0"},
                    timeout=8,
                )
                data = nom.json() if nom.ok else []
                if data:
                    return float(data[0]["lat"]), float(data[0]["lon"])
                return None, None

            # 1) Coba nama asli
            lat, lng = _forward_geocode(place_name_from_url)

            # 2) Gagal? Coba ambil kecamatan & kota dari alamat
            if not lat or not lng:
                parts = [p.strip() for p in place_name_from_url.split(",")]
                kecamatan = next((p for p in parts if p.lower().startswith("kecamatan ")), "")
                kota = next((p for p in parts if p.lower().startswith("kota ")), "")
                if kecamatan and kota:
                    lat, lng = _forward_geocode(f"{kecamatan}, {kota}")
                elif kota:
                    lat, lng = _forward_geocode(kota)

            # 3) Masih gagal? Coba bagian terakhir non-numeric
            if not lat or not lng:
                for p in reversed(parts):
                    if len(p) > 3 and not any(c.isdigit() for c in p):
                        lat, lng = _forward_geocode(p)
                        if lat: break
        except Exception:
            pass

    if not lat or not lng:
        return jsonify({"error": "Koordinat tidak ditemukan. Gunakan link GMaps lengkap atau klik pin merah."}), 400

    try:
        resp = requests.get(
            "https://api.bigdatacloud.net/data/reverse-geocode-client",
            params={"latitude": lat, "longitude": lng, "localityLanguage": "id"},
            headers={"User-Agent": "Gowesan/2.0"},
            timeout=8,
        )
        data = resp.json() if resp.ok else {}
    except Exception:
        return jsonify({"error": "Gagal menghubungi layanan geocoding"}), 502

    # Province: adminLevel 4 from localityInfo.administrative
    province = ""
    city = data.get("city", "")
    locality_info = data.get("localityInfo", {})

    for admin in locality_info.get("administrative", []):
        if admin.get("adminLevel") == 4:
            province = admin.get("name", "")
        elif admin.get("adminLevel") == 5 and not city:
            city = admin.get("name", "")

    display_name_parts = []
    if data.get("locality"):
        display_name_parts.append(data["locality"])
    if city and city not in display_name_parts:
        display_name_parts.append(city)
    if province and province not in display_name_parts:
        display_name_parts.append(province)
    display_name = ", ".join(display_name_parts)

    from flask import make_response
    resp = make_response(jsonify({
        "province": province,
        "city": city,
        "display_name": display_name,
        "lat": lat,
        "lng": lng,
    }))
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp


# ── Admin API ──

@place_bp.route("/api/admin/places/pending")
@admin_required
def api_pending_places():
    """Daftar tempat menunggu approval."""
    places = Place.query.filter(Place.approval_status.in_(["pending", "submitted"])).order_by(db.desc("created_at")).all()
    return jsonify({
        "places": [
            {
                "id": p.id,
                "title": p.title,
                "category": p.category,
                "author_name": p.author.display_name if p.author else None,
                "author_id": p.user_id,
                "status": p.status,
                "province": p.province,
                "city": p.city,
                "created_at": p.created_at.isoformat() if p.created_at else None,
            }
            for p in places
        ]
    })


@place_bp.route("/api/admin/places/<place_id>/approve", methods=["PUT"])
@admin_required
def api_approve_place(place_id):
    """Approve or reject a place."""
    place = Place.query.get_or_404(place_id)
    data = request.get_json() or {}
    action = data.get("action", "approve")
    if action == "approve":
        place.approval_status = "approved"
        place.status = "published"
    elif action == "reject":
        place.approval_status = "rejected"
        place.status = "draft"
    db.session.commit()
    return jsonify({"success": True})
