"""Authentication routes — register, login, profile, member dashboard."""
import re
import uuid
import secrets
from datetime import datetime, timezone

from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app, session
from flask_login import login_user, logout_user, login_required, current_user
from authlib.integrations.flask_client import OAuth

from google.oauth2 import id_token
from google.auth.transport import requests as google_requests

from app.extensions import db
from app.models.user import User, generate_referral_code
from app.models.article import Article
from app.models.community import Community
from app.models.credit import CreditPackage, CreditTransaction
from app.models.setting import SiteSetting

auth_bp = Blueprint("auth", __name__)

def get_google_oauth():
    """Get or create Google OAuth client."""
    oauth = OAuth(current_app)
    return oauth.register(
        "google",
        client_id=current_app.config["GOOGLE_CLIENT_ID"],
        client_secret=current_app.config["GOOGLE_CLIENT_SECRET"],
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )


def auto_generate_username(display_name):
    """Generate username from display name."""
    base = re.sub(r"[^a-zA-Z0-9]", "", display_name.lower())[:30] or "user"
    username = base
    counter = 1
    while User.query.filter_by(username=username).first():
        username = f"{base}{counter}"
        counter += 1
    return username


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("auth.dashboard"))

    if request.method == "POST":
        display_name = request.form.get("display_name", "").strip()
        password1 = request.form.get("password1", "")
        password2 = request.form.get("password2", "")

        errors = []
        if not display_name or len(display_name) < 2:
            errors.append("Nama minimal 2 karakter.")
        if not password1 or len(password1) < 6:
            errors.append("Password minimal 6 karakter.")
        if password1 != password2:
            errors.append("Konfirmasi password tidak cocok.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("auth/register.html")

        username = auto_generate_username(display_name)
        user = User(
            id=str(uuid.uuid4()),
            username=username,
            display_name=display_name,
            referral_code=generate_referral_code(),
        )

        # Handle referral
        ref_code = request.form.get("ref") or request.args.get("ref")
        if ref_code:
            referrer = User.query.filter_by(referral_code=ref_code.strip().upper()).first()
            if referrer and referrer.id != user.id:
                user.referred_by = referrer.id

        user.set_password(password1)
        db.session.add(user)
        db.session.commit()

        # Grant new member credit from settings
        new_member_credit = SiteSetting.get_int("new_member_credit", 0)
        if new_member_credit > 0:
            user.credits = new_member_credit
            CreditTransaction(
                user_id=user.id,
                type="purchase",
                amount=new_member_credit,
                description="Kredit selamat datang",
            )
            db.session.add(user)

        # Grant referral bonus to referrer
        if user.referred_by:
            referral_bonus = SiteSetting.get_int("referral_bonus", 0)
            if referral_bonus > 0:
                referrer = User.query.get(user.referred_by)
                if referrer:
                    referrer.credits = (referrer.credits or 0) + referral_bonus
                    CreditTransaction(
                        user_id=referrer.id,
                        type="purchase",
                        amount=referral_bonus,
                        description=f"Bonus referral dari {user.display_name}",
                    )
                    db.session.add(referrer)

        db.session.commit()

        login_user(user, remember=True)
        user.last_login = datetime.now(timezone.utc)
        db.session.commit()

        flash(f"Selamat datang, {display_name}! Profil Anda sudah siap.", "success")
        return redirect(url_for("auth.dashboard"))

    return render_template("auth/register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        if current_user.is_admin:
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("auth.dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = User.query.filter_by(username=username).first()

        if not user or not user.check_password(password):
            flash("Username atau password salah.", "danger")
            return render_template("auth/login.html")

        if user.is_banned:
            flash("Akun Anda telah diblokir. Hubungi admin.", "danger")
            return render_template("auth/login.html")

        login_user(user, remember=request.form.get("remember") == "on")
        user.last_login = datetime.now(timezone.utc)
        db.session.commit()

        next_page = request.args.get("next")
        if next_page and next_page.startswith("/"):
            return redirect(next_page)
        if user.is_admin:
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("auth.dashboard"))

    return render_template("auth/login.html")


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Anda sudah logout.", "info")
    return redirect(url_for("main.index"))


@auth_bp.route("/switch-admin")
def switch_admin():
    """Logout current user and redirect to login page for admin login."""
    logout_user()
    return redirect(url_for("auth.login"))


@auth_bp.route("/google/login")
def google_login():
    """Redirect to Google OAuth."""
    if not current_app.config.get("GOOGLE_CLIENT_ID"):
        flash("Login Google belum dikonfigurasi.", "danger")
        return redirect(url_for("auth.login"))
    # Store referral code in session for later
    ref = request.args.get("ref", "")
    if ref:
        session["referral_ref"] = ref.strip().upper()
    google = get_google_oauth()
    redirect_uri = url_for("auth.google_callback", _external=True)
    return google.authorize_redirect(redirect_uri)


@auth_bp.route("/google/callback")
def google_callback():
    """Handle Google OAuth callback."""
    google = get_google_oauth()
    try:
        token = google.authorize_access_token()
    except Exception as e:
        flash(f"Gagal login Google: {str(e)}", "danger")
        return redirect(url_for("auth.login"))

    userinfo = token.get("userinfo")
    if not userinfo:
        userinfo = google.parse_id_token(token)

    email = userinfo.get("email", "")
    name = userinfo.get("name", email.split("@")[0])
    google_id = userinfo.get("sub", "")

    if not email:
        flash("Gagal mendapatkan email dari Google.", "danger")
        return redirect(url_for("auth.login"))

    # Check if user exists by email or google_id
    user = User.query.filter(
        (User.email == email) | (User.google_id == google_id)
    ).first()

    if not user:
        # Create new user
        username = re.sub(r"[^a-zA-Z0-9]", "", name.lower())[:30] or f"user{secrets.token_hex(4)}"
        base = username
        counter = 1
        while User.query.filter_by(username=username).first():
            username = f"{base}{counter}"
            counter += 1

        user = User(
            username=username,
            display_name=name,
            email=email,
            google_id=google_id,
            referral_code=generate_referral_code(),
        )

        # Handle referral from session
        ref_code = session.pop("referral_ref", None)
        if ref_code:
            referrer = User.query.filter_by(referral_code=ref_code).first()
            if referrer and referrer.id != user.id:
                user.referred_by = referrer.id

        user.set_password(secrets.token_hex(16))  # random password
        db.session.add(user)
        db.session.commit()

        # Grant new member credit
        new_member_credit = SiteSetting.get_int("new_member_credit", 0)
        if new_member_credit > 0:
            user.credits = new_member_credit
            CreditTransaction(
                user_id=user.id,
                type="purchase",
                amount=new_member_credit,
                description="Kredit selamat datang",
            )
            db.session.add(user)

        # Grant referral bonus
        if user.referred_by:
            referral_bonus = SiteSetting.get_int("referral_bonus", 0)
            if referral_bonus > 0:
                referrer = User.query.get(user.referred_by)
                if referrer:
                    referrer.credits = (referrer.credits or 0) + referral_bonus
                    CreditTransaction(
                        user_id=referrer.id,
                        type="purchase",
                        amount=referral_bonus,
                        description=f"Bonus referral dari {user.display_name}",
                    )
                    db.session.add(referrer)

        db.session.commit()

    # Update google_id if not set
    if not user.google_id and google_id:
        user.google_id = google_id
        db.session.commit()

    # If user has no email set but we got one
    if not user.email and email:
        user.email = email
        db.session.commit()

    login_user(user)
    flash(f"Selamat datang, {user.display_name}!", "success")
    return redirect(url_for("auth.dashboard", tab="profile"))


@auth_bp.route("/dashboard")
@login_required
def dashboard():
    """Member dashboard — multi-tab."""
    page = request.args.get("page", 1, type=int)
    # same as profile GET
    listings = current_user.listings.order_by(db.desc("created_at")).all() if hasattr(current_user, "listings") else []
    from datetime import datetime
    now = datetime.utcnow()
    events_created = current_user.events_created.order_by(db.desc("created_at")).all() if hasattr(current_user, "events_created") else []
    events_created = [e for e in events_created if e.start_date >= now or (e.end_date and e.end_date >= now)]
    from app.models.event import EventParticipant as EP
    participated_events = [ep.event for ep in EP.query.filter_by(user_id=current_user.id).all() if ep.event and ep.event.creator_id != current_user.id]
    participated_events = [e for e in participated_events if e.start_date >= now or (e.end_date and e.end_date >= now)]
    events = sorted(list(events_created) + participated_events, key=lambda e: e.created_at, reverse=True)
    articles = current_user.articles.order_by(db.desc("created_at")).all() if hasattr(current_user, "articles") else []
    # User's communities for event creation dropdown
    from app.models.community import CommunityMember as CM
    community_choices = [(m.community_id, m.community.name) for m in CM.query.filter_by(
        user_id=current_user.id, status="approved"
    ).filter(CM.role.in_(["creator", "admin"])).all() if m.community]
    places_q = current_user.places.order_by(db.desc("created_at"))
    places_pag = places_q.paginate(page=page, per_page=6, error_out=False) if hasattr(current_user, "places") else None
    places = places_pag.items if places_pag else []
    communities = [m.community for m in current_user.community_memberships if m.status == "approved"]
    
    # Pending join requests for communities where user is admin
    from app.models.community import CommunityMember
    admin_communities = [m.community_id for m in current_user.community_memberships
                        if m.role in ("creator", "admin") and m.status == "approved"]
    pending_members = CommunityMember.query.filter(
        CommunityMember.community_id.in_(admin_communities),
        CommunityMember.status == "pending"
    ).all() if admin_communities else []
    # Group pending members by community
    pending_by_community = {}
    for pm in pending_members:
        pending_by_community.setdefault(pm.community_id, []).append(pm)

    from app.models.suggestion import Suggestion
    suggestions = Suggestion.query.filter_by(user_id=current_user.id).order_by(db.desc("created_at")).all()

    referral_bonus = SiteSetting.get_int("referral_bonus", 0)

    from app.routes.listing import CATEGORIES, CONDITIONS

    return render_template(
        "profile/dashboard.html",
        user=current_user,
        listings=listings,
        events=events,
        articles=articles,
        places=places,
        places_pag=places_pag,
        communities=communities,
        pending_by_community=pending_by_community,
        community_choices=community_choices,
        suggestions=suggestions,
        referral_bonus=referral_bonus,
        categories=CATEGORIES,
        conditions=CONDITIONS,
    )


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    """Member profile — view & edit, also serves multi-tab dashboard."""
    if request.method == "POST":
        # Validate required fields
        city = request.form.get("city", "").strip()
        if not city:
            flash("Kota wajib diisi.", "danger")
            return redirect(url_for("auth.profile"))

        bike_types = request.form.getlist("bike_type")
        if not bike_types:
            flash("Pilih minimal 1 tipe sepeda.", "danger")
            return redirect(url_for("auth.profile"))

        current_user.display_name = request.form.get("display_name", current_user.display_name)
        current_user.bio = request.form.get("bio", current_user.bio)
        current_user.city = city

        # Bike types — checkboxes, join as comma-separated
        current_user.bike_type = ",".join(bike_types) if bike_types else None

        phone_val = request.form.get("phone", "").strip()
        current_user.phone = phone_val if phone_val else None
        emergency_val = request.form.get("emergency_contact", "").strip()
        current_user.emergency_contact = emergency_val if emergency_val else None

        # Avatar upload
        avatar_file = request.files.get("avatar")
        if avatar_file and avatar_file.filename:
            from app.services.r2 import upload_to_r2
            try:
                avatar_url = upload_to_r2(avatar_file, folder="avatars")
                current_user.avatar_url = avatar_url
            except Exception as e:
                flash(f"Gagal upload foto profil: {e}", "danger")

        # Notification settings
        current_user.notify_event_national = request.form.get("notify_event_national") == "on"
        current_user.notify_event_local = request.form.get("notify_event_local") == "on"
        current_user.notify_product_national = request.form.get("notify_product_national") == "on"
        current_user.notify_product_local = request.form.get("notify_product_local") == "on"
        current_user.notify_keywords = request.form.get("notify_keywords", "")

        # Become contributor
        if request.form.get("become_contributor") == "on" and not current_user.is_contributor:
            current_user.is_contributor = True
            flash("Anda sekarang terdaftar sebagai kontributor! Anda bisa menulis artikel.", "success")

        db.session.commit()
        flash("Profil berhasil diperbarui.", "success")
        return redirect(url_for("auth.profile"))

    # Get user's data for dashboard tabs
    from datetime import datetime
    now = datetime.utcnow()
    page = request.args.get("page", 1, type=int)
    listings = current_user.listings.order_by(db.desc("created_at")).all() if hasattr(current_user, "listings") else []
    events_created = current_user.events_created.order_by(db.desc("created_at")).all() if hasattr(current_user, "events_created") else []
    events_created = [e for e in events_created if e.start_date >= now or (e.end_date and e.end_date >= now)]
    from app.models.event import EventParticipant as EP2
    participated_events = [ep.event for ep in EP2.query.filter_by(user_id=current_user.id).all() if ep.event and ep.event.creator_id != current_user.id]
    participated_events = [e for e in participated_events if e.start_date >= now or (e.end_date and e.end_date >= now)]
    events = sorted(list(events_created) + participated_events, key=lambda e: e.created_at, reverse=True)
    articles = current_user.articles.order_by(db.desc("created_at")).all() if hasattr(current_user, "articles") else []
    # User's communities for event creation dropdown
    from app.models.community import CommunityMember as CMT
    community_choices = [(m.community_id, m.community.name) for m in CMT.query.filter_by(
        user_id=current_user.id, status="approved"
    ).filter(CMT.role.in_(["creator", "admin"])).all() if m.community]
    places_q = current_user.places.order_by(db.desc("created_at"))
    places_pag = places_q.paginate(page=page, per_page=6, error_out=False) if hasattr(current_user, "places") else None
    places = places_pag.items if places_pag else []
    communities = [m.community for m in current_user.community_memberships if m.status == "approved"]

    from app.models.listing import ListingLike
    from app.models.article import ArticleLike
    from app.models.place import PlaceLike

    # Pending join requests for communities where user is admin
    from app.models.community import CommunityMember as CM
    admin_communities = [m.community_id for m in current_user.community_memberships
                        if m.role in ("creator", "admin") and m.status == "approved"]
    pending_members = CM.query.filter(
        CM.community_id.in_(admin_communities),
        CM.status == "pending"
    ).all() if admin_communities else []
    pending_by_community = {}
    for pm in pending_members:
        pending_by_community.setdefault(pm.community_id, []).append(pm)

    return render_template(
        "profile/dashboard.html",
        user=current_user,
        listings=listings,
        events=events,
        articles=articles,
        places=places,
        places_pag=places_pag,
        communities=communities,
        pending_by_community=pending_by_community,
        community_choices=community_choices,
    )


@auth_bp.route("/change-password", methods=["POST"])
@login_required
def change_password():
    old = request.form.get("old_password", "")
    new1 = request.form.get("new_password1", "")
    new2 = request.form.get("new_password2", "")

    if not current_user.check_password(old):
        flash("Password lama salah.", "danger")
    elif len(new1) < 6:
        flash("Password baru minimal 6 karakter.", "danger")
    elif new1 != new2:
        flash("Konfirmasi password baru tidak cocok.", "danger")
    else:
        current_user.set_password(new1)
        db.session.commit()
        flash("Password berhasil diubah.", "success")
    return redirect(url_for("auth.profile"))


@auth_bp.route("/credits")
@login_required
def credits():
    """Buy credits page."""
    from datetime import timedelta
    now = datetime.utcnow()
    now_plus_30 = now + timedelta(days=30)
    packages = CreditPackage.query.filter_by(is_active=True).order_by(CreditPackage.sort_order).all()
    transactions = CreditTransaction.query.filter_by(user_id=current_user.id).order_by(db.desc("created_at")).limit(20).all()
    return render_template("auth/credits.html", packages=packages, transactions=transactions, user=current_user, now=now, now_plus_30=now_plus_30)


@auth_bp.route("/api/check-phone", methods=["POST"])
@login_required
def api_check_phone():
    """Check if phone number is already used by another user."""
    phone = request.get_json().get("phone", "").strip() if request.get_json() else ""
    if not phone:
        return jsonify({"ok": False, "error": "Nomor kosong"}), 400
    existing = User.query.filter(User.phone == phone, User.id != current_user.id).first()
    if existing:
        return jsonify({"ok": False, "error": "Nomor WhatsApp ini sudah digunakan oleh pengguna lain."})
    return jsonify({"ok": True})


# ── API ──

@auth_bp.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json() or {}
    display_name = data.get("display_name", "").strip()
    password1 = data.get("password1", "")
    password2 = data.get("password2", "")

    if not display_name or len(display_name) < 2:
        return jsonify({"error": "Nama minimal 2 karakter"}), 400
    if not password1 or len(password1) < 6:
        return jsonify({"error": "Password minimal 6 karakter"}), 400
    if password1 != password2:
        return jsonify({"error": "Konfirmasi password tidak cocok"}), 400

    username = auto_generate_username(display_name)
    user = User(id=str(uuid.uuid4()), username=username, display_name=display_name)
    user.set_password(password1)
    db.session.add(user)
    db.session.commit()

    login_user(user, remember=True)
    return jsonify({"success": True, "user": user.to_dict()})


@auth_bp.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json() or {}
    user = User.query.filter_by(username=data.get("username", "").strip()).first()
    if not user or not user.check_password(data.get("password", "")):
        return jsonify({"error": "Username atau password salah"}), 401
    login_user(user, remember=data.get("remember", False))
    user.last_login = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify({"success": True, "user": user.to_dict()})


@auth_bp.route("/api/logout", methods=["POST"])
@login_required
def api_logout():
    data = request.get_json() or {}
    logout_user()
    return jsonify({"success": True})


@auth_bp.route("/api/google-login", methods=["POST"])
def api_google_login():
    """Android Google Sign-In: receive ID token, verify, create/login user."""
    data = request.get_json() or {}
    token_str = data.get("id_token", "")
    if not token_str:
        return jsonify({"error": "Missing id_token"}), 400

    try:
        info = id_token.verify_oauth2_token(
            token_str,
            google_requests.Request(),
            current_app.config["GOOGLE_CLIENT_ID"]
        )
    except ValueError as e:
        return jsonify({"error": "Token invalid"}), 401

    google_id = info.get("sub", "")
    email = info.get("email", "")
    name = info.get("name", "")
    avatar = info.get("picture", "")

    # Find existing user by google_id or email
    user = User.query.filter(
        (User.google_id == google_id) | ((User.email.isnot(None)) & (User.email == email))
    ).first()

    if user:
        if not user.google_id:
            user.google_id = google_id
        if avatar and not user.avatar_url:
            user.avatar_url = avatar
        user.last_login = datetime.now(timezone.utc)
        db.session.commit()
    else:
        username = re.sub(r"[^a-zA-Z0-9]", "", name.lower())[:30] or f"user{secrets.token_hex(4)}"
        base = username
        counter = 1
        while User.query.filter_by(username=username).first():
            username = f"{base}{counter}"
            counter += 1

        user = User(
            username=username,
            display_name=name[:100] if name else "Google User",
            password_hash=secrets.token_hex(16),
            email=email if email else None,
            google_id=google_id,
            avatar_url=avatar if avatar else None,
            referral_code=generate_referral_code(),
        )
        db.session.add(user)
        db.session.commit()

    login_user(user, remember=True)
    return jsonify({"success": True, "user": user.to_dict()})

