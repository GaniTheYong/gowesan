"""Community routes — Gowesan v2."""
import uuid

from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from flask_login import login_required, current_user

from app.extensions import db
from app.models.community import Community, CommunityPhoto, CommunityMember, COMMUNITY_DEFAULT_RULES, generate_slug
from app.models.user import User
from app.services.r2 import upload_to_r2, get_allowed_folder

community_bp = Blueprint("community", __name__)


# ── Browse ──

@community_bp.route("")
def list_communities():
    page = request.args.get("page", 1, type=int)
    per_page = current_app.config["ITEMS_PER_PAGE"]
    query = Community.query.filter_by(is_public=True).order_by(db.desc("created_at"))
    communities = query.paginate(page=page, per_page=per_page, error_out=False)
    return render_template("community/browse.html", communities=communities)


@community_bp.route("/<community_id>")
def detail_community(community_id):
    community = Community.query.get_or_404(community_id)
    if not community.is_public:
        if not current_user.is_authenticated:
            flash("Komunitas ini bersifat tertutup.", "warning")
            return redirect(url_for("community.list_communities"))
        if not community.is_member(current_user.id) and not community.is_admin_of(current_user.id):
            flash("Komunitas ini bersifat tertutup.", "warning")
            return redirect(url_for("community.list_communities"))

    # Pre-fetch to avoid bool() on dynamic query in template (breaks in SQLAlchemy 2.0)
    members = community.members.filter_by(status="approved").all()
    is_member = current_user.is_authenticated and any(m.user_id == current_user.id for m in members)
    is_admin = current_user.is_authenticated and any(m.user_id == current_user.id and m.role in ("creator", "admin") for m in members)

    return render_template("community/detail.html",
                         community=community,
                         members=members,
                         member_count=len(members),
                         is_member=is_member,
                         is_admin=is_admin)


# ── Create ──

@community_bp.route("/create", methods=["GET", "POST"])
@login_required
def create_community():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            flash("Nama komunitas wajib diisi.", "danger")
            return redirect(url_for("auth.profile", tab="communities"))

        slug = generate_slug(name)
        existing = Community.query.filter_by(slug=slug).first()
        if existing:
            slug = f"{slug}-{uuid.uuid4().hex[:6]}"

        rules = request.form.get("rules", "").strip() or COMMUNITY_DEFAULT_RULES

        # Parse bike_types from checkboxes
        bike_types = request.form.getlist("bike_types")

        # Parse social media
        social_media = {}
        for key in ["instagram", "whatsapp_group", "strava_club"]:
            val = request.form.get(f"social_{key}", "").strip()
            if val:
                social_media[key] = val

        community = Community(
            id=str(uuid.uuid4()),
            creator_id=current_user.id,
            name=name,
            slug=slug,
            description=request.form.get("description", "").strip(),
            city=request.form.get("city", "").strip() or current_user.city,
            bike_types=bike_types if bike_types else None,
            social_media=social_media if social_media else None,
            schedule=request.form.get("schedule", "").strip() or None,
            estimated_members=int(request.form["estimated_members"]) if request.form.get("estimated_members") else None,
            contact_person_name=request.form.get("contact_person_name", "").strip() or None,
            contact_person_phone=request.form.get("contact_person_phone", "").strip() or None,
            rules=rules,
            is_public=request.form.get("is_public") == "1",
        )
        db.session.add(community)
        db.session.flush()

        # Creator joins as "creator"
        reason = request.form.get("reason", "").strip() or "Pembuat komunitas"
        db.session.add(CommunityMember(
            community_id=community.id, user_id=current_user.id,
            role="creator", reason=reason, status="approved"
        ))

        # Upload logo
        logo = request.files.get("logo")
        if logo and logo.filename:
            community.logo_url = upload_to_r2(logo, get_allowed_folder("community"))
            db.session.flush()

        # Upload photos (max 5)
        photos = request.files.getlist("photos")
        photos = [p for p in photos if p and p.filename]
        for i, photo in enumerate(photos[:5]):
            url = upload_to_r2(photo, get_allowed_folder("community"))
            db.session.add(CommunityPhoto(community_id=community.id, photo_url=url, sort_order=i))

        db.session.commit()

        # Award credits for creating community
        from app.models.setting import SiteSetting
        from app.models.credit import CreditTransaction
        credit_amount = SiteSetting.get_int("community_publish_credit", 40)
        if credit_amount > 0:
            current_user.credits = (current_user.credits or 0) + credit_amount
            db.session.add(CreditTransaction(
                user_id=current_user.id,
                type="purchase",
                amount=credit_amount,
                description=f"Credit Komunitas dibuat: {community.name}"
            ))
            db.session.commit()

        flash(f"Komunitas '{name}' berhasil dibuat! 🎉 +{credit_amount} credit", "success")
        return redirect(url_for("auth.profile", tab="communities"))

    # GET — pre-populate defaults
    defaults = {
        "contact_person_name": current_user.display_name,
        "contact_person_phone": current_user.phone or "",
        "city": current_user.city or "",
    }
    from app.models.setting import SiteSetting
    community_publish_credit = SiteSetting.get_int("community_publish_credit", 40)
    return render_template("community/create.html",
                         default_rules=COMMUNITY_DEFAULT_RULES,
                         defaults=defaults,
                         community_publish_credit=community_publish_credit,
                         bike_types_list=["Road Bike","MTB","Touring/Gravel","Sepeda Lipat","Ebike","Fixie"])


