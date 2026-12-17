import django.db.models.deletion
import orders.models
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0002_operator_assignment'),
    ]

    operations = [
        migrations.CreateModel(
            name='OfficeCheck',
            fields=[
                ('issuer', models.CharField(max_length=40, primary_key=True, serialize=False)),
                ('checked', models.DateTimeField(null=True)),
                ('evidence', models.JSONField(default=dict)),
                ('retry_after', models.DateTimeField(null=True)),
            ],
        ),
        migrations.CreateModel(
            name='Correspondence',
            fields=[
                ('key', models.CharField(max_length=64, primary_key=True, serialize=False)),
                ('environment', models.CharField(default=orders.models.current_mode, max_length=8)),
                ('revision', models.PositiveIntegerField(default=0)),
                ('kind', models.CharField(max_length=32)),
                ('status', models.CharField(db_index=True, default='ready', max_length=16)),
                ('payload', models.BinaryField(default=bytes)),
                ('created', models.DateTimeField(auto_now_add=True)),
                ('next_check', models.DateTimeField(db_index=True)),
                ('attempts', models.PositiveIntegerField(default=0)),
                ('remote', models.CharField(blank=True, db_index=True, max_length=64)),
                ('order', models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, to='orders.order')),
            ],
        ),
    ]
