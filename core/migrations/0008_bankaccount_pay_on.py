from django.db import migrations, models


def set_known_pay_schedules(apps, schema_editor):
    BankAccount = apps.get_model('core', 'BankAccount')
    BankAccountInstance = apps.get_model('core', 'BankAccountInstance')
    for account in BankAccount.objects.all():
        normalized = ''.join(ch for ch in account.name.lower() if ch.isalnum())
        if 'usbank' in normalized:
            account.pay_on = 'her_payday'
            account.save(update_fields=['pay_on'])
            continue
        recent = []
        instances = BankAccountInstance.objects.filter(bank_account_id=account.id).order_by('-due_date')[:3]
        for instance in instances:
            recent.append(instance.pay_date or instance.due_date)
        if recent and all(day is not None and day.day == 1 for day in recent):
            account.pay_on = 'month_start'
            account.save(update_fields=['pay_on'])


def reset_pay_schedules(apps, schema_editor):
    BankAccount = apps.get_model('core', 'BankAccount')
    BankAccount.objects.update(pay_on='my_payday')


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0007_alter_bill_url_max_length'),
    ]

    operations = [
        migrations.AddField(
            model_name='bankaccount',
            name='pay_on',
            field=models.CharField(
                choices=[
                    ('my_payday', 'My paydays'),
                    ('her_payday', 'Her paydays'),
                    ('month_start', 'First of the month'),
                ],
                default='my_payday',
                max_length=20,
            ),
        ),
        migrations.RunPython(set_known_pay_schedules, reset_pay_schedules),
    ]
