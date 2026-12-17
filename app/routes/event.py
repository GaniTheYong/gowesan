"""Event & Ride routes."""
import uuid
import math
from datetime import datetime, timezone

from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from flask_login import login_required, current_user

from app.extensions import db
from app.models.event import Event, EventPhoto, EventParticipant, EventCheckpoint, EventCheckin, EventRating
from app.models.community import Community, CommunityMember
from app.middleware import admin_required
from app.services.r2 import upload_to_r2, get_allowed_folder

event_bp = Blueprint("event", __name__)

PACE_OPTIONS = ["easy", "moderate", "hard", "race"]

PACE_DISPLAY = {
    "easy": "Mudah/Easy",
    "moderate": "Sedang/Moderate",
    "hard": "Berat/Hard",
    "race": "Balap/Race",
}
CHECKPOINT_RADIUS_METERS = 100  # GPS verification radius


# ── HTML Routes ──

@event_bp.route("")
def list_events():
    """Browse events."""
    page = request.args.get("page", 1, type=int)
    per_page = current_app.config["ITEMS_PER_PAGE"]
    pace = request.args.get("pace", "")
    location = request.args.get("locations", "").strip()
    selected_locations = [l.strip() for l in location.split(",") if l.strip()] if location else []
    single_loc = request.args.get("location", "").strip()
    if single_loc and single_loc not in selected_locations:
        selected_locations.append(single_loc)
        location = ",".join(selected_locations) if selected_locations else single_loc

    # Always show public events only
    query = Event.query.filter(Event.status.in_(["open", "full"]), Event.event_type == "public")

    if selected_locations:
        query = query.filter(Event.city.in_(selected_locations))
    if pace:
        query = query.filter_by(pace=pace)

    events = query.order_by(Event.start_date.asc()).paginate(page=page, per_page=per_page, error_out=False)

    # Collect unique cities for dropdown
    city_rows = db.session.query(Event.city).filter(
        Event.city.isnot(None),
        Event.city != "",
        Event.status.in_(["open", "full"]),
        Event.event_type == "public"
    ).distinct().order_by(Event.city).all()
    city_list = sorted(set(row[0].strip() for row in city_rows if row[0] and row[0].strip()))

    all_events = None
    if selected_locations and events.total == 0:
        q2 = Event.query.filter(Event.status.in_(["open", "full"]), Event.event_type == "public")
        if pace:
            q2 = q2.filter_by(pace=pace)
        all_events = q2.order_by(Event.start_date.asc()).all()

    return render_template("event/browse.html",
        events=events,
        pace_options=PACE_OPTIONS,
        pace_display=PACE_DISPLAY,
        all_events=all_events,
        searched_city=location,
        current_pace=pace,
        city_list=city_list,
    )


@event_bp.route("/<event_id>")
def detail_event(event_id):
    """Event detail page."""
    event = Event.query.get_or_404(event_id)
    checkpoints = event.checkpoints
    checkins = EventCheckin.query.filter(
        EventCheckin.checkpoint_id.in_([c.id for c in checkpoints])
    ).order_by(db.desc("checkin_time")).all() if current_user.is_authenticated else []

    # Check participation status for current user
    participation_status = None
    is_registered = False
    if current_user.is_authenticated:
        p = event.get_participation(current_user.id)
        if p:
            participation_status = p.status
            is_registered = p.status == "approved"

    return render_template(
        "event/detail.html",
        event=event,
        checkpoints=checkpoints,
        checkins=checkins,
        is_registered=is_registered,
        participation_status=participation_status,
    )


