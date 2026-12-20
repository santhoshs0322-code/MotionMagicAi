import logging
import uuid
from datetime import timedelta

from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from . import authentication, storage
from .errors import Problem
from .models import Asset, CreationShare, Job, ShareIdentity
from .search_indexing import public_origin
from .views import Page, Private, body, ok


logger = logging.getLogger(__name__)
MEDIA_KINDS = {
    "image/jpeg": "image",
    "image/png": "image",
    "image/webp": "image",
    "video/mp4": "video",
}
MAX_SHARE_BYTES = 512 * 1024**2


def parse_code(value):
    try:
        if isinstance(value, str) and len(value) in (32, 36):
            return uuid.UUID(value)
    except ValueError:
        pass
    raise Problem("Enter a valid MotionMagic share code.")


def public_share(invitation):
    copied = invitation.received_asset
    return {
        "id": str(invitation.pk),
        "kind": MEDIA_KINDS[invitation.source.mime],
        "sender": invitation.sender.name,
        "created_at": invitation.created_at,
        "expires_at": invitation.expires_at if not copied else None,
        "asset_id": str(copied.pk) if copied else None,
        "thumbnail_state": copied.thumbnail_state if copied else "none",
    }


class SharePage(Page):
    ordering = ("-created_at", "-id")


class Shares(Private):
    def get(self, request):
        account = request.user
        identity, _ = ShareIdentity.objects.get_or_create(account=account)
        inbox = CreationShare.objects.filter(recipient=account, dismissed_at__isnull=True).filter(
            Q(received_asset__deleted=False) |
            Q(received_asset__isnull=True, expires_at__gt=timezone.now(),
              sender__is_active=True, sender__deleted_at__isnull=True, source__deleted=False)
        ).select_related("sender", "source", "received_asset")
        paginator = SharePage()
        rows = paginator.paginate_queryset(inbox, request)
        return ok(share_code=str(identity.code), results=[public_share(row) for row in rows],
                  next=paginator.get_next_link())

    def post(self, request):
        account = request.user
        authentication.rate_limit("share-create:" + str(account.pk), 15, seconds=3600)
        data = body(request, ("job_id", "recipient_code"))
        job_id = parse_code(data.get("job_id"))
        job = Job.objects.filter(
            pk=job_id, account=account, state="succeeded", output__account=account,
            output__ready=True, output__deleted=False, output__mime__in=MEDIA_KINDS,
        ).select_related("output").first()
        if job is None:
            raise Problem("Completed creation not found.", 404)
        if job.output.size > MAX_SHARE_BYTES:
            raise Problem("Only creations up to 512 MB can be shared to MotionMagic.")
        storage.require_owner_key(job.output)
        recipient_code = data.get("recipient_code")
        recipient = None
        if recipient_code is not None:
            identity = ShareIdentity.objects.filter(
                code=parse_code(recipient_code), account__is_active=True, account__deleted_at__isnull=True,
            ).select_related("account").first()
            if identity is None:
                raise Problem("Recipient share code not found.", 404)
            recipient = identity.account
            if recipient.pk == account.pk:
                raise Problem("Enter the other person’s share code.")
        elif not settings.WEB_ENABLED:
            raise Problem("Share links are unavailable on this server.", 503)
        invitation = CreationShare.objects.create(
            sender=account, recipient=recipient, source=job.output, expires_at=timezone.now() + timedelta(days=7),
        )
        result = {"expires_at": invitation.expires_at}
        if recipient is None:
            result["link"] = f"{public_origin()}/app/#share={invitation.pk}"
        return ok(**result)


class AcceptShare(Private):
    def post(self, request):
        account = request.user
        authentication.rate_limit("share-accept:" + str(account.pk), 20, seconds=3600)
        identifier = parse_code(body(request, ("code",)).get("code"))
        with transaction.atomic():
            invitation = CreationShare.objects.select_for_update().filter(
                Q(recipient=account) | Q(recipient__isnull=True), pk=identifier, dismissed_at__isnull=True,
            ).exclude(sender=account).first()
            if invitation is None:
                raise Problem("Share invitation is unavailable.", 404)
            if invitation.received_asset_id:
                if invitation.received_asset.deleted:
                    raise Problem("You removed this shared creation.", 404)
                return ok(item=public_share(invitation))
            source = invitation.source
            if (invitation.expires_at <= timezone.now() or not invitation.sender.is_authenticated or
                    source.deleted or not source.ready or source.account_id != invitation.sender_id):
                raise Problem("Share invitation is unavailable or expired.", 404)
            storage.require_owner_key(source)
            key = f"accounts/{account.pk}/{MEDIA_KINDS[source.mime]}/shared/{invitation.pk}"
            try:
                storage.client().copy_object(Bucket=settings.S3_BUCKET, Key=key,
                    CopySource={"Bucket": settings.S3_BUCKET, "Key": source.key},
                    MetadataDirective="REPLACE", ContentType=source.mime)
            except (BotoCoreError, ClientError) as error:
                logger.warning("shared_media_copy_failed error_type=%s", type(error).__name__)
                raise Problem("Could not copy this creation. Please try again.", 503) from None
            invitation.received_asset = Asset.objects.create(
                account=account, key=key, mime=source.mime, size=source.size, ready=True, thumbnail_state="pending",
            )
            invitation.recipient = account
            invitation.save(update_fields=["recipient", "received_asset"])
            return ok(item=public_share(invitation))


class RemoveShare(Private):
    def delete(self, request, identifier):
        updated = CreationShare.objects.filter(
            pk=identifier, recipient=request.user, received_asset__isnull=True, dismissed_at__isnull=True,
        ).update(dismissed_at=timezone.now())
        if not updated:
            raise Problem("Pending share invitation not found.", 404)
        return ok()
