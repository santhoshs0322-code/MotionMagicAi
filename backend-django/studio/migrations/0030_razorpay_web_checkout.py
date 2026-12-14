from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [("studio", "0028_visitor_welcome_interest")]

    operations = [
        migrations.AddField(
            model_name="webpayment",
            name="provider",
            field=models.CharField(choices=[("legacy", "Legacy gateway"), ("razorpay", "Razorpay")], default="legacy", max_length=12),
        ),
        migrations.AddField(
            model_name="webpayment",
            name="razorpay_order_id",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddConstraint(
            model_name="webpayment",
            constraint=models.UniqueConstraint(condition=Q(razorpay_order_id__isnull=False), fields=("razorpay_order_id",), name="web_razorpay_order_unique"),
        ),
    ]