@event_bp.route("/create", methods=["GET", "POST"])
def create_event():
    """Create new event — GET redirect ke dashboard, POST proses form."""
    if request.method == "GET":
        if not current_user.is_authenticated:
            flash("Untuk membuat event, silakan login terlebih dahulu, lalu buka menu Event di area member.", "warning")
            return redirect(url_for("auth.login"))
        return redirect(url_for("auth.profile", tab="events"))

    # POST — butuh login
    if not current_user.is_authenticated:
        flash("Silakan login terlebih dahulu.", "warning")
        return redirect(url_for("auth.login"))

    """Create new event."""
    # Fetch user's communities for dropdown
    user_communities = CommunityMember.query.filter_by(
        user_id=current_user.id, status="approved"
    ).filter(CommunityMember.role.in_(["creator", "admin"])).all()
    community_choices = [(m.community_id, m.community.name) for m in user_communities if m.community]

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        event_type = request.form.get("event_type", "public")
        community_id = None  # private events don't use community association
        pace = request.form.get("pace", "moderate")
        route_name = request.form.get("route_name", "").strip()
        distance_km = request.form.get("distance_km", "").strip()
        start_date = request.form.get("start_date", "")
        start_time = request.form.get("start_time", "06:00")
        end_date = request.form.get("end_date", "").strip()
        start_location = request.form.get("start_location", "").strip()
        finish_location = request.form.get("finish_location", "").strip()
        gmaps_start = request.form.get("gmaps_start", "").strip()
        gmaps_end = request.form.get("gmaps_end", "").strip()
        finish_coordinate = request.form.get("finish_coordinate", "").strip()
        max_participants = request.form.get("max_participants", "").strip()
        ticket_price = request.form.get("ticket_price", "0").strip()
        city = request.form.get("city", "").strip()
        # Normalize city casing
        if city:
            city = city.title()

        if not title or not start_date:
            flash("Judul dan tanggal mulai wajib diisi.", "danger")
            return redirect(url_for("auth.profile", tab="events"))
        if not city:
            flash("Kota wajib diisi.", "danger")
            return redirect(url_for("auth.profile", tab="events"))

        event = Event(
            id=str(uuid.uuid4()),
            creator_id=current_user.id,
            community_id=community_id,
            title=title,
            description=description,
            event_type=event_type,
            pace=pace,
            route_name=route_name,
            distance_km=float(distance_km) if distance_km else None,
            start_date=datetime.strptime(f"{start_date} {start_time}", "%Y-%m-%d %H:%M") if start_date else None,
            end_date=datetime.strptime(f"{end_date} {start_time}", "%Y-%m-%d %H:%M") if end_date else None,
            start_location=start_location,
            finish_location=finish_location,
            gmaps_start=gmaps_start or None,
            gmaps_end=gmaps_end or None,
            finish_coordinate=finish_coordinate,
            city=city,
            max_participants=int(max_participants) if max_participants else None,
            ticket_price=int(ticket_price) if ticket_price else 0,
            status="draft",
        )
        db.session.add(event)
        db.session.flush()

        # Upload poster
        poster = request.files.get("poster")
        if poster and poster.filename:
            event.poster_url = upload_to_r2(poster, get_allowed_folder("event"))
            db.session.flush()

        # Upload GPX
        gpx = request.files.get("gpx_file")
        if gpx and gpx.filename:
            event.route_gpx = upload_to_r2(gpx, get_allowed_folder("event"))
            db.session.flush()

        # Upload additional photos (max 3)
        photos = request.files.getlist("photos")
        photos = [p for p in photos if p and p.filename]
        for i, photo in enumerate(photos[:3]):
            url = upload_to_r2(photo, get_allowed_folder("event"))
            db.session.add(EventPhoto(event_id=event.id, user_id=current_user.id, photo_url=url))

        # Checkpoints
        cp_names = request.form.getlist("checkpoint_name")
        cp_lats = request.form.getlist("checkpoint_lat")
        cp_lngs = request.form.getlist("checkpoint_lng")
        for i, name in enumerate(cp_names):
            if name.strip() and i < len(cp_lats) and i < len(cp_lngs):
                db.session.add(EventCheckpoint(
                    event_id=event.id,
                    name=name.strip(),
                    lat=float(cp_lats[i]) if cp_lats[i] else 0,
                    lng=float(cp_lngs[i]) if cp_lngs[i] else 0,
                    sort_order=i,
                ))

        db.session.commit()
        flash("Event berhasil dibuat! Menunggu approval admin.", "success")
        return redirect(url_for("auth.profile", tab="events"))

    from app.models.setting import SiteSetting
    event_publish_credit = SiteSetting.get_int("event_publish_credit", 40)
    return render_template("event/create.html", pace_options=PACE_OPTIONS,
                         community_choices=community_choices,
                         event_publish_credit=event_publish_credit)


@event_bp.route("/<event_id>/cancel-registration", methods=["POST"])
@login_required
def cancel_registration(event_id):
    """Cancel RSVP."""
    participant = EventParticipant.query.filter_by(
        event_id=event_id, user_id=current_user.id
    ).first_or_404()

    event = Event.query.get(event_id)
    db.session.delete(participant)

    if event.status == "full" and not event.is_full:
        event.status = "open"

    db.session.commit()
    flash("Pendaftaran dibatalkan.", "info")
    return redirect(url_for("event.detail_event", event_id=event_id))