# ── Join — Search Page ──

@community_bp.route("/join")
@login_required
def join_page():
    return render_template("community/join.html")


# ── Join — Submit Request ──

@community_bp.route("/<community_id>/join", methods=["POST"])
@login_required
def join_community(community_id):
    community = Community.query.get_or_404(community_id)

    if CommunityMember.query.filter_by(community_id=community_id, user_id=current_user.id).first():
        flash("Anda sudah bergabung atau sedang menunggu approval.", "info")
        return redirect(url_for("auth.profile", tab="communities"))

    reason = request.form.get("reason", "").strip()
    if not reason:
        flash("Alasan bergabung wajib diisi.", "danger")
        return redirect(url_for("auth.profile", tab="communities"))

    if not request.form.get("agree_rules"):
        flash("Anda harus menyetujui aturan komunitas.", "danger")
        return redirect(url_for("auth.profile", tab="communities"))

    db.session.add(CommunityMember(
        community_id=community_id, user_id=current_user.id,
        role="member", reason=reason, status="pending"
    ))
    db.session.commit()
    flash("Permintaan bergabung dikirim. Menunggu approval admin.", "success")
    return redirect(url_for("auth.profile", tab="communities"))


# ── Leave Community ──

@community_bp.route("/<community_id>/leave", methods=["POST"])
@login_required
def leave_community(community_id):
    member = CommunityMember.query.filter_by(community_id=community_id, user_id=current_user.id).first_or_404()
    if member.role in ("creator",):
        flash("Pendiri komunitas tidak bisa keluar.", "warning")
        return redirect(url_for("auth.profile", tab="communities"))
    db.session.delete(member)
    db.session.commit()
    flash("Anda keluar dari komunitas.", "info")
    return redirect(url_for("auth.profile", tab="communities"))


# ── Admin: Approve / Reject ──

@community_bp.route("/<community_id>/approve/<user_id>", methods=["POST"])
@login_required
def approve_member(community_id, user_id):
    community = Community.query.get_or_404(community_id)
    if not community.is_admin_of(current_user.id):
        flash("Hanya admin yang bisa menyetujui.", "danger")
        return redirect(url_for("auth.profile", tab="communities"))

    member = CommunityMember.query.filter_by(community_id=community_id, user_id=user_id, status="pending").first_or_404()
    member.status = "approved"
    db.session.commit()
    flash("Anggota disetujui.", "success")
    return redirect(url_for("auth.profile", tab="communities"))


@community_bp.route("/<community_id>/reject/<user_id>", methods=["POST"])
@login_required
def reject_member(community_id, user_id):
    community = Community.query.get_or_404(community_id)
    if not community.is_admin_of(current_user.id):
        flash("Hanya admin yang bisa menolak.", "danger")
        return redirect(url_for("auth.profile", tab="communities"))

    member = CommunityMember.query.filter_by(community_id=community_id, user_id=user_id, status="pending").first_or_404()
    member.status = "rejected"
    db.session.commit()
    flash("Anggota ditolak.", "info")
    return redirect(url_for("auth.profile", tab="communities"))


@community_bp.route("/<community_id>/set-admin/<user_id>", methods=["POST"])
@login_required
def set_admin(community_id, user_id):
    community = Community.query.get_or_404(community_id)
    if not community.is_creator(current_user.id):
        flash("Hanya pendiri yang bisa menunjuk admin.", "danger")
        return redirect(url_for("auth.profile", tab="communities"))

    if community.admin_count >= 3:  # creator + max 2 admin = max 3
        flash("Maksimal 2 admin tambahan sudah tercapai.", "warning")
        return redirect(url_for("auth.profile", tab="communities"))

    member = CommunityMember.query.filter_by(community_id=community_id, user_id=user_id, status="approved").first_or_404()
    member.role = "admin"
    db.session.commit()
    flash("Admin baru ditunjuk.", "success")
    return redirect(url_for("auth.profile", tab="communities"))


