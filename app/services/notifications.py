"""Notification service — WA, Telegram, FCM."""
import requests
from flask import current_app


def send_telegram_notification(user_id, message):
    """Send notification via Telegram bot."""
    token = current_app.config.get("TELEGRAM_BOT_TOKEN")
    if not token or token == "change-me":
        current_app.logger.info(f"[NOTIF-TG] Would send to user={user_id}: {message}")
        return False

    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": user_id, "text": message, "parse_mode": "HTML"},
            timeout=10,
        )
        return resp.status_code == 200
    except Exception as e:
        current_app.logger.error(f"Telegram send error: {e}")
        return False


def send_fcm_push(user_tokens, title, body, data=None):
    """Send FCM push notification to Android devices."""
    server_key = current_app.config.get("FCM_SERVER_KEY")
    if not server_key or server_key == "change-me":
        current_app.logger.info(f"[NOTIF-FCM] Would push to {len(user_tokens)} devices: {title}")
        return False

    try:
        resp = requests.post(
            "https://fcm.googleapis.com/fcm/send",
            headers={"Authorization": f"key={server_key}", "Content-Type": "application/json"},
            json={
                "registration_ids": user_tokens,
                "notification": {"title": title, "body": body},
                "data": data or {},
            },
            timeout=10,
        )
        return resp.status_code == 200
    except Exception as e:
        current_app.logger.error(f"FCM send error: {e}")
        return False


def notify_event_reminder(event):
    """Send H-1 / H-1h reminders to all event participants."""
    from app.models.event import EventParticipant

    participants = EventParticipant.query.filter_by(event_id=event.id).all()
    tokens = []
    for p in participants:
        user = p.user
        if user and user.fcm_token:
            tokens.append(user.fcm_token)

    if tokens:
        send_fcm_push(tokens, f"⏰ Reminder: {event.title}",
                      f"Event dimulai {event.start_date.strftime('%d %b, %H:%M')} — Jangan sampai ketinggalan!")

    # Also send telegram to creator
    if event.creator:
        send_telegram_notification(
            event.creator.phone or event.creator.username,
            f"⏰ Reminder Event: <b>{event.title}</b><br>"
            f"Dimulai: {event.start_date.strftime('%d %b %Y, %H:%M')}<br>"
            f"Peserta: {event.participant_count} orang"
        )


def notify_admin_new_listing(listing):
    """Notify admins about new listing waiting for payment."""
    from app.models.user import User
    admins = User.query.filter_by(is_admin=True).all()
    for admin in admins:
        if admin.fcm_token:
            send_fcm_push([admin.fcm_token], "📦 Listing baru — perlu approval",
                          f"{listing.title} — Rp {int(listing.listing_fee or 0):,}")


def notify_member_listing_published(listing):
    """Notify member that their listing has been published."""
    send_telegram_notification(
        listing.owner.phone or listing.owner.username,
        f"✅ <b>Listing Anda sudah dipublish!</b><br><br>"
        f"📦 {listing.title}<br>"
        f"💰 Rp {int(listing.price or 0):,}<br><br>"
        f"<i>Terima kasih sudah beriklan di Gowesan. Terima kasih atas pembayaran Anda.</i>"
    )


def notify_sos(event, user, lat, lng):
    """Send SOS alert to participants and emergency contacts."""
    maps_link = f"https://maps.google.com/?q={lat},{lng}"
    msg = f"🚨 <b>SOS — {user.display_name}</b><br><br>📍 Lokasi: <a href='{maps_link}'>{maps_link}</a><br>Event: {event.title}"
    send_telegram_notification(user.emergency_contact or user.phone, msg)