@event_bp.route("/<event_id>/checkin", methods=["POST"])
@login_required
def checkin(event_id):
    """Check-in at checkpoint with GPS verification."""
    event = Event.query.get_or_404(event_id)
    checkpoint_id = request.form.get("checkpoint_id")
    gps_lat = request.form.get("gps_lat")
    gps_lng = request.form.get("gps_lng")

    if not checkpoint_id or not gps_lat or not gps_lng:
        return jsonify({"error": "GPS dan checkpoint diperlukan"}), 400

    checkpoint = EventCheckpoint.query.get_or_404(checkpoint_id)
    event_coord_lat, event_coord_lng = (None, None)
    if event.finish_coordinate:
        parts = event.finish_coordinate.split(",")
        if len(parts) == 2:
            event_coord_lat, event_coord_lng = float(parts[0]), float(parts[1])

    user_lat, user_lng = float(gps_lat), float(gps_lng)
    cp_lat, cp_lng = float(checkpoint.lat), float(checkpoint.lng)

    # Simple distance check (Haversine approximation)
    d_lat = math.radians(cp_lat - user_lat)
    d_lng = math.radians(cp_lng - user_lng)
    a = math.sin(d_lat / 2) ** 2 + math.cos(math.radians(user_lat)) * math.cos(math.radians(cp_lat)) * math.sin(d_lng / 2) ** 2
    distance_m = 6371000 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    verified = distance_m <= CHECKPOINT_RADIUS_METERS

    # Also check against finish coordinate if set
    if not verified and event_coord_lat and event_coord_lng:
        d_lat2 = math.radians(event_coord_lat - user_lat)
        d_lng2 = math.radians(event_coord_lng - user_lng)
        a2 = math.sin(d_lat2 / 2) ** 2 + math.cos(math.radians(user_lat)) * math.cos(math.radians(event_coord_lat)) * math.sin(d_lng2 / 2) ** 2
        distance_finish = 6371000 * 2 * math.atan2(math.sqrt(a2), math.sqrt(1 - a2))
        verified = distance_finish <= CHECKPOINT_RADIUS_METERS

    checkin = EventCheckin(
        user_id=current_user.id,
        checkpoint_id=checkpoint_id,
        gps_lat=user_lat,
        gps_lng=user_lng,
        verified=verified,
    )
    db.session.add(checkin)
    db.session.commit()

    if verified:
        return jsonify({
            "success": True,
            "verified": True,
            "message": f"{current_user.display_name} sampai di {checkpoint.name} — {datetime.now(timezone.utc).strftime('%d %b %Y, %H:%M')}",
        })
    else:
        return jsonify({
            "success": True,
            "verified": False,
            "message": f"Jarak: {distance_m:.0f}m — terlalu jauh dari checkpoint (maks {CHECKPOINT_RADIUS_METERS}m). Mendekatlah ke checkpoint.",
        })


@event_bp.route("/<event_id>/upload-photo", methods=["POST"])
@login_required
def upload_event_photo(event_id):
    """Upload photo to event gallery."""
    event = Event.query.get_or_404(event_id)

    if not event.is_participant(current_user.id):
        flash("Hanya peserta event yang bisa upload foto.", "warning")
        return redirect(url_for("event.detail_event", event_id=event_id))

    if len(event.photos) >= 15:
        flash("Galeri sudah penuh (maks 15 foto).", "warning")
        return redirect(url_for("event.detail_event", event_id=event_id))

    photo = request.files.get("photo")
    if photo and photo.filename:
        url = upload_to_r2(photo, get_allowed_folder("event"))
        db.session.add(EventPhoto(event_id=event_id, user_id=current_user.id, photo_url=url))
        db.session.commit()
        flash("Foto berhasil diupload!", "success")

    return redirect(url_for("event.detail_event", event_id=event_id))