# ── API ──

@community_bp.route("/api/communities")
def api_list_communities():
    page = request.args.get("page", 1, type=int)
    per_page = current_app.config["ITEMS_PER_PAGE"]
    communities = Community.query.filter_by(is_public=True).order_by(db.desc("created_at")).paginate(
        page=page, per_page=per_page, error_out=False
    )
    return jsonify({
        "communities": [c.to_dict() for c in communities.items],
        "page": page, "pages": communities.pages, "total": communities.total,
    })


@community_bp.route("/api/communities/search")
def api_search_communities():
    q = request.args.get("q", "").strip()
    city = request.args.get("city", "").strip()
    page = request.args.get("page", 1, type=int)

    query = Community.query.filter_by(is_public=True)
    if q:
        query = query.filter(Community.name.ilike(f"%{q}%"))
    if city:
        query = query.filter(Community.city == city)

    communities = query.order_by(db.desc("approved_member_count"), db.desc("created_at")).paginate(
        page=page, per_page=20, error_out=False
    )
    return jsonify({
        "communities": [c.to_dict() for c in communities.items],
        "page": page, "pages": communities.pages, "total": communities.total,
    })


@community_bp.route("/api/communities/cities")
def api_community_cities():
    """Return list of unique cities with public communities."""
    cities = db.session.query(Community.city).filter(
        Community.is_public == True, Community.city.isnot(None), Community.city != ''
    ).distinct().order_by(Community.city).all()
    return jsonify({"cities": [c[0] for c in cities]})


@community_bp.route("/api/communities/<community_id>")
def api_detail_community(community_id):
    community = Community.query.get_or_404(community_id)
    data = community.to_dict()
    data["members"] = [{
        "user_id": m.user_id, "role": m.role, "status": m.status,
        "display_name": m.user.display_name,
        "avatar_url": m.user.avatar_url,
        "reason": m.reason,
        "joined_at": m.joined_at.isoformat() if m.joined_at else None
    } for m in community.members if m.status == "approved"]
    return jsonify({"community": data})


@community_bp.route("/api/communities", methods=["POST"])
@login_required
def api_create_community():
    data = request.get_json() or {}
    name = data.get("name", "").strip()
    if not name:
        return jsonify({"error": "Nama wajib diisi"}), 400

    slug = generate_slug(name)
    if Community.query.filter_by(slug=slug).first():
        slug = f"{slug}-{uuid.uuid4().hex[:6]}"

    community = Community(
        id=str(uuid.uuid4()),
        creator_id=current_user.id,
        name=name,
        slug=slug,
        description=data.get("description", ""),
        city=data.get("city", current_user.city),
        bike_types=data.get("bike_types"),
        social_media=data.get("social_media"),
        schedule=data.get("schedule"),
        contact_person_name=data.get("contact_person_name", current_user.display_name),
        contact_person_phone=data.get("contact_person_phone", current_user.phone),
        rules=data.get("rules", COMMUNITY_DEFAULT_RULES),
        is_public=data.get("is_public", True),
    )
    db.session.add(community)
    db.session.flush()
    db.session.add(CommunityMember(
        community_id=community.id, user_id=current_user.id,
        role="creator", status="approved"
    ))
    db.session.commit()
    return jsonify({"success": True, "community": community.to_dict()}), 201


@community_bp.route("/api/communities/<community_id>/join", methods=["POST"])
@login_required
def api_join_community(community_id):
    community = Community.query.get_or_404(community_id)
    data = request.get_json() or {}

    if CommunityMember.query.filter_by(community_id=community_id, user_id=current_user.id).first():
        return jsonify({"error": "Sudah bergabung atau menunggu approval"}), 400

    reason = data.get("reason", "").strip()
    if not reason:
        return jsonify({"error": "Alasan bergabung wajib diisi"}), 400

    db.session.add(CommunityMember(
        community_id=community_id, user_id=current_user.id,
        role="member", reason=reason, status="pending"
    ))
    db.session.commit()
    return jsonify({"success": True})


@community_bp.route("/api/communities/my")
@login_required
def api_my_communities():
    memberships = CommunityMember.query.filter_by(user_id=current_user.id, status="approved").all()
    result = []
    for m in memberships:
        c = m.community
        result.append({
            **c.to_dict(),
            "my_role": m.role,
            "my_status": m.status,
        })
    return jsonify({"communities": result})
