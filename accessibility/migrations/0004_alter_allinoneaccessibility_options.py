from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('accessibility', '0003_alter_allinoneaccessibility_options'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='allinoneaccessibility',
            options={'verbose_name': 'All in One Accessibility', 'verbose_name_plural': 'All in One Accessibility'},
        ),
    ]