@event_bp.route("/<event_id>/rate", methods=["POST"])
@login_required
def rate_event(event_id):
    """Rate event route."""
    event = Event.query.get_or_404(event_id)

    if not event.is_participant(current_user.id):
        flash("Hanya peserta event yang bisa memberikan rating.", "warning")
        return redirect(url_for("event.detail_event", event_id=event_id))

    rating = EventRating(
        user_id=current_user.id,
        event_id=event_id,
        safety=int(request.form.get("safety", 0) or 0),
        scenery=int(request.form.get("scenery", 0) or 0),
        traffic=int(request.form.get("traffic", 0) or 0),
        comment=request.form.get("comment", "").strip(),
    )
    db.session.add(rating)
    db.session.commit()
    flash("Rating berhasil dikirim!", "success")
    return redirect(url_for("event.detail_event", event_id=event_id))


@event_bp.route("/<event_id>/sos", methods=["POST"])
@login_required
def sos_alert(event_id):
    """Trigger SOS alert."""
    event = Event.query.get_or_404(event_id)
    data = request.get_json() or {}
    lat, lng = data.get("lat"), data.get("lng")

    if not lat or not lng:
        return jsonify({"error": "Lokasi GPS diperlukan"}), 400

    from app.services.notifications import notify_sos
    notify_sos(event, current_user, lat, lng)

    return jsonify({
        "success": True,
        "message": "Lokasi Anda sudah dikirim ke kontak darurat dan peserta event.",
        "maps_link": f"https://maps.google.com/?q={lat},{lng}",
    })


# ── API Routes ──

@event_bp.route("/api/events")
def api_list_events():
    page = request.args.get("page", 1, type=int)
    per_page = current_app.config["ITEMS_PER_PAGE"]
    event_type = request.args.get("type")

    query = Event.query.filter(Event.status.in_(["open", "full"]))
    if event_type:
        query = query.filter_by(event_type=event_type)

    pagination = query.order_by(Event.start_date.asc()).paginate(page=page, per_page=per_page, error_out=False)
    return jsonify({
        "events": [e.to_dict() for e in pagination.items],
        "page": page,
        "pages": pagination.pages,
        "total": pagination.total,
    })


@event_bp.route("/api/events/my")
@login_required
def api_my_events():
    created = current_user.events_created.order_by(db.desc("created_at")).all()
    participating = EventParticipant.query.filter_by(user_id=current_user.id).all()
    return jsonify({
        "created": [e.to_dict() for e in created],
        "participating": [p.event.to_dict() for p in participating if p.event],
    })


@event_bp.route("/api/events/created")
@login_required
def api_created_events():
    events = current_user.events_created.order_by(db.desc("created_at")).all()
    return jsonify({"events": [e.to_dict() for e in events]})


@event_bp.route("/api/events/participating")
@login_required
def api_participating_events():
    participating = EventParticipant.query.filter_by(user_id=current_user.id).all()
    return jsonify({
        "events": [{
            **p.event.to_dict(),
            "registered_at": p.registered_at.isoformat() if p.registered_at else None,
        } for p in participating if p.event]
    })


@event_bp.route("/api/events/search")
def api_search_events():
    q = request.args.get("q", "").strip()
    location = request.args.get("locations", "").strip()
    page = request.args.get("page", 1, type=int)
    selected_locations = [l.strip() for l in location.split(",") if l.strip()] if location else []

    query = Event.query.filter(
        Event.status.in_(["open", "full"]),
        Event.approval_status == "approved",
        Event.event_type.notin_(["private", "community"])
    )
    if q:
        query = query.filter(Event.title.ilike(f"%{q}%"))
    if selected_locations:
        query = query.filter(Event.city.in_(selected_locations))

    events = query.order_by(Event.start_date.asc()).paginate(
        page=page, per_page=20, error_out=False
    )
    return jsonify({
        "events": [e.to_dict() for e in events.items],
        "page": page, "pages": events.pages, "total": events.total,
    })


@event_bp.route("/api/events/<event_id>")
def api_detail_event(event_id):
    event = Event.query.get_or_404(event_id)
    data = event.to_dict()
    data["checkpoints"] = [{
        "id": c.id, "name": c.name,
        "lat": float(c.lat), "lng": float(c.lng),
        "sort_order": c.sort_order,
    } for c in event.checkpoints]
    return jsonify({"event": data})


