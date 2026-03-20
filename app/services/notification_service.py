from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.enums import NotificationStatus
from app.models.notification import Notification
from app.services.notification_rules import NotificationEvent


class NotificationService:
    def __init__(self, db: Session):
        self.db = db

    def queue(self, channel: str, recipient: str, subject: str, body: str) -> Notification:
        notification = Notification(
            channel=channel,
            recipient=recipient,
            subject=subject,
            body=body,
            status=NotificationStatus.PENDING,
        )
        self.db.add(notification)
        self.db.commit()
        self.db.refresh(notification)
        return notification

    def should_send_event(self, channel: str, recipient: str, dedupe_key: str, cooldown_seconds: int, one_shot: bool) -> bool:
        query = self.db.query(Notification).filter(
            Notification.channel == channel,
            Notification.recipient == recipient,
            Notification.subject == dedupe_key,
            Notification.status == NotificationStatus.SENT,
        )
        latest = query.order_by(Notification.created_at.desc()).first()
        if latest is None:
            return True
        if one_shot:
            return False
        created_at = latest.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=UTC)
        return datetime.now(UTC) - created_at >= timedelta(seconds=cooldown_seconds)

    def send_event(self, channel: str, recipient: str, subject: str, body: str, sender) -> Notification:
        notification = Notification(
            channel=channel,
            recipient=recipient,
            subject=subject,
            body=body,
            status=NotificationStatus.PENDING,
        )
        self.db.add(notification)
        self.db.flush()
        try:
            sender(recipient, body)
            notification.status = NotificationStatus.SENT
            notification.sent_at = datetime.now(UTC)
            notification.error_message = None
        except Exception as exc:
            notification.status = NotificationStatus.FAILED
            notification.error_message = str(exc)
        self.db.add(notification)
        self.db.commit()
        self.db.refresh(notification)
        return notification

    def dispatch_events(
        self,
        channel: str,
        recipients: list[str],
        events: list[NotificationEvent],
        subject_builder,
        body_builder,
        sender,
    ) -> int:
        sent_count = 0
        for event in events:
            subject = subject_builder(event)
            body = body_builder(event)
            for recipient in recipients:
                if not self.should_send_event(
                    channel=channel,
                    recipient=recipient,
                    dedupe_key=subject,
                    cooldown_seconds=event.cooldown_seconds,
                    one_shot=event.one_shot,
                ):
                    continue
                notification = self.send_event(
                    channel=channel,
                    recipient=recipient,
                    subject=subject,
                    body=body,
                    sender=sender,
                )
                if notification.status == NotificationStatus.SENT:
                    sent_count += 1
        return sent_count

    def deliver_pending(self) -> int:
        # TODO: Integrate Telegram and Discord transport clients in Phase 2.
        pending = self.db.query(Notification).filter(Notification.status == NotificationStatus.PENDING).all()
        for item in pending:
            item.status = NotificationStatus.SENT
        self.db.commit()
        return len(pending)
