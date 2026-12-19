import uuid

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("studio", "0031_merge_account_lifecycle_razorpay")]

    operations = [
        migrations.CreateModel(
            name="UserFeedback",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("platform", models.CharField(choices=[("web", "Web"), ("android", "Android")], max_length=8)),
                ("topic", models.CharField(choices=[("bug", "Bug"), ("idea", "Feature idea"), ("experience", "Experience"), ("other", "Other")], max_length=16)),
                ("rating", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("message", models.CharField(max_length=2000)),
                ("created_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="studio.account")),
            ],
            options={
                "indexes": [models.Index(fields=["-created_at", "platform"], name="uf_created_platform_idx"), models.Index(fields=["account", "-created_at"], name="uf_account_created_idx")],
                "constraints": [models.CheckConstraint(condition=models.Q(("rating__isnull", True), models.Q(("rating__gte", 1), ("rating__lte", 5)), _connector="OR"), name="user_feedback_rating_1_5")],
            },
        ),
    ]