@event_bp.route("/api/events", methods=["POST"])
@login_required
def api_create_event():
    data = request.get_json() or {}
    title = data.get("title", "").strip()
    if not title:
        return jsonify({"error": "Judul wajib diisi"}), 400

    event = Event(
        id=str(uuid.uuid4()),
        creator_id=current_user.id,
        title=title,
        description=data.get("description", ""),
        event_type=data.get("event_type", "internal"),
        pace=data.get("pace", "moderate"),
        route_name=data.get("route_name"),
        distance_km=data.get("distance_km"),
        start_date=datetime.fromisoformat(data["start_date"]) if data.get("start_date") else datetime.now(timezone.utc),
        start_location=data.get("start_location"),
        finish_coordinate=data.get("finish_coordinate"),
        max_participants=data.get("max_participants"),
        ticket_price=data.get("ticket_price", 0),
    )
    db.session.add(event)
    db.session.flush()

    for cp in data.get("checkpoints", []):
        db.session.add(EventCheckpoint(
            event_id=event.id, name=cp["name"],
            lat=cp["lat"], lng=cp["lng"],
            sort_order=cp.get("sort_order", 0),
        ))

    db.session.commit()
    return jsonify({"success": True, "event": event.to_dict()}), 201


@event_bp.route("/api/events/<event_id>/register", methods=["POST"])
@login_required
def api_register_event(event_id):
    event = Event.query.get_or_404(event_id)

    # Community membership check for private events
    if event.event_type in ("community", "private") and event.community_id:
        is_member = CommunityMember.query.filter_by(
            community_id=event.community_id, user_id=current_user.id, status="approved"
        ).first()
        if not is_member:
            return jsonify({"error": "Event ini hanya untuk anggota komunitas terkait"}), 403

    if event.status not in ("open", "full"):
        return jsonify({"error": "Event tidak tersedia untuk pendaftaran"}), 400

    existing = event.get_participation(current_user.id)
    if existing:
        if existing.status == "approved":
            return jsonify({"error": "Sudah terdaftar"}), 400
        elif existing.status == "pending":
            return jsonify({"error": "Pendaftaran Anda sedang menunggu persetujuan pembuat event"}), 400
        else:
            return jsonify({"error": "Pendaftaran Anda ditolak. Hubungi pembuat event."}), 400

    if event.is_full:
        return jsonify({"error": "Event penuh"}), 400

    # Set as pending — needs creator approval
    participant = EventParticipant(event_id=event_id, user_id=current_user.id, status="pending")
    db.session.add(participant)
    db.session.commit()
    return jsonify({"success": True, "message": "Pendaftaran dikirim! Menunggu persetujuan pembuat event."})


@event_bp.route("/api/events/<event_id>/cancel", methods=["POST"])
@login_required
def api_cancel_registration(event_id):
    participant = EventParticipant.query.filter_by(event_id=event_id, user_id=current_user.id).first_or_404()
    event = Event.query.get(event_id)
    db.session.delete(participant)
    if event.status == "full" and not event.is_full:
        event.status = "open"
    db.session.commit()
    return jsonify({"success": True})


@event_bp.route("/api/events/<event_id>/checkin", methods=["POST"])
@login_required
def api_checkin(event_id):
    """API checkin — see HTML route for full logic."""
    return checkin(event_id)


@event_bp.route("/api/events/<event_id>/rate", methods=["POST"])
@login_required
def api_rate_event(event_id):
    Event.query.get_or_404(event_id)
    data = request.get_json() or {}
    rating = EventRating(
        user_id=current_user.id, event_id=event_id,
        safety=data.get("safety"), scenery=data.get("scenery"),
        traffic=data.get("traffic"), comment=data.get("comment"),
    )
    db.session.add(rating)
    db.session.commit()
    return jsonify({"success": True})


@event_bp.route("/api/events/<event_id>/sos", methods=["POST"])
@login_required
def api_sos(event_id):
    return sos_alert(event_id)


# ── Creator management routes ──

@event_bp.route("/<event_id>/participants")
@login_required
def event_participants(event_id):
    """List participants — creator only. Show pending for approval."""
    event = Event.query.get_or_404(event_id)
    if not event.is_admin_of(current_user.id):
        flash("Hanya pembuat event yang bisa melihat daftar peserta.", "danger")
        return redirect(url_for("event.detail_event", event_id=event_id))

    participants = EventParticipant.query.filter_by(event_id=event_id).order_by(
        db.case((EventParticipant.status == "pending", 0), (EventParticipant.status == "approved", 1), else_=2),
        EventParticipant.registered_at.asc()
    ).all()
    return render_template("event/participants.html", event=event, participants=participants)


@event_bp.route("/<event_id>/participants/<user_id>/approve", methods=["POST"])
@login_required
def approve_participant(event_id, user_id):
    """Approve pending participant — creator only."""
    event = Event.query.get_or_404(event_id)
    if not event.is_admin_of(current_user.id):
        flash("Akses ditolak.", "danger")
        return redirect(url_for("event.detail_event", event_id=event_id))

    participant = EventParticipant.query.filter_by(event_id=event_id, user_id=user_id, status="pending").first()
    if not participant:
        flash("Pendaftaran tidak ditemukan atau sudah diproses.", "warning")
        return redirect(url_for("event.event_participants", event_id=event_id))

    if event.is_full:
        flash("Event sudah penuh. Tingkatkan kuota atau tolak peserta lain.", "warning")
        return redirect(url_for("event.event_participants", event_id=event_id))

    participant.status = "approved"
    participant.reviewed_at = datetime.now(timezone.utc)
    if event.is_full:
        event.status = "full"
    db.session.commit()
    flash("Peserta disetujui!", "success")
    return redirect(url_for("event.event_participants", event_id=event_id))


@event_bp.route("/<event_id>/participants/<user_id>/reject", methods=["POST"])
@login_required
def reject_participant(event_id, user_id):
    """Reject pending participant — creator only."""
    event = Event.query.get_or_404(event_id)
    if not event.is_admin_of(current_user.id):
        flash("Akses ditolak.", "danger")
        return redirect(url_for("event.detail_event", event_id=event_id))

    participant = EventParticipant.query.filter_by(event_id=event_id, user_id=user_id, status="pending").first()
    if not participant:
        flash("Pendaftaran tidak ditemukan atau sudah diproses.", "warning")
        return redirect(url_for("event.event_participants", event_id=event_id))

    participant.status = "rejected"
    participant.reviewed_at = datetime.now(timezone.utc)
    db.session.commit()
    flash("Peserta ditolak.", "info")
    return redirect(url_for("event.event_participants", event_id=event_id))


@event_bp.route("/<event_id>/participants/<user_id>", methods=["DELETE"])
@login_required
def remove_participant(event_id, user_id):
    """Remove participant — creator only."""
    event = Event.query.get_or_404(event_id)
    if event.creator_id != current_user.id:
        return jsonify({"error": "Hanya pembuat event yang bisa menghapus peserta"}), 403

    participant = EventParticipant.query.filter_by(event_id=event_id, user_id=user_id).first_or_404()

    # If pending, just delete
    if participant.status == "pending":
        db.session.delete(participant)
    else:
        db.session.delete(participant)
        if event.status == "full" and not event.is_full:
            event.status = "open"

    db.session.commit()
    return jsonify({"success": True, "message": "Peserta dihapus."})


@event_bp.route("/<event_id>/edit", methods=["GET", "POST"])
@login_required
def edit_event(event_id):
    """Edit event — creator only."""
    event = Event.query.get_or_404(event_id)
    if event.creator_id != current_user.id:
        flash("Hanya pembuat event yang bisa mengedit event ini.", "danger")
        return redirect(url_for("event.detail_event", event_id=event_id))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        event_type = request.form.get("event_type", "public")
        community_id = None  # private events don't use community association
        pace = request.form.get("pace", "moderate")
        route_name = request.form.get("route_name", "").strip()
        distance_km = request.form.get("distance_km", "").strip()
        start_date = request.form.get("start_date", "")
        start_time = request.form.get("start_time", "06:00")
        end_date = request.form.get("end_date", "").strip()
        start_location = request.form.get("start_location", "").strip()
        finish_location = request.form.get("finish_location", "").strip()
        gmaps_start = request.form.get("gmaps_start", "").strip()
        gmaps_end = request.form.get("gmaps_end", "").strip()
        finish_coordinate = request.form.get("finish_coordinate", "").strip()
        max_participants = request.form.get("max_participants", "").strip()
        ticket_price = request.form.get("ticket_price", "0").strip()
        city = request.form.get("city", "").strip()
        # Normalize city casing
        if city:
            city = city.title()

        if not title or not start_date:
            flash("Judul dan tanggal mulai wajib diisi.", "danger")
            return render_template("event/edit.html", event=event)
        if not city:
            flash("Kota wajib diisi.", "danger")
            return render_template("event/edit.html", event=event)

        event.title = title
        event.description = description
        event.event_type = event_type
        event.community_id = community_id
        event.pace = pace
        event.route_name = route_name
        event.distance_km = float(distance_km) if distance_km else None
        event.start_date = datetime.strptime(f"{start_date} {start_time}", "%Y-%m-%d %H:%M") if start_date else None
        event.end_date = datetime.strptime(f"{end_date} {start_time}", "%Y-%m-%d %H:%M") if end_date else None
        event.start_location = start_location
        event.finish_location = finish_location
        event.gmaps_start = gmaps_start or None
        event.gmaps_end = gmaps_end or None
        event.finish_coordinate = finish_coordinate
        event.city = city
        event.max_participants = int(max_participants) if max_participants else None
        event.ticket_price = int(ticket_price) if ticket_price else 0

        # Upload new poster
        poster = request.files.get("poster")
        if poster and poster.filename:
            event.poster_url = upload_to_r2(poster, get_allowed_folder("event"))

        # Upload new GPX
        gpx = request.files.get("gpx_file")
        if gpx and gpx.filename:
            event.route_gpx = upload_to_r2(gpx, get_allowed_folder("event"))

        # Upload additional photos (max 3)
        photos = request.files.getlist("photos")
        photos = [p for p in photos if p and p.filename]
        for i, photo in enumerate(photos[:3 - len(list(event.photos))]):
            url = upload_to_r2(photo, get_allowed_folder("event"))
            db.session.add(EventPhoto(event_id=event.id, user_id=current_user.id, photo_url=url))

        db.session.commit()
        flash("Event berhasil diperbarui.", "success")
        return redirect(url_for("event.detail_event", event_id=event_id))

    # GET — show edit form
    user_communities = CommunityMember.query.filter_by(
        user_id=current_user.id, status="approved"
    ).filter(CommunityMember.role.in_(["creator", "admin"])).all()
    community_choices = [(m.community_id, m.community.name) for m in user_communities if m.community]
    return render_template("event/edit.html", event=event, community_choices=community_choices)


@event_bp.route("/<event_id>/status", methods=["PUT"])
@login_required
def update_event_status(event_id):
    """Update event status — creator only."""
    event = Event.query.get_or_404(event_id)
    if event.creator_id != current_user.id:
        return jsonify({"error": "Hanya pembuat event yang bisa mengubah status"}), 403

    data = request.get_json() or {}
    new_status = data.get("status")
    valid_statuses = ["draft", "open", "full", "ongoing", "completed", "cancelled"]
    if new_status not in valid_statuses:
        return jsonify({"error": f"Status tidak valid. Pilihan: {', '.join(valid_statuses)}"}), 400

    if new_status == "open" and event.approval_status != "approved":
        return jsonify({"error": "Event belum diapprove admin"}), 400

    event.status = new_status
    db.session.commit()
    return jsonify({"success": True, "status": event.status})


# ── Join with community check ──

@event_bp.route("/<event_id>/register", methods=["POST"])
@login_required
def register_event(event_id):
    """RSVP to event — with community membership check & creator approval."""
    event = Event.query.get_or_404(event_id)

    if event.event_type in ("community", "private") and event.community_id:
        is_member = CommunityMember.query.filter_by(
            community_id=event.community_id, user_id=current_user.id, status="approved"
        ).first()
        if not is_member:
            flash("Event ini hanya untuk anggota komunitas terkait.", "warning")
            return redirect(url_for("event.detail_event", event_id=event_id))

    if event.status not in ("open", "full"):
        flash("Event tidak tersedia untuk pendaftaran.", "warning")
        return redirect(url_for("event.detail_event", event_id=event_id))

    existing = event.get_participation(current_user.id)
    if existing:
        if existing.status == "approved":
            flash("Anda sudah terdaftar.", "info")
        elif existing.status == "pending":
            flash("Pendaftaran Anda sedang menunggu persetujuan.", "warning")
        else:
            flash("Pendaftaran Anda ditolak. Hubungi pembuat event.", "warning")
        return redirect(url_for("event.detail_event", event_id=event_id))

    if event.is_full:
        flash("Event sudah penuh.", "warning")
        return redirect(url_for("event.detail_event", event_id=event_id))

    # Set as pending — needs creator approval
    db.session.add(EventParticipant(event_id=event_id, user_id=current_user.id, status="pending"))
    db.session.commit()
    flash("Pendaftaran terkirim! Menunggu persetujuan pembuat event.", "success")
    return redirect(url_for("event.detail_event", event_id=event_id))
